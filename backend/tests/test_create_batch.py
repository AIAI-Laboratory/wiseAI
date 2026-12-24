import json
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import AsyncMock, patch

from app import api


class CreateBatchTests(unittest.IsolatedAsyncioTestCase):
    def test_run_folder_name_contains_local_date_time_and_compact_title(self) -> None:
        timestamp = datetime(2025, 1, 2, 3, 4, 5, 123456)
        with patch.object(api.files, "safe_dest", side_effect=Path):
            folder = api.dated_run_folder("/safe/outputs", timestamp=timestamp, run_id="fixed-id", label="Bikini 2 mảnh Peinn phối khoen")

        self.assertEqual(folder.parent.name, "2025-01-02")
        self.assertEqual(folder.name, "03-04-05-123456-bikini-2-manh-peinn-phoi-khoen-fixed-id")

    async def test_five_images_create_distinct_independent_banner_and_square_nodes(self) -> None:
        folder = Path("/safe/outputs/2025-01-01/run-test")
        prompts = [f"Distinct composition {index}" for index in range(1, 6)]
        plan = AsyncMock(return_value=json.dumps({
            "prompts": prompts,
            "kolGender": "female",
            "bannerCopy": {"headline": "SERUM MỖI NGÀY", "supporting": "DƯỠNG DA NHẸ NHÀNG"},
        }))
        input_asset = {"id": "source", "path": "/safe/source.png"}
        resolve_kol = AsyncMock(return_value=([input_asset], "", 1, "female"))
        captured = {}

        def start_run(graph, **kwargs):
            captured["graph"] = graph
            captured["kwargs"] = kwargs
            return {"runId": "run-test"}

        body = api.CreateBody(prompt="A skincare bottle on a clean background", images=["source"], folder="/safe/outputs")
        with patch.object(api, "require_asset", return_value=input_asset), \
             patch.object(api, "_resolve_kol_inputs", resolve_kol), \
             patch.object(api.ckey_client, "enhance", plan), \
             patch.object(api, "run_folder", return_value=str(folder.parent)), \
             patch.object(api, "dated_run_folder", return_value=folder), \
             patch.object(api, "start_run", side_effect=start_run):
            result = await api.create(body)

        self.assertEqual(result["runId"], "run-test")
        self.assertEqual(plan.await_count, 1)
        self.assertEqual(plan.await_args.args[1], [Path("/safe/source.png")])
        self.assertEqual(resolve_kol.await_args.kwargs["gender_hint"], "female")
        generated = [node for node in captured["graph"]["nodes"] if node["type"] == "generate"]
        self.assertEqual(len(generated), 5)
        self.assertEqual([node["data"]["batchShotId"] for node in generated], ["banner", "square_1", "square_2", "square_3", "square_4"])
        self.assertEqual([node["data"]["aspect"] for node in generated], ["16:9", "1:1", "1:1", "1:1", "1:1"])
        self.assertTrue(all(prompt in node["data"]["prompt"] for prompt, node in zip(prompts, generated)))
        self.assertEqual(generated[0]["data"]["bannerCopy"]["headline"], "SERUM MỖI NGÀY")
        self.assertIn("composited after image generation", generated[0]["data"]["prompt"])
        self.assertTrue(all("Do not add any new typography" in node["data"]["prompt"] for node in generated[1:]))
        self.assertTrue(all(node["data"]["count"] == 1 for node in generated))
        self.assertTrue(all(node["data"]["inputs"] == ["in1"] for node in generated))
        self.assertFalse(any(edge["source"].startswith("gen-") for edge in captured["graph"]["edges"]))

    async def test_single_image_uses_original_prompt_without_planner(self) -> None:
        body = api.CreateBody(prompt="One image", count=1)
        captured = {}

        def start_run(graph, **kwargs):
            captured["graph"] = graph
            return {"runId": "run-single"}

        with patch.object(api.ckey_client, "enhance", new_callable=AsyncMock) as enhance, \
             patch.object(api, "_resolve_kol_inputs", new_callable=AsyncMock, return_value=([], "", 0, "female")) as resolve_kol, \
             patch.object(api, "run_folder", return_value="/safe/outputs"), \
             patch.object(api, "dated_run_folder", return_value=Path("/safe/outputs/run-single")), \
             patch.object(api, "start_run", side_effect=start_run):
            await api.create(body)

        enhance.assert_not_awaited()
        resolve_kol.assert_awaited_once_with("One image", [], gender_hint=None)
        generated = [node for node in captured["graph"]["nodes"] if node["type"] == "generate"]
        self.assertEqual(len(generated), 1)
        self.assertTrue(generated[0]["data"]["prompt"].startswith("One image"))
        self.assertIn("Do not add any new typography", generated[0]["data"]["prompt"])
        self.assertEqual(generated[0]["data"]["count"], 1)

    async def test_single_banner_plans_copy_and_uses_requested_aspect(self) -> None:
        product = {"id": "product", "path": "/safe/product.png"}
        kol_asset = {"id": "kol-female", "path": "/safe/female-kol.png"}
        planner = AsyncMock(return_value=json.dumps({
            "prompts": ["A tennis-court sunscreen poster"],
            "kolGender": "female",
            "bannerCopy": {"headline": "Planner changed this", "supporting": "Different line"},
        }))
        captured = {}

        def start_run(graph, **kwargs):
            captured["graph"] = graph
            return {"runId": "run-poster"}

        with (
            patch.object(api, "require_asset", return_value=product),
            patch.object(api.ckey_client, "enhance", planner),
            patch.object(api, "_resolve_kol_inputs", new_callable=AsyncMock, return_value=([product, kol_asset], "same KOL", 1, "female")),
            patch.object(api, "run_folder", return_value="/safe/outputs"),
            patch.object(api, "dated_run_folder", return_value=Path("/safe/outputs/run-poster")),
            patch.object(api, "start_run", side_effect=start_run),
        ):
            await api.create(api.CreateBody(
                prompt="Create a premium 4:5 advertising poster" + chr(10) + "Main Text: [SUNSCREEN DAY]" + chr(10) + "Supporting Text: [GO ULTRA-LIGHT. GO ESSENCE.]",
                images=["product"], count=1, aspect="auto",
            ))

        planner.assert_awaited_once()
        generated = next(node for node in captured["graph"]["nodes"] if node["type"] == "generate")
        self.assertEqual(generated["data"]["batchShotId"], "banner")
        self.assertEqual(generated["data"]["aspect"], "4:5")
        self.assertEqual(generated["data"]["bannerCopy"], {
            "headline": "SUNSCREEN DAY", "supporting": "GO ULTRA-LIGHT. GO ESSENCE.",
        })
        self.assertIn("composited after image generation", generated["data"]["prompt"])
        self.assertNotIn("SUNSCREEN DAY", generated["data"]["prompt"])
        self.assertIn("authoritative source of truth for product identity, packaging and any worn garment", generated["data"]["prompt"])

    async def test_single_create_uses_auto_kol_reference_and_identity_prompt(self) -> None:
        kol_asset = {"id": "kol-female", "path": "/safe/female-kol.png"}
        captured = {}

        def start_run(graph, **kwargs):
            captured["graph"] = graph
            return {"runId": "run-kol"}

        with patch.object(api, "_resolve_kol_inputs", new_callable=AsyncMock, return_value=([kol_asset], "KOL IDENTITY LOCK: same face", 0, "female")), \
             patch.object(api, "run_folder", return_value="/safe/outputs"), \
             patch.object(api, "dated_run_folder", return_value=Path("/safe/outputs/run-kol")), \
             patch.object(api, "start_run", side_effect=start_run):
            await api.create(api.CreateBody(prompt="A skincare campaign", count=1))

        generated = next(node for node in captured["graph"]["nodes"] if node["type"] == "generate")
        self.assertEqual(generated["data"]["inputs"], ["in1"])
        self.assertIn("KOL IDENTITY LOCK", generated["data"]["prompt"])
        self.assertEqual(captured["graph"]["nodes"][0]["data"]["asset"], "kol-female")

    async def test_ambiguous_product_image_uses_vision_selection_and_appends_male_kol(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            male_folder = root / "male"
            female_folder = root / "female"
            male_folder.mkdir()
            female_folder.mkdir()
            male_image = male_folder / "male-kol-vn-male-001-master-reference.png"
            female_image = female_folder / "female-kol-vn-fashion-001-master-reference.png"
            male_image.write_bytes(b"reference")
            female_image.write_bytes(b"reference")
            (male_folder / "male-kol-vn-male-001-profile.md").write_text(
                "## Reusable identity prompt\n> Preserve this male KOL.", encoding="utf-8",
            )
            (female_folder / "female-kol-vn-fashion-001-profile.md").write_text(
                "## Reusable identity prompt\n> Preserve this female KOL.", encoding="utf-8",
            )
            product = {"id": "product", "path": str(root / "product.png")}
            male_kol = {"id": "kol-male", "path": str(male_image)}
            with (
                patch.object(api.config, "DEFAULT_KOL_DIR", root),
                patch.object(api.ckey_client, "enhance", new_callable=AsyncMock, return_value="male") as classify,
                patch.object(api.kol, "register_asset", return_value=male_kol),
            ):
                inputs, identity, product_count, gender = await api._resolve_kol_inputs("Create an ad", [product])

        self.assertEqual(gender, "male")
        self.assertEqual(product_count, 1)
        self.assertEqual([asset["id"] for asset in inputs], ["product", "kol-male"])
        self.assertIn("Preserve this male KOL", identity)
        self.assertEqual(classify.await_args.args[1], [Path(product["path"])])

    async def test_explicit_bundled_kol_reference_overrides_auto_selection(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            female_folder = root / "female"
            female_folder.mkdir()
            image = female_folder / "female-kol-vn-fashion-001-master-reference.png"
            image.write_bytes(b"reference")
            (female_folder / "female-kol-vn-fashion-001-profile.md").write_text(
                "## Reusable identity prompt\n> Preserve this explicit female KOL.", encoding="utf-8",
            )
            product = {"id": "product", "path": str(root / "product.png")}
            explicit_kol = {"id": "user-kol", "path": str(image)}
            with (
                patch.object(api.config, "DEFAULT_KOL_DIR", root),
                patch.object(api.ckey_client, "enhance", new_callable=AsyncMock) as classify,
            ):
                inputs, identity, product_count, gender = await api._resolve_kol_inputs(
                    "Men's product", [product, explicit_kol],
                )

        self.assertEqual([asset["id"] for asset in inputs], ["product", "user-kol"])
        self.assertEqual((product_count, gender), (1, "female"))
        self.assertIn("explicit female KOL", identity)
        classify.assert_not_awaited()

    async def test_auto_kol_is_skipped_when_ten_product_references_fill_input_limit(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            assets = [{"id": f"product-{index}", "path": str(root / f"product-{index}.png")} for index in range(10)]
            with (
                patch.object(api.config, "DEFAULT_KOL_DIR", root),
                patch.object(api.kol, "register_asset") as register_asset,
                patch.object(api.ckey_client, "enhance", new_callable=AsyncMock) as classify,
            ):
                inputs, identity, product_count, gender = await api._resolve_kol_inputs(
                    "A product ad", assets, gender_hint="female",
                )

        self.assertEqual(inputs, assets)
        self.assertEqual((identity, product_count, gender), ("", 10, "female"))
        register_asset.assert_not_called()
        classify.assert_not_awaited()

    async def test_empty_kol_folder_falls_back_without_reference_or_classifier_call(self) -> None:
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.object(api.config, "DEFAULT_KOL_DIR", Path(tmp)),
            patch.object(api.ckey_client, "enhance", new_callable=AsyncMock) as classify,
        ):
            inputs, identity, product_count, gender = await api._resolve_kol_inputs("A portrait", [])

        self.assertEqual((inputs, identity, product_count, gender), ([], "", 0, "female"))
        classify.assert_not_awaited()


if __name__ == "__main__":
    unittest.main()
