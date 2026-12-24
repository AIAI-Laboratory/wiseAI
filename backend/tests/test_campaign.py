import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

from fastapi import HTTPException

from app import api, executor
from app.executor import GraphError


SHOT_IDS = ["banner", "square_1", "square_2", "square_3", "square_4"]


def plan_json() -> str:
    return json.dumps({
        "concept": "Warm, consistent product campaign",
        "bannerCopy": {"headline": "SERUM HẰNG NGÀY", "supporting": "CHĂM SÓC DA NHẸ NHÀNG"},
        "shots": [
            {"id": shot_id, "label": f"Shot {index + 1}", "cameraAngle": f"Camera angle {index + 1}", "prompt": f"Different camera angle {index + 1}"}
            for index, shot_id in enumerate(SHOT_IDS)
        ],
        "seo": {
            "primaryKeyword": "serum dưỡng sáng",
            "secondaryKeywords": ["tinh chất dưỡng da"],
            "searchIntent": "Understand the product before buying",
            "title": "Serum dưỡng sáng: thông tin cần biết",
            "metaDescription": "Tìm hiểu thành phần serum dưỡng sáng và những điểm cần kiểm tra trước khi mua.",
            "slug": "serum-duong-sang-thong-tin-can-biet",
        },
        "article": "## Thành phần được công bố\n\nNội dung dễ hiểu.",
        "social": {
            "post": "NguyenWise giới thiệu mẫu mới. Link ở bình luận ghim. #NguyenWise #Peinn #Bikini #BikiniNu #DoBoiNu #ThoiTrangBien",
            "pinnedComment": "",
        },
        "reviewNotes": ["Verify the full ingredient list."],
    }, ensure_ascii=False)


