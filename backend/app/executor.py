"""Persisted workflow scheduler backed by the CKEY image and chat APIs."""
import asyncio
import json
import logging
import re
import time
import unicodedata
from pathlib import Path
from typing import Any

from fastapi import HTTPException

from . import config, db, files
from .events import broker
from .ckey_api import CkeyAPIError, ckey_client

log = logging.getLogger("studio.executor")
ACTIVE = ("queued", "running")
ENDED = ("failed", "skipped", "canceled")
RESTART_MESSAGE = "Interrupted by an app restart"


class GraphError(ValueError):
    """The graph can't run as it is; the message is shown to the user."""


def node_units(node: dict) -> int:
    if node["type"] == "generate":
        return max(1, min(4, int((node.get("data") or {}).get("count") or 1)))
    return 1 if node["type"] == "removeBackground" else 0


def ordered_inputs(node: dict, edges: list[dict]) -> list[str]:
    """Sources in the node's chosen order, followed by other connected sources."""
    sources: list[str] = []
    for edge in edges:
        if edge["target"] == node["id"] and edge["source"] not in sources:
            sources.append(edge["source"])
    preferred = [source for source in (node.get("data") or {}).get("inputs") or [] if source in sources]
    return preferred + [source for source in sources if source not in preferred]


def parse_graph(graph: dict) -> tuple[dict[str, dict], list[dict]]:
    nodes = {
        node["id"]: node for node in graph.get("nodes", [])
        if isinstance(node, dict) and node.get("id") and node.get("type") != "note"
    }
    edges = [
        edge for edge in graph.get("edges", [])
        if isinstance(edge, dict) and edge.get("source") in nodes and edge.get("target") in nodes
    ]
    return nodes, edges


def save_folder(raw: str) -> Path:
    try:
        return files.safe_dest(raw)
    except HTTPException as error:
        raise GraphError("That save folder isn't allowed") from error


def validate(graph: dict) -> tuple[dict[str, dict], list[dict]]:
    nodes, edges = parse_graph(graph)
    if not any(node.get("type") in ("generate", "removeBackground") for node in nodes.values()):
        raise GraphError("Add a Generate or Remove background node")

    for node in nodes.values():
        kind, data = node.get("type"), node.get("data") or {}
        inputs = ordered_inputs(node, edges)
        if data.get("folder"):
            save_folder(str(data["folder"]))
        if kind == "image":
            asset = db.get_asset(data.get("asset") or "")
            if not asset:
                raise GraphError("Choose a picture for every Image node")
            if not Path(asset["path"]).is_file():
                raise GraphError(f"The picture “{Path(asset['path']).name}” no longer exists")
        elif kind == "generate":
            if not str(data.get("prompt") or "").strip():
                raise GraphError("Add a prompt to every Generate node")
            if len(inputs) > config.MAX_INPUTS:
                raise GraphError(f"A Generate node takes at most {config.MAX_INPUTS} images")
        elif kind == "removeBackground":
            if len(inputs) != 1:
                raise GraphError("Connect exactly one image to Remove background")
        else:
            raise GraphError(f"Unknown node type: {kind}")

    indegree = {node_id: 0 for node_id in nodes}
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
        "id": asset["id"], "name": asset_name(asset), "path": asset["path"],
        "url": files.file_url(asset["path"]), "thumb": files.thumb_url(asset["path"]),
        "width": asset["width"] or 0, "height": asset["height"] or 0, "hasAlpha": bool(asset["has_alpha"]),
    }


def output_json(asset: dict) -> dict:
    return {
        "id": asset["id"], "url": files.file_url(asset["path"]), "thumb": files.thumb_url(asset["path"]),
        "path": asset["path"], "name": asset_name(asset),
    }


def _outputs(ids: list[str], assets: dict[str, dict]) -> list[dict]:
    return [output_json(assets[asset_id]) for asset_id in ids if asset_id in assets and Path(assets[asset_id]["path"]).is_file()]


