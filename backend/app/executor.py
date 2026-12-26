"""Persisted run-graph scheduler backed by the LiteLLM multi-provider client."""

import asyncio
import json
import logging
import re
import time
import unicodedata
from pathlib import Path
from typing import Any

from fastapi import HTTPException

from . import config, db, files, tts, video3d
from .events import broker
from .provider import ProviderError, load_provider_config, provider_client

log = logging.getLogger("studio.executor")
ACTIVE = ("queued", "running")
ENDED = ("failed", "skipped", "canceled")
RESTART_MESSAGE = "Interrupted by an app restart"
REMOVE_BACKGROUND_PROMPT = "Remove the background cleanly and preserve the subject, outputting a PNG with transparent background."
SOURCE_NODE_TYPES = ("image", "kol", "product")
MAX_KOL_ASSETS = 3
MAX_PRODUCT_ASSETS = 5


class GraphError(ValueError):
    """The graph can't run as it is; the message is shown to the user."""


def node_units(node: dict) -> int:
    if node["type"] == "generate":
        return max(1, min(4, int((node.get("data") or {}).get("count") or 1)))
    return 1 if node["type"] in ("removeBackground", "video3d") else 0


def _edge_groups(node: dict, edges: list[dict], nodes: dict[str, dict]) -> tuple[list[str], list[dict]]:
    """Split incoming sources into image-producing node IDs (in order) and promptPlan edges."""
    image_sources: list[str] = []
    prompt_edges: list[dict] = []
    for edge in edges:
        if edge["target"] != node["id"]:
            continue
        source_id = edge["source"]
        source = nodes.get(source_id)
        if not source:
            continue
        if source.get("type") == "promptPlan":
            prompt_edges.append(edge)
        elif source_id not in image_sources:
            image_sources.append(source_id)
    preferred = [source for source in (node.get("data") or {}).get("inputs") or [] if source in image_sources]
    ordered_images = preferred + [source for source in image_sources if source not in preferred]
    return ordered_images, prompt_edges


def _effective_image_sources(node: dict, edges: list[dict], nodes: dict[str, dict]) -> tuple[list[str], list[dict]]:
    """Return effective image source IDs (inheriting Prompt Engine refs for generate nodes) and prompt edges."""
    direct_images, prompt_edges = _edge_groups(node, edges, nodes)
    if node.get("type") != "generate" or not prompt_edges:
        return direct_images, prompt_edges
    combined: list[str] = []
    for edge in prompt_edges:
        src = nodes.get(edge["source"])
        if src and src.get("type") == "promptPlan":
            inherited_images, _ = _edge_groups(src, edges, nodes)
            for sid in inherited_images:
                if sid not in combined:
                    combined.append(sid)
    for sid in direct_images:
        if sid not in combined:
            combined.append(sid)
    return combined, prompt_edges


def _parse_prompt_list(raw: str, expected: int) -> list[str]:
    text = raw.strip()
    tag_matches = re.findall(r"<prompt(?:\s+[^>]*)?>\s*(.*?)\s*</prompt>", text, flags=re.IGNORECASE | re.DOTALL)
    if tag_matches:
        if len(tag_matches) < expected:
            raise GraphError(f"Prompt must return exactly {expected} prompts (got {len(tag_matches)})")
        if len(tag_matches) > expected:
            log.info("Prompt returned %d <prompt> blocks; trimming to expected %d", len(tag_matches), expected)
            tag_matches = tag_matches[:expected]
        cleaned = [item.strip() for item in tag_matches]
        if any(not item for item in cleaned):
            raise GraphError("Every prompt returned by Prompt must be non-empty")
        return cleaned

    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.IGNORECASE).strip()
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end < start:
        log.warning("Prompt unparseable output (len=%d): %r", len(raw), raw[:400])
        raise GraphError("Prompt returned an unreadable response; try again")
    candidate = text[start : end + 1]
    try:
        payload = json.loads(candidate, strict=False)
    except json.JSONDecodeError:
        cleaned_json = re.sub(r",\s*([}\]])", r"\1", candidate)
        try:
            payload = json.loads(cleaned_json, strict=False)
        except json.JSONDecodeError as error:
            log.warning("Prompt unparseable output (len=%d): %r", len(raw), raw[:400])
            raise GraphError("Prompt returned an unreadable response; try again") from error
    prompts = payload.get("prompts") if isinstance(payload, dict) else None
    if not isinstance(prompts, list) or len(prompts) < expected:
        raise GraphError(f"Prompt must return exactly {expected} prompts")
    if len(prompts) > expected:
        log.info("Prompt returned %d JSON prompts; trimming to expected %d", len(prompts), expected)
        prompts = prompts[:expected]
    cleaned = [str(item).strip() for item in prompts]
    if any(not item for item in cleaned):
        raise GraphError("Every prompt returned by Prompt must be non-empty")
    return cleaned


def _prompt_slot_index(source_handle: str | None) -> int:
    if isinstance(source_handle, str):
        match = re.fullmatch(r"p(\d+)", source_handle.strip().lower())
        if match:
            return max(0, int(match.group(1)) - 1)
    return 0


def ordered_inputs(node: dict, edges: list[dict]) -> list[str]:
    """Sources in the node's chosen order (`data.inputs`), then any other connected source in edge order."""
    sources: list[str] = []
    for edge in edges:
        if edge["target"] == node["id"] and edge["source"] not in sources:
            sources.append(edge["source"])
    preferred = [source for source in (node.get("data") or {}).get("inputs") or [] if source in sources]
    return preferred + [source for source in sources if source not in preferred]


