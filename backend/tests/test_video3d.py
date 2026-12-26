"""Tests for the pure-code 3D Studio Motion video engine, SFX mixer, API routes, and workflow node."""

from __future__ import annotations

import asyncio
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient
from PIL import Image

from app import config, db, executor, main, starters, tts, video3d


def _sample_scene_js(label: str = "hero") -> str:
    return (
        "export function createScene({ THREE, scene, camera }) {\n"
        f"  const mesh = new THREE.Mesh(new THREE.BoxGeometry(1, 1, 1), new THREE.MeshStandardMaterial());\n"
        f"  mesh.name = '{label}';\n"
        "  scene.add(mesh);\n"
        "  return function update(t) {\n"
        "    mesh.rotation.y = t * 0.8;\n"
        "    camera.lookAt(0, 0, 0);\n"
        "  };\n"
        "}\n"
    )


class Video3DEngineTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self._orig = (config.APP_DIR, config.DB_PATH, config.VIDEO3D_DIR, config.DEFAULT_FOLDER)
        config.APP_DIR = root / "app"
        config.DB_PATH = config.APP_DIR / "studio.db"
        config.VIDEO3D_DIR = config.APP_DIR / "video3d"
        config.DEFAULT_FOLDER = root / "outputs"
        config.DEFAULT_FOLDER.mkdir(parents=True, exist_ok=True)
        db.init()

    def tearDown(self) -> None:
        config.APP_DIR, config.DB_PATH, config.VIDEO3D_DIR, config.DEFAULT_FOLDER = self._orig
        self.tmp.cleanup()

    def _make_png(self, name: str = "sample.png", size: tuple[int, int] = (200, 100)) -> Path:
        path = Path(self.tmp.name) / name
        Image.new("RGB", size, (30, 120, 220)).save(path, "PNG")
        return path

    def test_extract_scene_code_and_rejects_imports(self) -> None:
        raw = f"<think>plan</think>\n```javascript\n{_sample_scene_js()}\n```"
        self.assertIn("export function createScene", video3d.extract_scene_code(raw))
        with self.assertRaises(ValueError):
            video3d.extract_scene_code("import * as THREE from 'three';\nexport function createScene() {}")
        with self.assertRaises(ValueError):
            video3d.extract_scene_code("console.log('missing')")

    def test_generate_script_normalizes_scenes(self) -> None:
        mock_reply = json.dumps(
            {
                "scenes": [
                    {"title": "Intro", "start": 0, "end": 3, "camera": "Board", "visual": "Hook", "caption": "×37"},
                    {"title": "Example", "start": 3, "end": 6, "camera": "Board", "visual": "Card", "caption": "Habit"},
                    {"title": "Proof", "start": 6, "end": 12, "camera": "Board", "visual": "Steps", "caption": "Done"},
                ]
            }
        )
        with patch.object(video3d.provider_client, "enhance", new=AsyncMock(return_value=mock_reply)):
            scenes = asyncio.run(
                video3d.generate_script(idea="1% rule", style="stickman_light", aspect="9:16", duration=8.0, image_paths=[])
            )
        self.assertEqual(len(scenes), 3)
        self.assertEqual(scenes[0]["start"], 0.0)
        self.assertEqual(scenes[-1]["end"], 8.0)

    def test_normalize_style_maps_legacy_and_hybrid(self) -> None:
        self.assertEqual(video3d.DEFAULT_STYLE, "editorial")
        self.assertEqual(video3d.normalize_style("stickman_light"), "editorial")
        self.assertEqual(video3d.normalize_style("unknown"), "editorial")
        self.assertEqual(video3d.normalize_style(None), "editorial")
        self.assertEqual(video3d.normalize_style("hybrid"), "editorial")

    def test_write_scene_workspace_copies_assets_and_manifest(self) -> None:
        img = self._make_png("product.png", (300, 150))
        ws = video3d.workspace_dir("proj1")
        video3d.write_scene_workspace(
            ws,
            code=_sample_scene_js(),
            settings={"width": 720, "height": 1280, "fps": 24, "frames": 96, "style": "editorial"},
            scenes=[{"index": 1, "title": "Intro", "layout": "hook", "start": 0, "end": 4, "imageKey": "img_0"}],
            asset_paths=[img],
        )
        self.assertTrue((ws / "case" / "index.html").is_file())
        self.assertTrue((ws / "case" / "scene.js").is_file())
        self.assertTrue((ws / "assets" / "img_0.png").is_file())
        html = (ws / "case" / "index.html").read_text(encoding="utf-8")
        self.assertNotIn('id="topbar"', html)
        self.assertNotIn('id="caption-wrap"', html)
        self.assertNotIn('id="hybrid-layer"', html)
        self.assertNotIn(".visual-frame", html)
        self.assertNotIn(".visual-kb-img", html)
        self.assertIn("#faf9f6", html)
        self.assertIn('id="stage-canvas"', html)
        self.assertIn('id="svg-stage"', html)
        self.assertIn('id="stickman-dock"', html)
        self.assertIn("hook-burst", html)
        host_js = (ws / "case" / "host.js").read_text(encoding="utf-8")
        self.assertIn("render3DScene", host_js)
        self.assertIn("animateSceneSvg", host_js)
        self.assertIn("drawIsoBox", host_js)
        self.assertIn("render3DHook", host_js)
        self.assertIn("render3DArchitecture", host_js)
        self.assertIn("render3DSteps", host_js)
        self.assertIn("render3DCompare", host_js)
        self.assertIn("render3DChart", host_js)
        self.assertIn("render3DExample", host_js)
        self.assertIn("renderStickman", host_js)
        self.assertNotIn("renderVisualFrame", host_js)
        self.assertNotIn("resolveSceneImage", host_js)
        self.assertNotIn("updateCaption", host_js)
        self.assertIn('"key": "img_0"', host_js)

    def test_sanitize_scene_svg_strips_scripts_and_keeps_anim(self) -> None:
        dirty = (
            '<svg viewBox="0 0 600 400" onload="alert(1)">'
            "<script>alert(2)</script>"
            "<foreignObject><div>bad</div></foreignObject>"
            '<image href="https://evil.test/x.png"/>'
            '<g data-anim="steam"><path d="M10 10 C 12 0, 18 0, 20 -10"/></g>'
            "</svg>"
        )
        clean = video3d.sanitize_scene_svg(dirty)
        self.assertTrue(clean.startswith("<svg"))
        self.assertTrue(clean.endswith("</svg>"))
        self.assertIn('data-anim="steam"', clean)
        self.assertNotIn("<script", clean)
        self.assertNotIn("onload=", clean)
        self.assertNotIn("foreignObject", clean)
        self.assertNotIn("<image", clean)
        self.assertEqual(video3d.sanitize_scene_svg("<div>not svg</div>"), "")

    def test_build_and_validate_uses_whiteboard_without_llm(self) -> None:
        calls = 0

        def fake_render(ws: Path, mode: str, **kwargs: Any) -> dict[str, Any]:
            nonlocal calls
            calls += 1
            return {"firstFrame": str(ws / "first_frame.png"), "sheet": str(ws / "preview.png"), "validated": True}

        with (
            patch.object(video3d.provider_client, "enhance", new=AsyncMock()) as llm_mock,
            patch.object(video3d, "is_playwright_available", return_value=True),
            patch.object(video3d, "render_scene", side_effect=fake_render),
        ):
            res = asyncio.run(
                video3d.build_and_validate_scene(
                    project_id="wb1",
                    idea="Test whiteboard",
                    style="stickman_light",
                    scenes=[{"index": 1, "title": "Shot", "start": 0, "end": 4}],
                    aspect="9:16",
                    duration=4.0,
                    fps=24,
                    asset_paths=[],
                )
            )
        llm_mock.assert_not_awaited()
        self.assertEqual(calls, 1)
        self.assertTrue(res["validated"])
        self.assertIn("export function createScene", res["code"])

    def test_video3d_api_crud_and_scene_traversal_blocked(self) -> None:
        with TestClient(main.app, base_url="http://127.0.0.1:8989") as client:
            presets = client.get("/api/video3d/presets")
            self.assertEqual(presets.status_code, 200)
            preset_ids = [p["id"] for p in presets.json()["presets"]]
            self.assertEqual(preset_ids, ["editorial"])
            self.assertTrue(any(v["id"] == "en-US-AndrewMultilingualNeural" for v in presets.json()["voices"]))
            self.assertIn("ttsAvailable", presets.json())

            created = client.post("/api/video3d", json={"name": "Demo Editorial", "idea": "1% habit rule"})
            self.assertEqual(created.status_code, 201)
            pid = created.json()["id"]
            self.assertEqual(created.json()["style"], "editorial")

            # Legacy style id normalizes cleanly to editorial.
            legacy = client.patch(f"/api/video3d/{pid}", json={"style": "stickman_light"})
            self.assertEqual(legacy.status_code, 200)
            self.assertEqual(legacy.json()["style"], "editorial")

            mock_script = json.dumps(
                {
                    "scenes": [
                        {"title": "Hook", "start": 0, "end": 4, "caption": "×37"},
                        {"title": "Proof", "start": 4, "end": 8, "caption": "Done"},
                    ]
                }
            )
            with patch.object(video3d.provider_client, "enhance", new=AsyncMock(return_value=mock_script)):
                scripted = client.post(f"/api/video3d/{pid}/script")
            self.assertEqual(scripted.status_code, 200)
            self.assertEqual(len(scripted.json()["script"]), 2)

            with patch.object(video3d, "is_playwright_available", return_value=False):
                built = client.post(f"/api/video3d/{pid}/generate")
            self.assertEqual(built.status_code, 200)
            self.assertTrue(built.json()["sceneUrl"].endswith("/case/index.html"))

            vendor = client.get(f"/api/video3d/{pid}/scene/vendor/three.module.js")
            self.assertEqual(vendor.status_code, 200)
            self.assertIn("javascript", vendor.headers["content-type"])
            self.assertEqual(vendor.headers.get("x-frame-options"), "SAMEORIGIN")
            self.assertEqual(vendor.headers.get("content-security-policy"), "frame-ancestors 'self'")

            status_resp = client.get("/api/status")
            self.assertEqual(status_resp.status_code, 200)
            self.assertEqual(status_resp.headers.get("x-frame-options"), "DENY")
            self.assertEqual(status_resp.headers.get("content-security-policy"), "frame-ancestors 'none'")

            mp4 = config.DEFAULT_FOLDER / "preview.mp4"
            mp4.write_bytes(b"\x00\x00\x00\x18ftypmp42")
            txt = config.DEFAULT_FOLDER / "notes.txt"
            txt.write_text("nope", encoding="utf-8")
            with patch("app.files.safe_path", side_effect=lambda raw: Path(raw)):
                vid_resp = client.get("/api/file", params={"path": str(mp4)})
                self.assertEqual(vid_resp.status_code, 200)
                self.assertIn("video/mp4", vid_resp.headers["content-type"])
                bad_resp = client.get("/api/file", params={"path": str(txt)})
                self.assertEqual(bad_resp.status_code, 404)

            traversal = client.get(f"/api/video3d/{pid}/scene/../../app/studio.db")
            self.assertIn(traversal.status_code, (403, 404))

            # Hybrid AI visuals route was removed in favor of pure-code 3D Studio Motion.
            removed_visuals = client.post(f"/api/video3d/{pid}/visuals")
            self.assertIn(removed_visuals.status_code, (404, 405))

            ws_path = video3d.workspace_dir(pid)
            self.assertTrue(ws_path.is_dir())
            db.update_video3d(pid, video_path=str(mp4))
            with patch("app.files.safe_path", side_effect=lambda raw: Path(raw)):
                deleted = client.delete(f"/api/video3d/{pid}?delete_video=true")
            self.assertEqual(deleted.status_code, 204)
            self.assertFalse(ws_path.exists())
            self.assertFalse(mp4.exists())

    def test_recover_video3d_resets_only_inflight_projects(self) -> None:
        p_render = db.insert_video3d(name="Rendering", idea="a", aspect="9:16", duration=8.0, fps=24)
        p_script = db.insert_video3d(name="Scripting", idea="b", aspect="9:16", duration=8.0, fps=24)
        p_done = db.insert_video3d(name="Done", idea="c", aspect="9:16", duration=8.0, fps=24)
        p_draft = db.insert_video3d(name="Draft", idea="d", aspect="9:16", duration=8.0, fps=24)
        db.update_video3d(p_render["id"], status="rendering")
        db.update_video3d(p_script["id"], status="scripting")
        db.update_video3d(p_done["id"], status="done")

        recovered = db.recover_video3d()
        self.assertEqual(recovered, 2)
        self.assertEqual((db.get_video3d(p_render["id"]) or {})["status"], "failed")
        self.assertEqual((db.get_video3d(p_render["id"]) or {})["error"], "Interrupted by an app restart")
        self.assertEqual((db.get_video3d(p_script["id"]) or {})["status"], "failed")
        self.assertEqual((db.get_video3d(p_done["id"]) or {})["status"], "done")
        self.assertEqual((db.get_video3d(p_draft["id"]) or {})["status"], "draft")

    def test_video3d_workflow_starter_and_validation(self) -> None:
        _name, graph = starters.build("video_3d")
        self.assertTrue(any(n["type"] == "video3d" for n in graph["nodes"]))

        solo_graph = {
            "nodes": [
                {
                    "id": "v1",
                    "type": "video3d",
                    "position": {"x": 0, "y": 0},
                    "data": {"prompt": "Explain 1% habit rule", "style": "stickman_light", "aspect": "9:16", "duration": 8, "fps": 24},
                }
            ],
            "edges": [],
        }
        nodes, edges = executor.validate(solo_graph)
        self.assertEqual(len(nodes), 1)
        self.assertEqual(len(edges), 0)
        self.assertEqual(executor.node_units(nodes["v1"]), 1)

        empty_graph = {
            "nodes": [{"id": "v1", "type": "video3d", "position": {"x": 0, "y": 0}, "data": {"prompt": ""}}],
            "edges": [],
        }
        with self.assertRaises(executor.GraphError):
            executor.validate(empty_graph)

    def test_stickman_whiteboard_normalization_and_sfx(self) -> None:
        scenes = video3d.normalize_scenes(
            [
                {
                    "title": "CHỨNG MINH",
                    "layout": "chart",
                    "pose": "point",
                    "stat": "×37",
                    "caption": "Sức mạnh lãi kép",
                    "items": [{"label": "Ngày 1", "value": 10}, {"label": "Ngày 365", "value": 98, "good": True}],
                    "words": [
                        {"text": "Sức", "start": 0.0, "end": 0.3},
                        {"text": "mạnh", "start": 0.3, "end": 0.6},
                    ],
                }
            ],
            4.0,
        )
        self.assertEqual(scenes[0]["layout"], "chart")
        self.assertEqual(scenes[0]["pose"], "point")
        self.assertEqual(scenes[0]["stat"], "×37")
        self.assertEqual(scenes[0]["voiceover"], "Sức mạnh lãi kép")
        self.assertEqual(len(scenes[0]["items"]), 2)
        self.assertEqual(scenes[0]["words"], [{"text": "Sức", "start": 0.0, "end": 0.3}, {"text": "mạnh", "start": 0.3, "end": 0.6}])
        self.assertIn("en-US-AndrewMultilingualNeural", tts.VALID_VOICES)
        self.assertIn("vieneu:default", tts.VALID_VOICES)
        self.assertIn("upbeat", tts.VALID_BGM)

        self.assertIsNone(tts.generate_sfx_track([], 5.0, Path(self.tmp.name) / "empty.mp3"))
        if not video3d.is_ffmpeg_available():
            return
        sfx_out = Path(self.tmp.name) / "sfx.mp3"
        result = tts.generate_sfx_track(
            [
                {"index": 1, "start": 0.0, "end": 3.0, "layout": "hook"},
                {"index": 2, "start": 3.0, "end": 6.0, "layout": "architecture", "items": [{"label": "A"}, {"label": "B"}]},
                {"index": 3, "start": 6.0, "end": 9.0, "layout": "steps", "items": [{"label": "1"}, {"label": "2"}]},
                {"index": 4, "start": 9.0, "end": 12.0, "layout": "compare", "items": [{"label": "Old"}, {"label": "New"}]},
                {"index": 5, "start": 12.0, "end": 15.0, "layout": "chart", "items": [{"label": "X", "value": 80}]},
            ],
            15.0,
            sfx_out,
        )
        self.assertIsNotNone(result)
        self.assertTrue(sfx_out.is_file())
        self.assertGreater(sfx_out.stat().st_size, 1000)

    def test_trim_voice_silence_strips_dead_air(self) -> None:
        if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
            self.skipTest("ffmpeg/ffprobe not installed")
        clip = Path(self.tmp.name) / "padded.mp3"
        proc = subprocess.run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-y",
                "-f",
                "lavfi",
                "-t",
                "0.6",
                "-i",
                "anullsrc=r=44100:cl=mono",
                "-f",
                "lavfi",
                "-t",
                "0.6",
                "-i",
                "sine=frequency=440:sample_rate=44100",
                "-f",
                "lavfi",
                "-t",
                "0.6",
                "-i",
                "anullsrc=r=44100:cl=mono",
                "-filter_complex",
                "[0:a][1:a][2:a]concat=n=3:v=0:a=1[out]",
                "-map",
                "[out]",
                "-c:a",
                "libmp3lame",
                "-q:a",
                "3",
                str(clip),
            ],
            capture_output=True,
            text=True,
            check=False,
            timeout=30,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        orig_dur = tts.probe_audio_duration(clip)
        self.assertGreater(orig_dur, 1.6)
        trimmed_dur = tts.trim_voice_silence(clip)
        self.assertGreater(trimmed_dur, 0.3)
        self.assertLess(trimmed_dur, 1.3)

    def test_ckey_tts_config_models_and_api_routes(self) -> None:
        self.assertTrue(tts.is_valid_voice("ckey:Speakvela/ElevenLabs-TTS-5K-Character|alloy"))
        self.assertFalse(tts.is_valid_voice("ckey:missing-pipe"))
        self.assertEqual(tts._rate_to_speed("+12%"), 1.12)

        raw_key = "sk-test-secret-ckey-9876"
        saved = tts.save_ckey_tts_config(
            base_url="https://api.xah.io/v1",
            api_key=raw_key,
            model="Speakvela/ElevenLabs-TTS-5K-Character",
            voice="onyx",
            models=["Speakvela/ElevenLabs-TTS-5K-Character", "wowztools/ElevenLabs-TTS"],
        )
        self.assertTrue(saved["configured"])
        self.assertEqual(saved["apiKeyPreview"], "sk-•••9876")
        self.assertNotIn(raw_key, json.dumps(saved))

        opts = tts.list_voice_options()
        self.assertTrue(opts[0]["id"].startswith("ckey:Speakvela/ElevenLabs-TTS-5K-Character|onyx"))
        self.assertIn("TTS API ·", opts[0]["label"])

        mock_models = {
            "models": ["Speakvela/ElevenLabs-TTS-10K-Character", "wowztools/ElevenLabs-TTS"],
            "allModels": ["Speakvela/ElevenLabs-TTS-10K-Character", "wowztools/ElevenLabs-TTS", "gpt-4o-mini"],
            "total": 2,
            "config": tts.public_ckey_tts_config(),
        }
        with TestClient(main.app, base_url="http://127.0.0.1:8989") as client:
            cfg_resp = client.get("/api/video3d/tts-config")
            self.assertEqual(cfg_resp.status_code, 200)
            self.assertEqual(cfg_resp.json()["apiKeyPreview"], "sk-•••9876")
            self.assertNotIn(raw_key, cfg_resp.text)

            put_resp = client.put(
                "/api/video3d/tts-config",
                json={"model": "wowztools/ElevenLabs-TTS", "voice": "coral"},
            )
            self.assertEqual(put_resp.status_code, 200)
            self.assertEqual(put_resp.json()["config"]["voice"], "coral")
            self.assertTrue(put_resp.json()["config"]["configured"])

            with patch.object(tts, "list_ckey_tts_models", new=AsyncMock(return_value=mock_models)):
                models_resp = client.post("/api/video3d/tts-models", json={"baseUrl": "https://api.xah.io/v1"})
            self.assertEqual(models_resp.status_code, 200)
            self.assertEqual(models_resp.json()["total"], 2)

    def test_deep_dive_duration_and_github_url_regex(self) -> None:
        m = video3d._GITHUB_REPO_RE.search("Explain https://github.com/google-research/harness2 clearly")
        self.assertIsNotNone(m)
        if m is not None:
            self.assertEqual((m.group(1), m.group(2)), ("google-research", "harness2"))

        long_vo = "Đây là câu thuyết minh chi tiết để giải thích rõ ràng cơ chế hoạt động từng bước một cho người mới bắt đầu. " * 2
        self.assertGreater(len(long_vo), 200)
        scenes = video3d.normalize_scenes(
            [{"title": f"S{i}", "layout": "example", "voiceover": long_vo, "start": i * 8, "end": (i + 1) * 8} for i in range(7)],
            60.0,
        )
        self.assertEqual(len(scenes), 7)
        self.assertEqual(scenes[-1]["end"], 60.0)
        self.assertGreater(len(scenes[0]["voiceover"]), 200)


if __name__ == "__main__":
    unittest.main()