class Executor:
    """Coordinates DAG nodes, persists run state and publishes UI events."""

    def __init__(self) -> None:
        self._tasks: dict[tuple[str, str], asyncio.Task] = {}
        self.canceled: set[str] = set()

    def recover(self) -> None:
        now = time.time()
        for row in db.all_rows("SELECT id FROM runs WHERE status IN ('queued', 'running')"):
            db.execute(
                "UPDATE run_nodes SET status = 'failed', error = ?, finished_at = ? "
                "WHERE run_id = ? AND status IN ('queued', 'running')",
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
        work = [row for row in rows if nodes.get(row["node_id"], {}).get("type") in ("generate", "removeBackground")]
        work.sort(key=lambda row: (row["finished_at"] or row["started_at"] or float("inf")))
        ids = [asset_id for row in work for asset_id in json.loads(row["outputs"])]
        outputs = _outputs(ids, db.assets_by_ids(ids))[-12:]
        total = run["total"] or 1
        progress = sum(
            (1.0 if row["status"] == "done" else row["progress"]) * node_units(nodes[row["node_id"]])
            for row in work
        ) / total
        current = next(
            ({"nodeId": row["node_id"], "step": 0, "steps": 0} for row in work if row["status"] == "running"),
            None,
        )
        number = None
        if run["workflow_id"]:
            number = db.one(
                "SELECT COUNT(*) AS n FROM runs WHERE workflow_id = ? AND created_at <= ?",
                (run["workflow_id"], run["created_at"]),
            )["n"]
        return {
            "id": run["id"], "kind": run["kind"], "workflowId": run["workflow_id"], "name": run["name"],
            "number": number, "status": run["status"], "total": run["total"], "done": run["done"],
            "progress": round(min(1.0, progress), 4), "createdAt": run["created_at"],
            "startedAt": run["started_at"], "finishedAt": run["finished_at"], "error": run["error"],
            "thumbs": [output["thumb"] for output in reversed(outputs[-4:])],
            "outputs": outputs, "current": current,
        }

    def detail(self, run: dict) -> dict:
        rows = db.all_rows("SELECT * FROM run_nodes WHERE run_id = ?", (run["id"],))
        ids = [asset_id for row in rows for asset_id in json.loads(row["outputs"])]
        assets = db.assets_by_ids(ids)
        return {
            **self.summary(run, rows), "graph": json.loads(run["graph"]), "folder": run["folder"],
            "nodes": {row["node_id"]: self._node_state(row, assets) for row in rows},
        }

    @staticmethod
    def _node_state(row: dict, assets: dict[str, dict]) -> dict:
        return {
            "status": row["status"], "progress": row["progress"], "step": 0, "steps": 0,
            "error": row["error"], "outputs": _outputs(json.loads(row["outputs"]), assets),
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
        self, graph: dict, *, kind: str, name: str, folder: str,
        workflow_id: str | None = None, reuse: dict[str, list[str]] | None = None,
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
            if node["type"] == "image":
                status, outputs = "done", [node["data"]["asset"]]
            elif node_id in reuse:
                status, outputs = "done", reuse[node_id]
            else:
                status, outputs = "waiting", []
            db.execute(
                "INSERT INTO run_nodes(run_id, node_id, status, progress, outputs, finished_at) VALUES(?, ?, ?, ?, ?, ?)",
                (run_id, node_id, status, 1.0 if status == "done" else 0.0, json.dumps(outputs), now if status == "done" else None),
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
                ids = json.loads(row["outputs"])
                assets = db.assets_by_ids(ids)
                if ids and all(asset_id in assets and Path(assets[asset_id]["path"]).is_file() for asset_id in ids):
                    reuse[row["node_id"]] = ids
        nodes, _ = parse_graph(json.loads(run["graph"]))
        reuse = {node_id: ids for node_id, ids in reuse.items() if nodes.get(node_id, {}).get("type") != "image"}
        return self.start(
            json.loads(run["graph"]), kind=run["kind"], name=run["name"], folder=run["folder"],
            workflow_id=run["workflow_id"], reuse=reuse,
        )

    def _advance(self, run_id: str) -> None:
        run = db.one("SELECT * FROM runs WHERE id = ?", (run_id,))
        if not run or run["status"] not in ACTIVE:
            return
        nodes, edges = parse_graph(json.loads(run["graph"]))
        states = {
            row["node_id"]: row["status"]
            for row in db.all_rows("SELECT node_id, status FROM run_nodes WHERE run_id = ?", (run_id,))
        }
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
        work = [states[node_id] for node_id, node in nodes.items() if node["type"] != "image"]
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
        except Exception as error:  # API errors are shown; unexpected errors are logged server-side.
            if not isinstance(error, (GraphError, CkeyAPIError, OSError)):
                log.exception("node %s of run %s failed", node_id, run_id)
            self._set_node(run_id, node_id, status="failed", error=str(error) or type(error).__name__, finished_at=time.time())
        finally:
            self._tasks.pop((run_id, node_id), None)
            self._advance(run_id)

    def _input_assets(self, run_id: str, node: dict, edges: list[dict]) -> list[dict]:
        assets = []
        for source in ordered_inputs(node, edges):
            row = db.one("SELECT outputs FROM run_nodes WHERE run_id = ? AND node_id = ?", (run_id, source))
            ids = json.loads(row["outputs"]) if row else []
            asset = db.get_asset(ids[0]) if ids else None
            if not asset or not Path(asset["path"]).is_file():
                raise FileNotFoundError("An input image is missing")
            assets.append(asset)
        return assets

    async def _execute(self, run_id: str, node_id: str) -> None:
        run = db.one("SELECT * FROM runs WHERE id = ?", (run_id,))
        assert run
        nodes, edges = parse_graph(json.loads(run["graph"]))
        node = nodes[node_id]
        data = node.get("data") or {}
        inputs = self._input_assets(run_id, node, edges)
        folder = save_folder(data.get("folder") or run["folder"])

        if node["type"] == "removeBackground":
            prompt, quality, count, transparent, aspect, size, avoid = (
                "Remove the background cleanly and preserve the subject", data.get("quality") or "standard",
                1, True, "auto", "1k", "",
            )
        else:
            prompt = str(data.get("prompt") or "").strip()
            quality = data.get("quality") or "standard"
            count = node_units(node)
            transparent = bool(data.get("transparent"))
            aspect, size = data.get("aspect") or "auto", data.get("size") or "1k"
            avoid = str(data.get("avoid") or (data.get("advanced") or {}).get("negative") or "").strip()
            if data.get("autoImprove"):
                prompt = await self.enhance(prompt, [Path(asset["path"]) for asset in inputs])

        results = await ckey_client.generate(
            prompt=prompt,
            image_paths=[Path(asset["path"]) for asset in inputs],
            aspect=aspect,
            size=size,
            quality=quality,
            count=count,
            transparent=transparent,
            avoid=avoid,
        )
        if not results:
            raise CkeyAPIError("CKEY finished without returning an image.")

        meta_base = {
            "kind": node["type"], "prompt": prompt, "avoid": avoid, "quality": quality,
            "aspect": aspect, "size": size, "transparent": transparent,
            "inputs": [asset_json(asset)["name"] for asset in inputs],
            "model": ckey_client.image_model,
        }
        for index, image_bytes in enumerate(results):
            if run_id in self.canceled:
                raise asyncio.CancelledError
            seed = index + 1
            meta = {**meta_base, "variation": seed, "createdAt": time.time()}
            if node["type"] == "removeBackground":
                filename = f"{slug(Path(asset_json(inputs[0])['name']).stem, 60)}-cutout.png"
            else:
                filename = f"{slug(prompt)}-{time.strftime('%Y%m%d-%H%M%S')}-{seed}.png"
            target, width, height, alpha = await asyncio.to_thread(
                files.save_result, image_bytes, folder, filename, meta, transparent,
            )
            asset = db.insert_asset(
                str(target), "generated", width, height, alpha,
                {**meta, "width": width, "height": height},
            )
            db.upsert_folder(str(folder), folder.name, touch=True)
            broker.publish("folder", {"path": str(folder)})
            row = db.one("SELECT outputs FROM run_nodes WHERE run_id = ? AND node_id = ?", (run_id, node_id))
            outputs = json.loads(row["outputs"]) + [asset["id"]]
            db.execute("UPDATE runs SET done = done + 1 WHERE id = ?", (run_id,))
            self._set_node(run_id, node_id, outputs=json.dumps(outputs), progress=(index + 1) / max(1, count))
            self.publish_run(run_id)

        self._set_node(run_id, node_id, status="done", progress=1.0, finished_at=time.time())

    async def enhance(self, prompt: str, image_paths: list[Path]) -> str:
        if not prompt.strip():
            raise GraphError("Write a prompt first")
        prompt_file = config.PROMPTS_DIR / ("pe_i2i.txt" if image_paths else "pe_t2i.txt")
        instructions = prompt_file.read_text().strip()
        return await ckey_client.enhance(prompt, image_paths, instructions)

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
