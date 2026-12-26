import io
import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient
from PIL import Image

from app import config
from app.main import app


def _png_bytes(color: tuple[int, int, int] = (100, 150, 200)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (64, 64), color).save(buf, format="PNG")
    return buf.getvalue()


class ApiAndExecutorTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.orig = {
            "HOME": config.HOME,
            "RUNTIME_DIR": config.RUNTIME_DIR,
            "APP_DIR": config.APP_DIR,
            "DB_PATH": config.DB_PATH,
            "UPLOADS_DIR": config.UPLOADS_DIR,
            "THUMBS_DIR": config.THUMBS_DIR,
            "TRASH_DIR": config.TRASH_DIR,
            "DEFAULT_FOLDER": config.DEFAULT_FOLDER,
            "ALLOWED_ROOTS": config.ALLOWED_ROOTS,
            "DEFAULT_API_KEY": config.DEFAULT_API_KEY,
        }
        config.HOME = self.root
        config.RUNTIME_DIR = self.root / "runtime"
        config.APP_DIR = self.root / "app"
        config.DB_PATH = config.APP_DIR / "studio.db"
        config.UPLOADS_DIR = config.APP_DIR / "uploads"
        config.THUMBS_DIR = config.APP_DIR / "thumbs"
        config.TRASH_DIR = config.APP_DIR / "trash"
        config.DEFAULT_FOLDER = self.root / "outputs"
        config.ALLOWED_ROOTS = (self.root,)
        config.DEFAULT_API_KEY = ""

    def tearDown(self) -> None:
        for key, value in self.orig.items():
            setattr(config, key, value)
        self.tmp.cleanup()

    def test_status_and_settings_mask_api_key(self) -> None:
        with TestClient(app, base_url="http://127.0.0.1:8989") as client:
            res = client.get("/api/status")
            self.assertEqual(res.status_code, 200)
            self.assertFalse(res.json()["provider"]["configured"])

            put = client.put(
                "/api/settings",
                json={
                    "provider": {
                        "providerMode": "custom_openai",
                        "apiBase": "https://api.example.com/v1",
                        "apiKey": "sk-top-secret-value-5678",
                        "imageModel": "demo/image",
                        "textModel": "demo/text",
                    }
                },
            )
            self.assertEqual(put.status_code, 200)
            body = put.json()
            self.assertTrue(body["provider"]["configured"])
            self.assertEqual(body["provider"]["apiKeyPreview"], "sk-•••5678")
            self.assertNotIn("sk-top-secret-value-5678", put.text)

            mock_models = {"imageModels": ["demo/image"], "textModels": ["demo/text"], "allModels": ["demo/image", "demo/text"], "total": 2}
            with patch("app.api.provider_client.list_models", new=AsyncMock(return_value=mock_models)):
                models_res = client.post("/api/provider/models", json={})
            self.assertEqual(models_res.status_code, 200)
            self.assertEqual(models_res.json()["imageModels"], ["demo/image"])

    def test_create_and_workflow_crud_with_mocked_provider(self) -> None:
        fake_png = _png_bytes()
        with TestClient(app, base_url="http://127.0.0.1:8989") as client:
            with patch("app.executor.provider_client.generate", new=AsyncMock(return_value=[fake_png])):
                created = client.post(
                    "/api/create",
                    json={"prompt": "minimalist lamp", "aspect": "4:5", "size": "1k", "quality": "standard", "count": 1},
                )
                self.assertEqual(created.status_code, 200)
                run_id = created.json()["runId"]

                detail = {}
                for _ in range(50):
                    detail = client.get(f"/api/runs/{run_id}").json()
                    if detail["status"] in ("done", "failed"):
                        break
                    time.sleep(0.05)
                self.assertEqual(detail["status"], "done", msg=detail.get("error"))
                self.assertEqual(len(detail["outputs"]), 1)

                # Upload an image and run a chained cutout -> generate workflow DAG
                up = client.post("/api/assets/upload", files={"files": ("subject.png", fake_png, "image/png")})
                self.assertEqual(up.status_code, 200)
                asset_id = up.json()[0]["id"]
                wf = client.post("/api/workflows", json={"starter": "cutout", "name": "Cutout Flow"})
                self.assertEqual(wf.status_code, 200)
                wf_data = wf.json()
                wf_id = wf_data["id"]
                graph = wf_data["graph"]
                for node in graph["nodes"]:
                    if node["type"] == "image":
                        node["data"]["asset"] = asset_id
                client.patch(f"/api/workflows/{wf_id}", json={"graph": graph})
                wf_run = client.post(f"/api/workflows/{wf_id}/run")
                self.assertEqual(wf_run.status_code, 200)
                wf_run_id = wf_run.json()["runId"]
                for _ in range(50):
                    wf_detail = client.get(f"/api/runs/{wf_run_id}").json()
                    if wf_detail["status"] in ("done", "failed"):
                        break
                    time.sleep(0.05)
                self.assertEqual(wf_detail["status"], "done", msg=wf_detail.get("error"))
                self.assertEqual(len(wf_detail["outputs"]), 2)

                listed = client.get("/api/workflows").json()
                self.assertTrue(any(item["id"] == wf_id for item in listed))
                deleted = client.delete(f"/api/workflows/{wf_id}")
                self.assertEqual(deleted.status_code, 204)

    def test_social_set_prompt_plan_workflow_dag(self) -> None:
        import json

        fake_png = _png_bytes()
        planned_prompts = [
            "Wide 16:9 banner hero shot of KOL holding ceramic serum bottle",
            "Square 1:1 three-quarter studio shot of KOL and serum bottle",
            "Square 1:1 close-up portrait of KOL with serum bottle",
            "Square 1:1 lifestyle shot in sunlit bathroom",
            "Square 1:1 detail shot showing product texture",
        ]
        mock_enhance = AsyncMock(return_value=json.dumps({"prompts": planned_prompts}))
        mock_generate = AsyncMock(return_value=[fake_png])

        with TestClient(app, base_url="http://127.0.0.1:8989") as client:
            up = client.post(
                "/api/assets/upload",
                files=[
                    ("files", ("kol.png", fake_png, "image/png")),
                    ("files", ("prod1.png", fake_png, "image/png")),
                    ("files", ("prod2.png", fake_png, "image/png")),
                    ("files", ("prod3.png", fake_png, "image/png")),
                ],
            )
            self.assertEqual(up.status_code, 200)
            asset_ids = [item["id"] for item in up.json()]
            kol_asset_id, prod_asset_ids = asset_ids[0], asset_ids[1:]

            wf = client.post("/api/workflows", json={"starter": "social_set", "name": "Social Campaign Test"})
            self.assertEqual(wf.status_code, 200)
            wf_data = wf.json()
            wf_id = wf_data["id"]
            graph = wf_data["graph"]
            self.assertEqual(len(graph["edges"]), 7)
            for node in graph["nodes"]:
                if node["type"] == "kol":
                    node["data"]["assets"] = [kol_asset_id]
                elif node["type"] == "product":
                    node["data"]["assets"] = prod_asset_ids
                elif node["type"] == "promptPlan":
                    node["data"]["prompt"] = "Minimalist glass serum bottle for morning skincare"
            save_res = client.put(f"/api/workflows/{wf_id}", json={"name": "Social Set Saved", "graph": graph})
            self.assertEqual(save_res.status_code, 200)
            self.assertEqual(save_res.json()["name"], "Social Set Saved")
            saved_p1 = next(n for n in save_res.json()["graph"]["nodes"] if n["id"] == "p1")
            self.assertEqual(saved_p1["data"]["prompt"], "Minimalist glass serum bottle for morning skincare")

            with (
                patch("app.executor.provider_client.enhance", new=mock_enhance),
                patch("app.executor.provider_client.generate", new=mock_generate),
            ):
                run_res = client.post(f"/api/workflows/{wf_id}/run")
                self.assertEqual(run_res.status_code, 200)
                run_id = run_res.json()["runId"]
                detail = {}
                for _ in range(80):
                    detail = client.get(f"/api/runs/{run_id}").json()
                    if detail["status"] in ("done", "failed"):
                        break
                    time.sleep(0.05)

            self.assertEqual(detail["status"], "done", msg=detail.get("error"))
            self.assertEqual(detail["total"], 5)
            self.assertEqual(detail["done"], 5)
            self.assertEqual(len(detail["outputs"]), 5)
            mock_enhance.assert_awaited_once()
            assert mock_enhance.await_args is not None
            enhance_prompt = mock_enhance.await_args.args[0]
            self.assertIn("TARGET OUTPUT SLOTS", enhance_prompt)
            self.assertIn("ATTACHED REFERENCES", enhance_prompt)
            self.assertIn("KOL 1", enhance_prompt)
            self.assertIn("PRODUCT 3", enhance_prompt)
            self.assertIn("16:9", enhance_prompt)
            self.assertIn("1:1", enhance_prompt)
            self.assertEqual(mock_generate.await_count, 5)
            for call in mock_generate.await_args_list:
                self.assertEqual(len(call.kwargs["image_paths"]), 4)
                self.assertEqual(call.kwargs["image_labels"], ["KOL 1", "PRODUCT 1", "PRODUCT 2", "PRODUCT 3"])
            used_prompts = {call.kwargs["prompt"] for call in mock_generate.await_args_list}
            self.assertEqual(used_prompts, set(planned_prompts))
            used_aspects = sorted(call.kwargs["aspect"] for call in mock_generate.await_args_list)
            self.assertEqual(used_aspects, ["16:9", "1:1", "1:1", "1:1", "1:1"])
            self.assertIsNotNone(detail["nodes"]["p1"]["result"])

    def test_social_set_allows_empty_optional_kol_or_product(self) -> None:
        fake_png = _png_bytes()
        mock_enhance = AsyncMock(return_value=json.dumps({"prompts": ["p1", "p2", "p3", "p4", "p5"]}))
        mock_generate = AsyncMock(return_value=[fake_png])
        with TestClient(app, base_url="http://127.0.0.1:8989") as client:
            up = client.post("/api/assets/upload", files={"files": ("prod.png", fake_png, "image/png")})
            self.assertEqual(up.status_code, 200)
            prod_id = up.json()[0]["id"]
            wf = client.post("/api/workflows", json={"starter": "social_set", "name": "Product Only"})
            wf_id = wf.json()["id"]
            graph = wf.json()["graph"]
            for node in graph["nodes"]:
                if node["type"] == "product":
                    node["data"]["assets"] = [prod_id]
                elif node["type"] == "promptPlan":
                    node["data"]["prompt"] = "Keep blueprint intact"
            client.put(f"/api/workflows/{wf_id}", json={"graph": graph})
            with (
                patch("app.executor.provider_client.enhance", new=mock_enhance),
                patch("app.executor.provider_client.generate", new=mock_generate),
            ):
                run_res = client.post(f"/api/workflows/{wf_id}/run")
                self.assertEqual(run_res.status_code, 200)
                run_id = run_res.json()["runId"]
                detail = {}
                for _ in range(80):
                    detail = client.get(f"/api/runs/{run_id}").json()
                    if detail["status"] in ("done", "failed"):
                        break
                    time.sleep(0.05)
            self.assertEqual(detail["status"], "done", msg=detail.get("error"))
            for call in mock_generate.await_args_list:
                self.assertEqual(call.kwargs["image_labels"], ["PRODUCT 1"])
            assert mock_enhance.await_args is not None
            sys_instructions = mock_enhance.await_args.args[2]
            self.assertIn("VISIBLY DISTINCT pose", sys_instructions)
            self.assertIn("zero brand drift", sys_instructions)
            self.assertIn("automatically adapt", sys_instructions)
            self.assertIn("NEVER refuse", sys_instructions)

            # Without a Product Reference image, enforce one consistent unbranded design across all slots
            mock_enhance_no_prod = AsyncMock(return_value=json.dumps({"prompts": ["p1", "p2", "p3", "p4", "p5"]}))
            mock_gen_no_prod = AsyncMock(return_value=[fake_png])
            for node in graph["nodes"]:
                if node["type"] == "product":
                    node["data"]["assets"] = []
            client.put(f"/api/workflows/{wf_id}", json={"graph": graph})
            with (
                patch("app.executor.provider_client.enhance", new=mock_enhance_no_prod),
                patch("app.executor.provider_client.generate", new=mock_gen_no_prod),
            ):
                run_res2 = client.post(f"/api/workflows/{wf_id}/run")
                self.assertEqual(run_res2.status_code, 200)
                run_id2 = run_res2.json()["runId"]
                detail2 = {}
                for _ in range(80):
                    detail2 = client.get(f"/api/runs/{run_id2}").json()
                    if detail2["status"] in ("done", "failed"):
                        break
                    time.sleep(0.05)
            self.assertEqual(detail2["status"], "done", msg=detail2.get("error"))
            assert mock_enhance_no_prod.await_args is not None
            sys_no_prod = mock_enhance_no_prod.await_args.args[2]
            self.assertIn("NO PRODUCT reference image is attached", sys_no_prod)
            self.assertIn("NEVER invent real-world brand names", sys_no_prod)

    def test_prompt_plan_out_of_range_slot_rejected_before_run(self) -> None:
        fake_png = _png_bytes()
        with TestClient(app, base_url="http://127.0.0.1:8989") as client:
            up = client.post("/api/assets/upload", files={"files": ("kol.png", fake_png, "image/png")})
            self.assertEqual(up.status_code, 200)
            kol_asset_id = up.json()[0]["id"]

            wf = client.post("/api/workflows", json={"starter": "social_set", "name": "Stale Social Set"})
            self.assertEqual(wf.status_code, 200)
            wf_id = wf.json()["id"]
            graph = wf.json()["graph"]
            for node in graph["nodes"]:
                if node["type"] == "kol":
                    node["data"]["assets"] = [kol_asset_id]
                elif node["type"] == "promptPlan":
                    node["data"]["prompt"] = "Minimalist serum bottle"
                    node["data"]["count"] = 3
            save_res = client.put(f"/api/workflows/{wf_id}", json={"graph": graph})
            self.assertEqual(save_res.status_code, 200)

            run_res = client.post(f"/api/workflows/{wf_id}/run")
            self.assertEqual(run_res.status_code, 400)
            self.assertIn("only outputs 3 prompt(s)", str(run_res.json()))

    def test_clear_finished_runs_endpoint(self) -> None:
        fake_png = _png_bytes()
        mock_generate = AsyncMock(return_value=[fake_png])
        with TestClient(app, base_url="http://127.0.0.1:8989") as client:
            with patch("app.executor.provider_client.generate", new=mock_generate):
                res = client.post("/api/create", json={"prompt": "A small test icon", "count": 1})
                self.assertEqual(res.status_code, 200)
                run_id = res.json()["runId"]
                for _ in range(80):
                    detail = client.get(f"/api/runs/{run_id}").json()
                    if detail["status"] in ("done", "failed"):
                        break
                    time.sleep(0.05)
                self.assertEqual(detail["status"], "done")

            self.assertTrue(any(r["id"] == run_id for r in client.get("/api/runs").json()))
            cleared = client.delete("/api/runs")
            self.assertEqual(cleared.status_code, 200)
            self.assertGreaterEqual(cleared.json()["deleted"], 1)
            self.assertFalse(any(r["id"] == run_id for r in client.get("/api/runs").json()))

    def test_parse_prompt_list_xml_and_lenient_json(self) -> None:
        from app.executor import _parse_prompt_list

        xml_raw = (
            "<prompt>\n"
            "=== SLOT 1 ===\n"
            'Keep "exact" wording and\nraw newlines.\n'
            "</prompt>\n"
            "<prompt>\n"
            "=== SLOT 2 ===\n"
            "Balanced square shot.\n"
            "</prompt>"
        )
        parsed_xml = _parse_prompt_list(xml_raw, 2)
        self.assertEqual(len(parsed_xml), 2)
        self.assertIn('"exact"', parsed_xml[0])
        self.assertIn("===", parsed_xml[1])

        json_raw = '{"prompts": ["line 1\nline 2", "second prompt",]}'
        parsed_json = _parse_prompt_list(json_raw, 2)
        self.assertEqual(parsed_json, ["line 1\nline 2", "second prompt"])

        extra_xml = "<prompt>One</prompt><prompt>Two</prompt><prompt>Three</prompt>"
        self.assertEqual(_parse_prompt_list(extra_xml, 2), ["One", "Two"])

        extra_json = '{"prompts": ["A", "B", "C"]}'
        self.assertEqual(_parse_prompt_list(extra_json, 2), ["A", "B"])

    def test_prompt_plan_retries_once_on_parse_error(self) -> None:
        fake_png = _png_bytes()
        mock_enhance = AsyncMock(
            side_effect=[
                "Sure! Here is a non-tagged draft that cannot be parsed.",
                "<prompt>Slot 1 banner</prompt>\n<prompt>Slot 2 square</prompt>",
            ]
        )
        mock_generate = AsyncMock(return_value=[fake_png])

        with TestClient(app, base_url="http://127.0.0.1:8989") as client:
            wf = client.post("/api/workflows", json={"starter": "blank", "name": "Repair Retry Test"})
            wf_id = wf.json()["id"]
            graph = {
                "nodes": [
                    {
                        "id": "p1",
                        "type": "promptPlan",
                        "position": {"x": 0, "y": 0},
                        "data": {"prompt": "Minimalist mug", "count": 2, "inputs": []},
                    },
                    {
                        "id": "g1",
                        "type": "generate",
                        "position": {"x": 400, "y": -100},
                        "data": {"prompt": "", "inputs": [], "aspect": "16:9", "size": "1k", "quality": "standard", "count": 1},
                    },
                    {
                        "id": "g2",
                        "type": "generate",
                        "position": {"x": 400, "y": 100},
                        "data": {"prompt": "", "inputs": [], "aspect": "1:1", "size": "1k", "quality": "standard", "count": 1},
                    },
                ],
                "edges": [
                    {"id": "e1", "source": "p1", "sourceHandle": "p1", "target": "g1"},
                    {"id": "e2", "source": "p1", "sourceHandle": "p2", "target": "g2"},
                ],
            }
            client.put(f"/api/workflows/{wf_id}", json={"graph": graph})
            with (
                patch("app.executor.provider_client.enhance", new=mock_enhance),
                patch("app.executor.provider_client.generate", new=mock_generate),
            ):
                run_id = client.post(f"/api/workflows/{wf_id}/run").json()["runId"]
                detail = {}
                for _ in range(80):
                    detail = client.get(f"/api/runs/{run_id}").json()
                    if detail["status"] in ("done", "failed"):
                        break
                    time.sleep(0.05)

            self.assertEqual(detail["status"], "done", msg=detail.get("error"))
            self.assertEqual(mock_enhance.await_count, 2)
            assert mock_enhance.await_args_list[1].args[0].count("FORMAT CORRECTION") == 1
            self.assertEqual(mock_generate.await_count, 2)

    def test_social_set_runs_five_generators_in_parallel(self) -> None:
        import asyncio

        fake_png = _png_bytes()
        in_flight = 0
        max_in_flight = 0

        async def _delayed_generate(**_kwargs):
            nonlocal in_flight, max_in_flight
            in_flight += 1
            max_in_flight = max(max_in_flight, in_flight)
            try:
                await asyncio.sleep(0.15)
                return [fake_png]
            finally:
                in_flight -= 1

        mock_enhance = AsyncMock(return_value=json.dumps({"prompts": ["p1", "p2", "p3", "p4", "p5"]}))

        with TestClient(app, base_url="http://127.0.0.1:8989") as client:
            wf = client.post("/api/workflows", json={"starter": "social_set", "name": "Parallel Social"})
            wf_id = wf.json()["id"]
            graph = wf.json()["graph"]
            for node in graph["nodes"]:
                if node["type"] == "promptPlan":
                    node["data"]["prompt"] = "Minimalist serum"
            client.put(f"/api/workflows/{wf_id}", json={"graph": graph})
            with (
                patch("app.executor.provider_client.enhance", new=mock_enhance),
                patch("app.executor.provider_client.generate", new=_delayed_generate),
            ):
                t0 = time.monotonic()
                run_id = client.post(f"/api/workflows/{wf_id}/run").json()["runId"]
                detail = {}
                for _ in range(100):
                    detail = client.get(f"/api/runs/{run_id}").json()
                    if detail["status"] in ("done", "failed"):
                        break
                    time.sleep(0.02)
                elapsed = time.monotonic() - t0

            self.assertEqual(detail["status"], "done", msg=detail.get("error"))
            self.assertEqual(len(detail["outputs"]), 5)
            self.assertEqual(max_in_flight, 5)
            self.assertLess(elapsed, 0.55)

    def test_create_count_four_fans_out_in_parallel(self) -> None:
        import asyncio

        fake_png = _png_bytes()
        in_flight = 0
        max_in_flight = 0

        async def _delayed_generate(**_kwargs):
            nonlocal in_flight, max_in_flight
            in_flight += 1
            max_in_flight = max(max_in_flight, in_flight)
            try:
                await asyncio.sleep(0.15)
                return [fake_png]
            finally:
                in_flight -= 1

        with TestClient(app, base_url="http://127.0.0.1:8989") as client:
            with patch("app.executor.provider_client.generate", new=_delayed_generate):
                t0 = time.monotonic()
                run_id = client.post("/api/create", json={"prompt": "Studio lamp", "count": 4}).json()["runId"]
                detail = {}
                for _ in range(100):
                    detail = client.get(f"/api/runs/{run_id}").json()
                    if detail["status"] in ("done", "failed"):
                        break
                    time.sleep(0.02)
                elapsed = time.monotonic() - t0

            self.assertEqual(detail["status"], "done", msg=detail.get("error"))
            self.assertEqual(len(detail["outputs"]), 4)
            self.assertEqual(max_in_flight, 4)
            self.assertLess(elapsed, 0.55)

    def test_long_blueprint_uses_distillation_and_bounded_max_tokens(self) -> None:
        fake_png = _png_bytes()
        mock_enhance = AsyncMock(return_value="<prompt>A</prompt><prompt>B</prompt><prompt>C</prompt>")
        mock_generate = AsyncMock(return_value=[fake_png])
        long_prompt = ("Detailed editorial skincare visual blueprint directive. " * 80).strip()
        self.assertGreater(len(long_prompt), 2800)

        with TestClient(app, base_url="http://127.0.0.1:8989") as client:
            wf = client.post("/api/workflows", json={"starter": "social_set", "name": "Long Blueprint"})
            wf_id = wf.json()["id"]
            graph = wf.json()["graph"]
            graph["nodes"] = [n for n in graph["nodes"] if n["id"] not in ("g4", "g5")]
            graph["edges"] = [e for e in graph["edges"] if e["target"] not in ("g4", "g5")]
            for node in graph["nodes"]:
                if node["type"] == "promptPlan":
                    node["data"]["prompt"] = long_prompt
                    node["data"]["count"] = 3
            client.put(f"/api/workflows/{wf_id}", json={"graph": graph})
            with (
                patch("app.executor.provider_client.enhance", new=mock_enhance),
                patch("app.executor.provider_client.generate", new=mock_generate),
            ):
                run_id = client.post(f"/api/workflows/{wf_id}/run").json()["runId"]
                detail = {}
                for _ in range(100):
                    detail = client.get(f"/api/runs/{run_id}").json()
                    if detail["status"] in ("done", "failed"):
                        break
                    time.sleep(0.02)

            self.assertEqual(detail["status"], "done", msg=detail.get("error"))
            assert mock_enhance.await_args is not None
            sys_inst = mock_enhance.await_args.args[2]
            self.assertIn("1,200–2,000 characters", sys_inst)
            self.assertEqual(mock_enhance.await_args.kwargs.get("max_tokens"), 4400)


if __name__ == "__main__":
    unittest.main()