def parse_graph(graph: dict) -> tuple[dict[str, dict], list[dict]]:
    """Runnable nodes and valid connections. Sticky notes never run and connect to nothing."""
    nodes = {
        node["id"]: node for node in graph.get("nodes", []) if isinstance(node, dict) and node.get("id") and node.get("type") != "note"
    }
    edges = [
        edge for edge in graph.get("edges", []) if isinstance(edge, dict) and edge.get("source") in nodes and edge.get("target") in nodes
    ]
    return nodes, edges


def save_folder(raw: str) -> Path:
    try:
        return files.safe_dest(raw)
    except HTTPException as error:
        raise GraphError("That save folder isn't allowed") from error


def _source_asset_count(source: dict[str, Any]) -> int:
    stype = source.get("type")
    data = source.get("data") or {}
    if stype == "image":
        return 1 if data.get("asset") else 0
    if stype in ("kol", "product"):
        raw = data.get("assets")
        return len([aid for aid in raw if aid]) if isinstance(raw, list) else 0
    return 1


def validate(graph: dict) -> tuple[dict[str, dict], list[dict]]:
    nodes, edges = parse_graph(graph)
    if not any(node.get("type") in ("generate", "removeBackground", "promptPlan", "video3d") for node in nodes.values()):
        raise GraphError("Add a Generate, Cutout, Prompt, or 3D Video node")

    for node in nodes.values():
        kind, data = node.get("type"), node.get("data") or {}
        image_inputs, prompt_edges = _effective_image_sources(node, edges, nodes)
        if data.get("folder"):
            save_folder(str(data["folder"]))
        if kind == "image":
            asset = db.get_asset(data.get("asset") or "")
            if not asset:
                raise GraphError("Choose a picture for every Image node")
            if not Path(asset["path"]).is_file():
                raise GraphError(f"The picture “{Path(asset['path']).name}” no longer exists")
        elif kind in ("kol", "product"):
            raw_assets = data.get("assets") or []
            if not isinstance(raw_assets, list):
                raise GraphError("Reference photos must be a list")
            cap = MAX_KOL_ASSETS if kind == "kol" else MAX_PRODUCT_ASSETS
            cleaned_ids = [str(aid) for aid in raw_assets if aid]
            if len(cleaned_ids) > cap:
                label = "KOL" if kind == "kol" else "Product"
                raise GraphError(f"{label} accepts at most {cap} photos")
            for aid in cleaned_ids:
                asset = db.get_asset(aid)
                if not asset or not Path(asset["path"]).is_file():
                    raise GraphError("A referenced photo no longer exists on disk")
        elif kind == "promptPlan":
            if not str(data.get("prompt") or "").strip():
                raise GraphError("Add a master prompt to every Prompt node")
            count = int(data.get("count") or 5)
            if not 1 <= count <= 6:
                raise GraphError("Prompt count must be between 1 and 6")
            total_refs = sum(_source_asset_count(nodes[sid]) for sid in image_inputs if sid in nodes)
            if total_refs > config.MAX_INPUTS:
                raise GraphError(f"Prompt takes at most {config.MAX_INPUTS} reference images total")
        elif kind == "generate":
            if not prompt_edges and not str(data.get("prompt") or "").strip():
                raise GraphError("Add a prompt to every Generate node (or connect a Prompt node)")
            if len(prompt_edges) > 1:
                raise GraphError("Connect at most one Prompt node to a Generate node")
            if prompt_edges:
                edge = prompt_edges[0]
                src = nodes.get(edge["source"])
                if src and src.get("type") == "promptPlan":
                    src_count = max(1, min(6, int((src.get("data") or {}).get("count") or 5)))
                    slot = _prompt_slot_index(edge.get("sourceHandle"))
                    if slot >= src_count:
                        raise GraphError(
                            f"A Generate node is connected to Prompt {slot + 1}, but Prompt only outputs {src_count} prompt(s)"
                        )
            total_refs = sum(_source_asset_count(nodes[sid]) for sid in image_inputs if sid in nodes)
            if total_refs > config.MAX_INPUTS:
                raise GraphError(f"A Generate node takes at most {config.MAX_INPUTS} reference images total")
        elif kind == "removeBackground":
            if prompt_edges:
                raise GraphError("Cutout only accepts an image input")
            total_refs = sum(_source_asset_count(nodes[sid]) for sid in image_inputs if sid in nodes)
            if total_refs < 1:
                raise GraphError("Connect an Image, KOL, or Product photo to Cutout")
        elif kind == "video3d":
            total_refs = sum(_source_asset_count(nodes[sid]) for sid in image_inputs if sid in nodes)
            if not prompt_edges and not str(data.get("prompt") or "").strip() and total_refs < 1:
                raise GraphError("Add a prompt or connect an image source to 3D Video")
        else:
            raise GraphError(f"Unknown node type: {kind}")

    indegree = dict.fromkeys(nodes, 0)
    for edge in edges:
        indegree[edge["target"]] += 1
    ready = [node_id for node_id, degree in indegree.items() if degree == 0]
    visited = 0
    while ready:
        node_id = ready.pop()
        visited += 1
        for edge in edges:
            if edge["source"] == node_id:
                indegree[edge["target"]] -= 1
                if indegree[edge["target"]] == 0:
                    ready.append(edge["target"])
    if visited != len(nodes):
        raise GraphError("The workflow has a loop; connections must flow one way")
    return nodes, edges


def slug(text: str, limit: int = 40) -> str:
    plain = "".join(char for char in unicodedata.normalize("NFKD", text) if not unicodedata.combining(char))
    return re.sub(r"[\W_]+", "-", plain.lower())[:limit].strip("-") or "image"


def asset_name(asset: dict) -> str:
    return (asset.get("meta") or {}).get("name") or Path(asset["path"]).name