class CampaignTests(unittest.IsolatedAsyncioTestCase):
    async def test_campaign_starts_five_fixed_parallel_images_and_content_in_one_folder(self) -> None:
        folder = Path("/safe/outputs/2025-03-08/run-campaign")
        body = api.CampaignBody(
            prompt="Product concept {{PRODUCT_NAME}}; original prompt requested 3:4 and 2 images",
            productText="Product facts from crawl",
            images=["asset-product", "asset-detail"],
            aspect="3:4",
            size="2k",
            count=2,
            folder="/safe/outputs",
        )
        captured = {}
        source_assets = [
            {"id": asset_id, "path": f"/safe/{asset_id}.png"}
            for asset_id in ("asset-product", "asset-detail")
        ]
        kol_asset = {"id": "kol-female", "path": "/safe/female-kol.png"}
        mocked_plan = AsyncMock(return_value=plan_json())
        resolve_kol = AsyncMock(return_value=([*source_assets, kol_asset], "Preserve the same KOL identity", 2, "female"))

        def start_run(graph, **kwargs):
            captured["graph"] = graph
            captured["kwargs"] = kwargs
            return {"runId": "run-campaign"}

        with (
            patch.object(api, "require_asset", side_effect=lambda asset_id: next(asset for asset in source_assets if asset["id"] == asset_id)),
            patch.object(api, "_resolve_kol_inputs", resolve_kol),
            patch.object(api.content_profiles, "load_profiles", return_value="Reviewed plain Vietnamese SEO profile"),
            patch.object(api.ckey_client, "enhance", mocked_plan),
            patch.object(api, "run_folder", return_value=str(folder.parent)),
            patch.object(api, "dated_run_folder", return_value=folder) as dated_folder,
            patch.object(api, "start_run", side_effect=start_run) as mocked_start,
        ):
            response = await api.campaign(body)

        self.assertEqual(response, {"runId": "run-campaign", "folder": str(folder)})
        self.assertEqual(dated_folder.call_count, 1)
        self.assertEqual(mocked_start.call_count, 1)
        self.assertEqual(mocked_plan.await_count, 1)
        self.assertEqual(mocked_plan.await_args.args[1], [Path(asset["path"]) for asset in source_assets])
        resolve_kol.assert_awaited_once_with(
            "Product concept {{PRODUCT_NAME}}; original prompt requested 3:4 and 2 images\nProduct facts from crawl",
            source_assets,
            gender_hint="female",
        )
        nodes = {node["id"]: node for node in captured["graph"]["nodes"]}
        self.assertEqual([nodes[shot]["data"]["targetSize"] for shot in SHOT_IDS], ["1920x1080", *(["1080x1080"] * 4)])
        self.assertEqual([nodes[shot]["data"]["count"] for shot in SHOT_IDS], [1] * 5)
        self.assertEqual([nodes[shot]["data"]["aspect"] for shot in SHOT_IDS], ["16:9", *(["1:1"] * 4)])
        self.assertTrue(all(nodes[shot]["data"]["inputs"] == ["in1", "in2", "in3"] for shot in SHOT_IDS))
        self.assertEqual(nodes["banner"]["data"]["bannerCopy"]["headline"], "SERUM HẰNG NGÀY")
        self.assertIn("composited after image generation", nodes["banner"]["data"]["prompt"])
        self.assertTrue(all("Do not add any new typography" in nodes[shot]["data"]["prompt"] for shot in SHOT_IDS[1:]))
        self.assertEqual(len({nodes[shot]["data"]["prompt"] for shot in SHOT_IDS}), 5)
        self.assertFalse(any(edge["source"] in SHOT_IDS and edge["target"] in SHOT_IDS for edge in captured["graph"]["edges"]))
        content = nodes["content"]["data"]["prewrittenContent"]
        self.assertTrue(content.startswith("---\ntitle: \"Serum dưỡng sáng: thông tin cần biết\""))
        self.assertIn('status: "draft"', content)
        self.assertIn("## Thành phần được công bố", content)
        self.assertNotIn("Thông tin cần xác minh", content)
        self.assertNotIn("Campaign concept:", content)
        self.assertIn("NguyenWise giới thiệu", nodes["content"]["data"]["prewrittenSocial"])
        self.assertNotIn("## Bình luận ghim", nodes["content"]["data"]["prewrittenSocial"])
        self.assertTrue(all(any(edge["source"] == shot and edge["target"] == "content" for edge in captured["graph"]["edges"]) for shot in SHOT_IDS))
        self.assertEqual(captured["kwargs"]["folder"], str(folder))

    async def test_invalid_planner_json_fails_before_creating_a_run(self) -> None:
        body = api.CampaignBody(prompt="A campaign", productText="Product facts")
        mocked_plan = AsyncMock(return_value="not a JSON plan")
        with patch.object(api.content_profiles, "load_profiles", return_value="Profile"), \
             patch.object(api.ckey_client, "enhance", mocked_plan), \
             patch.object(api, "start_run") as start_run, \
             patch.object(api, "dated_run_folder") as dated_folder:
            with self.assertRaises(HTTPException) as error:
                await api.campaign(body)

        self.assertEqual(error.exception.status_code, 502)
        start_run.assert_not_called()
        dated_folder.assert_not_called()

    def test_campaign_content_receives_every_generated_image(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            paths = [Path(tmp) / "banner.png", Path(tmp) / "square.png"]
            for path in paths:
                path.write_bytes(b"image")
            assets = {
                asset_id: {"id": asset_id, "path": str(path)}
                for asset_id, path in zip(("banner", "square"), paths)
            }
            graph = {
                "nodes": [
                    {"id": "gen", "type": "generate", "data": {}},
                    {"id": "content", "type": "caption", "data": {"campaignContent": True, "inputs": ["gen"]}},
                ],
                "edges": [{"source": "gen", "target": "content"}],
            }
            content_node = graph["nodes"][1]
            with patch.object(executor.db, "one", side_effect=[
                {"graph": json.dumps(graph)},
                {"outputs": json.dumps(["banner", "square"])},
            ]), patch.object(executor.db, "get_asset", side_effect=assets.get):
                inputs = executor.executor._input_assets("run-campaign", content_node, graph["edges"], all_outputs=True)

        self.assertEqual([Path(asset["path"]).name for asset in inputs], ["banner.png", "square.png"])

    def test_campaign_files_include_relative_image_references_and_shot_manifest(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "2025-03-08" / "run-campaign"
            images = [
                {"path": str(folder / "banner.png"), "width": 1920, "height": 1080,
                 "meta": {"campaignShotId": "banner", "campaignShotLabel": "Wide hero", "campaignCameraAngle": "low hero"}},
                {"path": str(folder / "square.png"), "width": 1080, "height": 1080,
                 "meta": {"campaignShotId": "square_1", "campaignShotLabel": "Front three-quarter", "campaignCameraAngle": "eye level"}},
            ]
            article = '---\ntitle: "SEO title"\nslug: "seo-title"\ndescription: "Useful product article description, concise and human readable."\ntype: "article"\nstatus: "draft"\n---\n\nUseful article body.'
            social = "# Social posts\n\n## Facebook\nCaption with CTA"
            content_file, manifest_file = executor.save_campaign_files(folder, article, images, "blog", social)
            content = content_file.read_text(encoding="utf-8")
            social_content = (folder / "social.md").read_text(encoding="utf-8")
            manifest = json.loads(manifest_file.read_text(encoding="utf-8"))

        banner_reference = "![Ảnh minh họa do AI tạo: Wide hero](./banner.png)"
        self.assertIn(banner_reference, content)
        self.assertLess(content.index(banner_reference), content.index("Useful article body."))
        self.assertIn("![Ảnh minh họa do AI tạo: Front three-quarter](./square.png)", content)
        self.assertIn("![Ảnh minh họa do AI tạo: Wide hero](./banner.png)", social_content)
        self.assertIn("## Facebook", social_content)
        self.assertIn("Caption with CTA", social_content)
        self.assertEqual([row["file"] for row in manifest["images"]], ["banner.png", "square.png"])
        self.assertEqual(manifest["images"][0]["shotId"], "banner")
        self.assertEqual(manifest["images"][0]["cameraAngle"], "low hero")
        self.assertEqual(manifest["format"], "blog")

    async def test_campaign_finalizer_saves_preplanned_article_without_an_extra_model_call(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "run-campaign"
            folder.mkdir()
            image_path = folder / "product.png"
            image_path.write_bytes(b"image")
            graph = {
                "nodes": [
                    {"id": "banner", "type": "generate", "data": {}},
                    {"id": "content", "type": "caption", "data": {
                        "prompt": "Save the prewritten content files.",
                        "product": "Product facts", "platform": "general", "contentFormat": "blog",
                        "campaignContent": True,
                        "prewrittenContent": '---\ntitle: "SEO title"\nslug: "seo-title"\ndescription: "Useful product article description, concise and human readable."\ntype: "article"\nstatus: "draft"\n---\n\n## Article\nUseful content.',
                        "prewrittenSocial": "# Social posts\n\n## Facebook\nCaption with CTA",
                    }},
                ],
                "edges": [{"source": "banner", "target": "content"}],
            }
            run = {"graph": json.dumps(graph), "folder": str(folder)}
            asset = {"path": str(image_path), "width": 1920, "height": 1080,
                     "meta": {"campaignShotId": "banner", "campaignShotLabel": "Wide hero", "campaignCameraAngle": "low hero"}}
            mocked_enhance = AsyncMock()

            with patch.object(executor.db, "one", return_value=run), \
                 patch.object(executor.executor, "_input_assets", return_value=[asset]), \
                 patch.object(executor, "save_folder", side_effect=Path), \
                 patch.object(executor.ckey_client, "enhance", mocked_enhance), \
                 patch.object(executor.db, "execute"), \
                 patch.object(executor.executor, "_set_node") as set_node, \
                 patch.object(executor.executor, "publish_run"):
                await executor.executor._execute("run-campaign", "content")

            self.assertIn('title: "SEO title"', (folder / "content.md").read_text(encoding="utf-8"))
            self.assertTrue((folder / "images.json").is_file())
            self.assertTrue((folder / "social.md").is_file())
            self.assertIn("![Ảnh minh họa do AI tạo: Wide hero](./product.png)", (folder / "content.md").read_text(encoding="utf-8"))
            mocked_enhance.assert_not_awaited()
            self.assertIn('title: "SEO title"', set_node.call_args.kwargs["result"])
            self.assertIn("## Article\nUseful content.", set_node.call_args.kwargs["result"])

    async def test_missing_preplanned_article_fails_without_calling_provider(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            graph = {"nodes": [{"id": "content", "type": "caption", "data": {
                "prompt": "Save article", "product": "facts", "platform": "general", "campaignContent": True,
            }}], "edges": []}
            with patch.object(executor.db, "one", return_value={"graph": json.dumps(graph), "folder": tmp}), \
                 patch.object(executor, "save_folder", side_effect=Path), \
                 patch.object(executor.ckey_client, "enhance", new_callable=AsyncMock) as enhance:
                with self.assertRaisesRegex(GraphError, "no website article"):
                    await executor.executor._execute("run-campaign", "content")
            enhance.assert_not_awaited()


if __name__ == "__main__":
    unittest.main()