def asset_json(asset: dict) -> dict:
    return {
        "id": asset["id"],
        "name": asset_name(asset),
        "path": asset["path"],
        "url": files.file_url(asset["path"]),
        "thumb": files.thumb_url(asset["path"]),
        "width": asset["width"] or 0,
        "height": asset["height"] or 0,
        "hasAlpha": bool(asset["has_alpha"]),
    }


def output_json(asset: dict) -> dict:
    is_video = asset.get("kind") == "video" or Path(asset["path"]).suffix.lower() in config.VIDEO_EXTENSIONS
    thumb = files.file_url(asset["path"]) if is_video else files.thumb_url(asset["path"])
    return {
        "id": asset["id"],
        "url": files.file_url(asset["path"]),
        "thumb": thumb,
        "path": asset["path"],
        "name": asset_name(asset),
        "kind": "video" if is_video else "image",
    }


def _outputs(ids: list[str], assets: dict[str, dict]) -> list[dict]:
    return [output_json(assets[aid]) for aid in ids if aid in assets and Path(assets[aid]["path"]).is_file()]


def _extract_enhanced_prompt(raw: str) -> str:
    """Handle either plain prompt text or JSON returned by prompt-enhancer instructions."""
    text = raw.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.IGNORECASE).strip()
    if text.startswith("{") and text.endswith("}"):
        try:
            payload = json.loads(text)
            if isinstance(payload, dict):
                for key in ("prompt", "rewritten_prompt", "instruction", "text"):
                    value = payload.get(key)
                    if isinstance(value, str) and value.strip():
                        return value.strip()
        except ValueError:
            pass
    return raw.strip()


class Executor:
    """Coordinates DAG nodes, persists run state and publishes SSE events."""

    def __init__(self) -> None:
        self._tasks: dict[tuple[str, str], asyncio.Task] = {}
        self.canceled: set[str] = set()

    def recover(self) -> None:
        now = time.time()
        for row in db.all_rows("SELECT id FROM runs WHERE status IN ('queued', 'running')"):
            db.execute(
                "UPDATE run_nodes SET status = 'failed', error = ?, finished_at = ? WHERE run_id = ? AND status IN ('queued', 'running')",
                (RESTART_MESSAGE, now, row["id"]),
            )
            db.execute("UPDATE run_nodes SET status = 'skipped' WHERE run_id = ? AND status = 'waiting'", (row["id"],))
            db.execute(
                "UPDATE runs SET status = 'failed', error = ?, finished_at = ? WHERE id = ?",
                (RESTART_MESSAGE, now, row["id"]),
            )

    def summary(self, run: dict, rows: list[dict] | None = None) -> dict:
        rows = rows if rows is not None else db.all_rows("SELECT * FROM run_nodes WHERE run_id = ?", (run["id"],))
        nodes, _ = parse_graph(json.loads(run["graph"]))
        work = [row for row in rows if nodes.get(row["node_id"], {}).get("type") in ("generate", "removeBackground", "promptPlan")]
        work.sort(key=lambda row: row["finished_at"] or row["started_at"] or float("inf"))
        ids = [aid for row in work if nodes.get(row["node_id"], {}).get("type") != "promptPlan" for aid in json.loads(row["outputs"])]
        outputs = _outputs(ids, db.assets_by_ids(ids))[-12:]
        total = run["total"]
        if total > 0:
            image_work = [row for row in work if node_units(nodes[row["node_id"]]) > 0]
            progress = (
                sum((1.0 if row["status"] == "done" else row["progress"]) * node_units(nodes[row["node_id"]]) for row in image_work) / total
            )
        else:
            plan_work = [row for row in work if nodes.get(row["node_id"], {}).get("type") == "promptPlan"]
            progress = sum(1.0 if row["status"] == "done" else row["progress"] for row in plan_work) / len(plan_work) if plan_work else 1.0
        current = next(
            (
                {
                    "nodeId": row["node_id"],
                    "nodeType": nodes.get(row["node_id"], {}).get("type"),
                    "step": 0,
                    "steps": 0,
                }
                for row in work
                if row["status"] == "running"
            ),
            None,
        )
        return {
            "id": run["id"],
            "kind": run["kind"],
            "workflowId": run.get("workflow_id"),
            "name": run["name"],
            "status": run["status"],
            "total": run["total"],
            "done": run["done"],
            "progress": round(min(1.0, progress), 4),
            "createdAt": run["created_at"],
            "startedAt": run["started_at"],
            "finishedAt": run["finished_at"],
            "error": run["error"],
            "thumbs": [output["thumb"] for output in reversed(outputs[-4:])],
            "outputs": outputs,
            "current": current,
        }

    def detail(self, run: dict) -> dict:
        rows = db.all_rows("SELECT * FROM run_nodes WHERE run_id = ?", (run["id"],))
        ids = [aid for row in rows if row.get("outputs") for aid in json.loads(row["outputs"])]
        assets = db.assets_by_ids(ids)
        return {
            **self.summary(run, rows),
            "graph": json.loads(run["graph"]),
            "folder": run["folder"],
            "nodes": {row["node_id"]: self._node_state(row, assets) for row in rows},
        }

    @staticmethod
    def _node_state(row: dict, assets: dict[str, dict]) -> dict:
        return {
            "status": row["status"],
            "progress": row["progress"],
            "step": 0,
            "steps": 0,
            "error": row["error"],
            "outputs": _outputs(json.loads(row["outputs"]), assets),
            "result": row.get("result"),
        }

    def publish_run(self, run_id: str) -> None:
        run = db.one("SELECT * FROM runs WHERE id = ?", (run_id,))
        if run:
            broker.publish("run", self.summary(run))

    def _publish_node(self, run_id: str, node_id: str) -> None:
        row = db.one("SELECT * FROM run_nodes WHERE run_id = ? AND node_id = ?", (run_id, node_id))
        if row:
            ids = json.loads(row["outputs"])
            broker.publish("node", {"runId": run_id, "nodeId": node_id, **self._node_state(row, db.assets_by_ids(ids))})

    def _set_node(self, run_id: str, node_id: str, **values: Any) -> None:
        columns = ", ".join(f"{column} = ?" for column in values)
        db.execute(
            f"UPDATE run_nodes SET {columns} WHERE run_id = ? AND node_id = ?",
            (*values.values(), run_id, node_id),
        )
        self._publish_node(run_id, node_id)

    def start(
        self,
        graph: dict,
        *,
        kind: str,
        name: str,
        folder: str,
        workflow_id: str | None = None,
        reuse: dict[str, list[str]] | None = None,
    ) -> str:
        nodes, _ = validate(graph)
        reuse = reuse or {}
        run_id, now = db.new_id(), time.time()
        total = sum(node_units(node) for node in nodes.values())
        done = sum(node_units(nodes[node_id]) for node_id in reuse if node_id in nodes)
        db.execute(
            "INSERT INTO runs(id, kind, workflow_id, name, graph, folder, status, total, done, created_at) "
            "VALUES(?, ?, ?, ?, ?, ?, 'queued', ?, ?, ?)",
            (run_id, kind, workflow_id, name[:120] or "Untitled", json.dumps(graph), folder, total, done, now),
        )
        for node_id, node in nodes.items():
            reused_result: str | None = None
            if node["type"] == "image":
                status, outputs = "done", [node["data"]["asset"]]
            elif node["type"] in ("kol", "product"):
                status = "done"
                outputs = [str(aid) for aid in (node["data"].get("assets") or []) if aid]
            elif node_id in reuse:
                if node["type"] == "promptPlan":
                    status, outputs, reused_result = "done", [], reuse[node_id][0]
                else:
                    status, outputs = "done", reuse[node_id]
            else:
                status, outputs = "waiting", []
            db.execute(
                "INSERT INTO run_nodes(run_id, node_id, status, progress, outputs, result, finished_at) VALUES(?, ?, ?, ?, ?, ?, ?)",
                (
                    run_id,
                    node_id,
                    status,
                    1.0 if status == "done" else 0.0,
                    json.dumps(outputs),
                    reused_result,
                    now if status == "done" else None,
                ),
            )
        self.publish_run(run_id)
        self._advance(run_id)
        return run_id

    def retry(self, run_id: str, fresh: bool = False) -> str:
        run = db.one("SELECT * FROM runs WHERE id = ?", (run_id,))
        if not run:
            raise GraphError("That run no longer exists")
        reuse: dict[str, list[str]] = {}
        if not fresh:
            for row in db.all_rows("SELECT * FROM run_nodes WHERE run_id = ? AND status = 'done'", (run_id,)):
                if row.get("result"):
                    reuse[row["node_id"]] = [row["result"]]
                    continue
                ids = json.loads(row["outputs"])
                assets = db.assets_by_ids(ids)
                if ids and all(aid in assets and Path(assets[aid]["path"]).is_file() for aid in ids):
                    reuse[row["node_id"]] = ids
        nodes, _ = parse_graph(json.loads(run["graph"]))
        reuse = {nid: ids for nid, ids in reuse.items() if nodes.get(nid, {}).get("type") not in SOURCE_NODE_TYPES}
        return self.start(
            json.loads(run["graph"]),
            kind=run["kind"],
            name=run["name"],
            folder=run["folder"],
            workflow_id=run.get("workflow_id"),
            reuse=reuse,
        )

    def _advance(self, run_id: str) -> None:
        run = db.one("SELECT * FROM runs WHERE id = ?", (run_id,))
        if not run or run["status"] not in ACTIVE:
            return
        nodes, edges = parse_graph(json.loads(run["graph"]))
        states = {row["node_id"]: row["status"] for row in db.all_rows("SELECT node_id, status FROM run_nodes WHERE run_id = ?", (run_id,))}
        canceled = run_id in self.canceled
        progressed = True
        while progressed:
            progressed = False
            for node_id, status in list(states.items()):
                if status != "waiting":
                    continue
                dependencies = [states[source] for source in ordered_inputs(nodes[node_id], edges)]
                if canceled:
                    next_status = "canceled"
                elif any(state in ENDED for state in dependencies):
                    next_status = "skipped"
                elif all(state == "done" for state in dependencies):
                    next_status = "queued"
                else:
                    continue
                states[node_id] = next_status
                progressed = True
                self._set_node(run_id, node_id, status=next_status)
                if next_status == "queued":
                    task = asyncio.get_running_loop().create_task(self._run_node(run_id, node_id))
                    self._tasks[(run_id, node_id)] = task

        if any(state in ("waiting", "queued", "running") for state in states.values()):
            return
        work = [states[node_id] for node_id, node in nodes.items() if node["type"] not in SOURCE_NODE_TYPES]
        status = "canceled" if canceled else "done" if all(state == "done" for state in work) else "failed"
        error = None
        if status == "failed":
            failed = db.one(
                "SELECT error FROM run_nodes WHERE run_id = ? AND status = 'failed' AND error IS NOT NULL LIMIT 1",
                (run_id,),
            )
            error = failed["error"] if failed else "Some steps didn't finish"
        db.execute("UPDATE runs SET status = ?, error = ?, finished_at = ? WHERE id = ?", (status, error, time.time(), run_id))
        self.canceled.discard(run_id)
        self.publish_run(run_id)

    async def _run_node(self, run_id: str, node_id: str) -> None:
        now = time.time()
        db.execute(
            "UPDATE runs SET status = 'running', started_at = COALESCE(started_at, ?) WHERE id = ? AND status = 'queued'",
            (now, run_id),
        )
        self._set_node(run_id, node_id, status="running", started_at=now, progress=0.0)
        self.publish_run(run_id)
        try:
            await self._execute(run_id, node_id)
        except asyncio.CancelledError:
            self._set_node(run_id, node_id, status="canceled", finished_at=time.time())
            raise
        except Exception as error:
            if not isinstance(error, (GraphError, ProviderError, OSError)):
                log.exception("node %s of run %s failed", node_id, run_id)
            self._set_node(run_id, node_id, status="failed", error=str(error) or type(error).__name__, finished_at=time.time())
        finally:
            self._tasks.pop((run_id, node_id), None)
            self._advance(run_id)

    def _collect_reference_inputs(
        self, run_id: str, source_ids: list[str], nodes: dict[str, dict]
    ) -> tuple[list[dict], list[str], list[str]]:
        assets: list[dict] = []
        labels: list[str] = []
        notes: list[str] = []
        kol_idx = 0
        product_idx = 0
        ref_idx = 0
        for source_id in source_ids:
            source = nodes.get(source_id) or {}
            stype = source.get("type")
            sdata = source.get("data") or {}
            note_text = str(sdata.get("notes") or "").strip()
            if stype == "kol" and note_text:
                notes.append(f"KOL notes: {note_text}")
            elif stype == "product" and note_text:
                notes.append(f"Product notes: {note_text}")

            row = db.one("SELECT outputs FROM run_nodes WHERE run_id = ? AND node_id = ?", (run_id, source_id))
            ids = json.loads(row["outputs"]) if row else []
            if stype in ("kol", "product") and not ids:
                continue
            if not ids:
                raise FileNotFoundError("An input image is missing")
            for aid in ids:
                if len(assets) >= config.MAX_INPUTS:
                    break
                asset = db.get_asset(aid)
                if not asset or not Path(asset["path"]).is_file():
                    raise FileNotFoundError("An input image is missing")
                assets.append(asset)
                if stype == "kol":
                    kol_idx += 1
                    labels.append(f"KOL {kol_idx}")
                elif stype == "product":
                    product_idx += 1
                    labels.append(f"PRODUCT {product_idx}")
                else:
                    ref_idx += 1
                    labels.append(f"REFERENCE {ref_idx}")
        return assets, labels, notes

    async def _execute(self, run_id: str, node_id: str) -> None:
        run = db.one("SELECT * FROM runs WHERE id = ?", (run_id,))
        if run is None:
            raise RuntimeError(f"Run {run_id} not found")
        nodes, edges = parse_graph(json.loads(run["graph"]))
        node = nodes[node_id]
        data = node.get("data") or {}
        image_sources, prompt_edges = _effective_image_sources(node, edges, nodes)
        inputs, ref_labels, ref_notes = self._collect_reference_inputs(run_id, image_sources, nodes)
        input_paths = [Path(asset["path"]) for asset in inputs]

        if node["type"] == "promptPlan":
            brief = str(data.get("prompt") or "").strip()
            if not brief:
                raise GraphError("Add a master prompt to Prompt")
            count = max(1, min(6, int(data.get("count") or 5)))
            style_format = str(data.get("styleFormat") or "").strip()
            slot_aspects: dict[int, str] = {}
            for edge in edges:
                if edge["source"] != node_id:
                    continue
                target_node = nodes.get(edge["target"])
                if not target_node or target_node.get("type") != "generate":
                    continue
                slot_num = _prompt_slot_index(edge.get("sourceHandle")) + 1
                aspect = str((target_node.get("data") or {}).get("aspect") or "auto")
                slot_aspects[slot_num] = aspect

            def _aspect_hint(aspect: str) -> str:
                if aspect == "16:9":
                    return "16:9 (wide horizontal banner framing)"
                if aspect == "1:1":
                    return "1:1 (balanced square framing)"
                if aspect in ("3:4", "4:5", "9:16"):
                    return f"{aspect} (vertical portrait framing)"
                if aspect in ("4:3", "3:2"):
                    return f"{aspect} (landscape framing)"
                return "auto (natural framing)"

            slot_lines = [f"- Prompt {idx}: target aspect {_aspect_hint(slot_aspects.get(idx, 'auto'))}" for idx in range(1, count + 1)]
            target_slots_block = "TARGET OUTPUT SLOTS:\n" + "\n".join(slot_lines)

            ref_lines: list[str] = []
            for label in ref_labels:
                if label.startswith("KOL"):
                    ref_lines.append(f"- {label}: strict face, hair, skin tone & identity reference")
                elif label.startswith("PRODUCT"):
                    ref_lines.append(f"- {label}: strict product packaging, silhouette, logo & label reference")
                else:
                    ref_lines.append(f"- {label}: visual reference image")
            ref_block = ""
            if ref_lines or ref_notes:
                parts = ref_lines + [f"- {note}" for note in ref_notes]
                ref_block = "\n\nATTACHED REFERENCES:\n" + "\n".join(parts)

            has_product_ref = any(label.startswith("PRODUCT") for label in ref_labels)
            product_consistency_rule = (
                "4. Anchor product bottle/packaging shape, cap, color, logo, and label strictly to the attached "
                "PRODUCT reference image(s) across every slot with zero brand drift. If the attached PRODUCT image "
                "shows a different product or category than mentioned in USER PROMPT (e.g. a supplement vs "
                "skincare/sunscreen), automatically adapt the product name, category, packaging description, and "
                "on-pack copy to match the ATTACHED PRODUCT IMAGE while preserving USER PROMPT's layout, lighting, "
                "styling, and section structure.\n"
                if has_product_ref
                else "4. NO PRODUCT reference image is attached: define ONE single consistent unbranded minimalist "
                "bottle/packaging design matching USER PROMPT and repeat that exact same bottle shape, color, cap, "
                "and blank/minimal label across ALL slots. NEVER invent real-world brand names or switch bottle colors "
                "between slots.\n"
            )
            long_blueprint_threshold = 2800
            if len(brief) > long_blueprint_threshold:
                rule_one = (
                    f"1. USER PROMPT is a long master specification ({len(brief)} chars). Distill it so EVERY "
                    "<prompt> block is a tight, production-ready image prompt of 1,200–2,000 characters (never exceed "
                    "~2,200 chars per block). Preserve every essential visual directive, KOL identity, attached "
                    "PRODUCT packaging/label/copy, lighting, color palette, typography, and negative constraints "
                    "without repeating bloated filler.\n"
                )
            else:
                rule_one = (
                    "1. Treat USER PROMPT as the authoritative master blueprint. Preserve its exact structure, section "
                    "headings, bullet formatting, tone, technical directives, lighting, styling, and constraints "
                    "(keep ~75–85%+ of the original prompt wording verbatim where unchanged).\n"
                )
            system_instructions = (
                "You are a precision commercial prompt engineer. "
                f"Generate exactly {count} prompts derived strictly from the user's master prompt.\n"
                "CRITICAL RULES:\n"
                f"{rule_one}"
                "2. ONLY modify what MUST change per slot:\n"
                "   (a) Adapt framing/aspect wording to match each slot's target ratio in TARGET OUTPUT SLOTS "
                "(full-bleed edge-to-edge, no white borders or letterboxing).\n"
                "   (b) Ensure VISIBLY DISTINCT pose, camera angle, framing distance, subject left/right placement, "
                "and hand/bottle interaction for every slot — never repeat the same head tilt and same-side hand grip "
                "across consecutive slots.\n"
                "   (c) Anchor subject identity to attached KOL reference image(s) and product packaging/label "
                "to attached PRODUCT reference image(s) when provided.\n"
                "3. Never rewrite a structured prompt into generic prose, and never invent conflicting clothing colors, "
                "props, slogans, or styles that contradict USER PROMPT.\n"
                f"{product_consistency_rule}"
                f"NEVER refuse, lecture, or ask clarifying questions. Always output ONLY {count} blocks in this exact "
                "format with no extra commentary before or after:\n"
                "<prompt>\n...full prompt 1...\n</prompt>\n"
                f"...repeated exactly {count} times..."
            )
            user_prompt = f"USER PROMPT:\n{brief}{ref_block}\n\n{target_slots_block}"
            if style_format:
                user_prompt += f"\n\nSLOT VARIATION GUIDE:\n{style_format}"
            plan_max_tokens = min(8192, max(2400, count * 1200 + 800))
            t_plan = time.monotonic()
            raw = await provider_client.enhance(user_prompt, input_paths, system_instructions, max_tokens=plan_max_tokens)
            try:
                prompts = _parse_prompt_list(raw, count)
            except GraphError as first_error:
                log.warning("Prompt parse failed on attempt 1 (%s); retrying with format correction", first_error)
                repair_prompt = (
                    f"{user_prompt}\n\n"
                    f"FORMAT CORRECTION: Your previous reply could not be parsed ({first_error}). "
                    f"Output EXACTLY {count} complete <prompt>...</prompt> blocks and nothing else."
                )
                raw_retry = await provider_client.enhance(repair_prompt, input_paths, system_instructions, max_tokens=plan_max_tokens)
                prompts = _parse_prompt_list(raw_retry, count)
            log.info(
                "Prompt node %s finished in %.1fs (%d prompts, lengths=%s)",
                node_id,
                time.monotonic() - t_plan,
                len(prompts),
                [len(p) for p in prompts],
            )
            encoded = json.dumps({"prompts": prompts}, ensure_ascii=False)
            self._set_node(run_id, node_id, status="done", progress=1.0, result=encoded, finished_at=time.time())
            self.publish_run(run_id)
            return

        if node["type"] == "video3d":
            await self._execute_video3d(run_id, node_id, run, data, inputs, input_paths, prompt_edges)
            return

        folder = save_folder(data.get("folder") or run["folder"])

        if node["type"] == "removeBackground":
            prompt = REMOVE_BACKGROUND_PROMPT
            quality = data.get("quality") or "standard"
            count = 1
            transparent = True
            aspect = "auto"
            size = "1k"
            avoid = ""
        else:
            extra_prompt = str(data.get("prompt") or "").strip()
            if prompt_edges:
                edge = prompt_edges[0]
                src_row = db.one("SELECT result FROM run_nodes WHERE run_id = ? AND node_id = ?", (run_id, edge["source"]))
                if not src_row or not src_row.get("result"):
                    raise GraphError("The connected Prompt step has no prompts")
                payload = json.loads(src_row["result"])
                planned = payload.get("prompts") if isinstance(payload, dict) else None
                if not isinstance(planned, list) or not planned:
                    raise GraphError("The connected Prompt step returned no prompts")
                slot = _prompt_slot_index(edge.get("sourceHandle"))
                if slot >= len(planned):
                    raise GraphError(f"Prompt only returned {len(planned)} prompt(s); slot {slot + 1} is out of range")
                base_prompt = str(planned[slot]).strip()
                prompt = f"{base_prompt}\n\n{extra_prompt}" if extra_prompt else base_prompt
            else:
                prompt = extra_prompt
            quality = data.get("quality") or "standard"
            count = node_units(node)
            transparent = bool(data.get("transparent"))
            aspect = data.get("aspect") or "auto"
            size = data.get("size") or "1k"
            avoid = str(data.get("avoid") or (data.get("advanced") or {}).get("negative") or "").strip()
            if data.get("autoImprove"):
                prompt = await self.enhance(prompt, input_paths)

        cfg = load_provider_config()
        model_used = cfg.image_edit_model or cfg.image_model if input_paths else cfg.image_model
        meta_base = {
            "kind": node["type"],
            "prompt": prompt,
            "avoid": avoid,
            "quality": quality,
            "aspect": aspect,
            "size": size,
            "transparent": transparent,
            "inputs": [asset_name(asset) for asset in inputs],
            "model": model_used,
        }

        async def _save_generated_image(image_bytes: bytes, variation: int) -> None:
            meta = {**meta_base, "variation": variation, "createdAt": time.time()}
            if node["type"] == "removeBackground":
                filename = f"{slug(Path(asset_name(inputs[0])).stem, 60)}-cutout.png"
            else:
                suffix = f"-{variation}" if count > 1 else ""
                filename = f"{slug(prompt)}-{time.strftime('%Y%m%d-%H%M%S')}{suffix}.png"
            target, width, height, alpha = await asyncio.to_thread(
                files.save_result,
                image_bytes,
                folder,
                filename,
                meta,
                transparent,
            )
            asset = db.insert_asset(
                str(target),
                "generated",
                width,
                height,
                alpha,
                {**meta, "width": width, "height": height},
            )
            db.upsert_folder(str(folder), folder.name, touch=True)
            broker.publish("folder", {"path": str(folder)})
            row = db.one("SELECT outputs FROM run_nodes WHERE run_id = ? AND node_id = ?", (run_id, node_id))
            outputs = (json.loads(row["outputs"]) if row else []) + [asset["id"]]
            db.execute("UPDATE runs SET done = done + 1 WHERE id = ?", (run_id,))
            self._set_node(run_id, node_id, outputs=json.dumps(outputs), progress=variation / max(1, count))
            self.publish_run(run_id)

        saved_total = 0
        if count <= 1:
            if run_id in self.canceled:
                raise asyncio.CancelledError
            batch = await provider_client.generate(
                prompt=prompt,
                image_paths=input_paths,
                image_labels=ref_labels,
                aspect=aspect,
                size=size,
                quality=quality,
                count=1,
                transparent=transparent,
                avoid=avoid,
                prompt_grounded=bool(prompt_edges),
            )
            for image_bytes in batch[:count]:
                if run_id in self.canceled:
                    raise asyncio.CancelledError
                saved_total += 1
                await _save_generated_image(image_bytes, saved_total)
        else:
            tasks = [
                asyncio.create_task(
                    provider_client.generate(
                        prompt=prompt,
                        image_paths=input_paths,
                        image_labels=ref_labels,
                        aspect=aspect,
                        size=size,
                        quality=quality,
                        count=1,
                        transparent=transparent,
                        avoid=avoid,
                        prompt_grounded=bool(prompt_edges),
                    )
                )
                for _ in range(count)
            ]
            try:
                for done_task in asyncio.as_completed(tasks):
                    batch = await done_task
                    if run_id in self.canceled:
                        raise asyncio.CancelledError
                    if not batch:
                        continue
                    saved_total += 1
                    await _save_generated_image(batch[0], saved_total)
                    if saved_total >= count:
                        break
            finally:
                pending = [t for t in tasks if not t.done()]
                for t in pending:
                    t.cancel()
                if pending:
                    await asyncio.gather(*pending, return_exceptions=True)

        if saved_total == 0:
            raise ProviderError("Provider finished without returning an image.")
        self._set_node(run_id, node_id, status="done", progress=1.0, finished_at=time.time())

    async def _execute_video3d(
        self,
        run_id: str,
        node_id: str,
        run: dict[str, Any],
        data: dict[str, Any],
        inputs: list[dict[str, Any]],
        input_paths: list[Path],
        prompt_edges: list[dict[str, Any]],
    ) -> None:
        folder = save_folder(data.get("folder") or run["folder"])
        idea = str(data.get("prompt") or "").strip()
        if prompt_edges:
            edge = prompt_edges[0]
            src_row = db.one("SELECT result FROM run_nodes WHERE run_id = ? AND node_id = ?", (run_id, edge["source"]))
            if src_row and src_row.get("result"):
                payload = json.loads(src_row["result"])
                planned = payload.get("prompts") if isinstance(payload, dict) else None
                slot = _prompt_slot_index(edge.get("sourceHandle"))
                if isinstance(planned, list) and slot < len(planned):
                    slot_text = str(planned[slot]).strip()
                    idea = f"{slot_text}\n\n{idea}" if idea else slot_text
        if not idea:
            idea = "Create a sleek 3D showcase video highlighting the attached reference image(s) with smooth camera motion."

        style = video3d.normalize_style(data.get("style"))
        aspect = str(data.get("aspect") or "9:16")
        duration = max(2.0, min(60.0, float(data.get("duration") or 8.0)))
        fps = max(12, min(60, int(data.get("fps") or 24)))
        voice = str(data.get("voice") or "en-US-AndrewMultilingualNeural")
        bgm = str(data.get("bgm") or "upbeat")
        hud = bool(data.get("hud", False))
        captions = bool(data.get("captions", False))
        asset_ids = [str(a["id"]) for a in inputs if a.get("id")]

        project = db.insert_video3d(
            name=f"{run['name']} · 3D",
            idea=idea,
            style=style,
            aspect=aspect,
            duration=duration,
            fps=fps,
            assets=asset_ids,
            voice=voice,
            bgm=bgm,
            hud=hud,
            captions=captions,
            folder=str(folder),
        )
        pid = project["id"]
        db.update_video3d(pid, status="scripting", progress=0.1)
        self._set_node(run_id, node_id, progress=0.1)
        self.publish_run(run_id)

        scenes = await video3d.generate_script(idea=idea, style=style, aspect=aspect, duration=duration, image_paths=input_paths)
        db.update_video3d(pid, script=scenes, status="generating", progress=0.25)
        self._set_node(run_id, node_id, progress=0.25)
        self.publish_run(run_id)

        built = await video3d.build_and_validate_scene(
            project_id=pid,
            idea=idea,
            style=style,
            scenes=scenes,
            aspect=aspect,
            duration=duration,
            fps=fps,
            asset_paths=input_paths,
        )
        db.update_video3d(
            pid,
            scene_code=built["code"],
            thumb_path=built.get("firstFrame"),
            sheet_path=built.get("sheet"),
            status="rendering",
            progress=0.45,
        )
        self._set_node(run_id, node_id, progress=0.45)
        self.publish_run(run_id)

        if not video3d.is_playwright_available() or not video3d.is_ffmpeg_available():
            raise GraphError("3D MP4 rendering requires Playwright Chromium and FFmpeg inside the runtime container.")

        ws = video3d.workspace_dir(pid)
        voice_path: Path | None = None
        if voice != "none" and scenes and tts.is_tts_available():
            vo = await tts.synthesize_storyboard_voiceover(scenes, voice=voice, rate="+6%", work_dir=ws)
            voice_path = Path(vo["audioPath"])
            scenes = list(vo["scenes"])
            duration = float(vo["duration"])
            w, h = video3d.video_dimensions(aspect)
            frames = max(fps, int(round(duration * fps)))
            video3d.write_scene_workspace(
                ws,
                code=built["code"],
                settings={"width": w, "height": h, "fps": fps, "frames": frames, "hud": hud, "style": style},
                scenes=scenes,
                asset_paths=input_paths,
            )
            db.update_video3d(pid, script=scenes, duration=duration)

        bgm_path = (
            await asyncio.to_thread(tts.generate_builtin_bgm, bgm, duration + 1.0, ws / f"bgm_{bgm}.mp3")
            if bgm in ("upbeat", "ambient")
            else None
        )

        loop = asyncio.get_running_loop()

        def _report(frac: float) -> None:
            pct = 0.45 + 0.50 * max(0.0, min(1.0, frac))

            def _apply() -> None:
                db.update_video3d(pid, progress=pct)
                self._set_node(run_id, node_id, progress=pct)
                self.publish_run(run_id)

            loop.call_soon_threadsafe(_apply)

        rendered = await asyncio.to_thread(
            video3d.render_scene,
            ws,
            "video",
            captions=captions,
            hud=hud,
            scenes=scenes,
            audio_path=voice_path,
            bgm_path=bgm_path,
            on_progress=_report,
        )
        filename = f"{slug(idea)}-{time.strftime('%Y%m%d-%H%M%S')}-3d.mp4"
        target = await asyncio.to_thread(files.save_video, Path(rendered["video"]), folder, filename)
        w, h = video3d.video_dimensions(aspect)
        asset = db.insert_asset(
            str(target),
            "video",
            w,
            h,
            False,
            {
                "kind": "video3d",
                "projectId": pid,
                "name": target.name,
                "style": style,
                "aspect": aspect,
                "duration": duration,
                "fps": fps,
                "createdAt": time.time(),
            },
        )
        db.update_video3d(
            pid,
            status="done",
            progress=1.0,
            video_path=str(target),
            thumb_path=rendered.get("firstFrame"),
            sheet_path=rendered.get("sheet"),
        )
        db.upsert_folder(str(folder), folder.name, touch=True)
        broker.publish("folder", {"path": str(folder)})
        result_payload = {
            "projectId": pid,
            "videoUrl": files.file_url(target),
            "thumbUrl": files.file_url(rendered["firstFrame"]) if rendered.get("firstFrame") else None,
            "sheetUrl": files.file_url(rendered["sheet"]) if rendered.get("sheet") else None,
            "sceneUrl": f"/api/video3d/{pid}/scene/case/index.html",
            "name": target.name,
        }
        db.execute("UPDATE runs SET done = done + 1 WHERE id = ?", (run_id,))
        self._set_node(
            run_id,
            node_id,
            status="done",
            outputs=json.dumps([asset["id"]]),
            result=json.dumps(result_payload, ensure_ascii=False),
            progress=1.0,
            finished_at=time.time(),
        )
        self.publish_run(run_id)

    async def enhance(self, prompt: str, image_paths: list[Path]) -> str:
        if not prompt.strip():
            raise GraphError("Write a prompt first")
        prompt_file = config.PROMPTS_DIR / ("pe_i2i.txt" if image_paths else "pe_t2i.txt")
        instructions = prompt_file.read_text(encoding="utf-8").strip()
        raw = await provider_client.enhance(prompt, image_paths, instructions)
        return _extract_enhanced_prompt(raw)

    async def cancel(self, run_id: str) -> None:
        run = db.one("SELECT status FROM runs WHERE id = ?", (run_id,))
        if not run or run["status"] not in ACTIVE:
            return
        self.canceled.add(run_id)
        active = [task for (rid, _), task in list(self._tasks.items()) if rid == run_id and not task.done()]
        for task in active:
            task.cancel()
        if active:
            await asyncio.gather(*active, return_exceptions=True)
        self._advance(run_id)


executor = Executor()
