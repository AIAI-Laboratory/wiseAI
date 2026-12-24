import json
import tempfile
import unittest
from pathlib import Path

from app import campaign, content_profiles
from app.generation_prompts import BannerCopy


SHOT_IDS = ["banner", "square_1", "square_2", "square_3", "square_4"]


def valid_plan() -> dict:
    return {
        "concept": "Warm studio campaign with a consistent product identity",
        "bannerCopy": {"headline": "[SERUM MỖI NGÀY]", "supporting": "[DƯỠNG DA NHẸ NHÀNG]"},
        "shots": [
            {"id": shot_id, "label": f"Shot {index + 1}", "cameraAngle": f"Camera angle {index + 1}", "prompt": f"Distinct prompt for shot {index + 1}"}
            for index, shot_id in enumerate(SHOT_IDS)
        ],
        "seo": {
            "primaryKeyword": "serum dưỡng sáng",
            "secondaryKeywords": ["tinh chất dưỡng da", "serum vitamin"],
            "searchIntent": "Compare product details before buying",
            "title": "Serum dưỡng sáng: thành phần và cách chọn",
            "metaDescription": "Tìm hiểu thông tin serum dưỡng sáng, thành phần được công bố và những điểm cần kiểm tra trước khi mua.",
            "slug": "serum-duong-sang-thanh-phan-cach-chon",
        },
        "article": "## Thành phần được công bố\n\nBài viết rõ ràng, dễ đọc.",
        "reviewNotes": ["Verify the full ingredient list."],
    }


class CampaignPlanTests(unittest.TestCase):
    def test_loads_all_reviewed_profiles_in_stable_order(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            profiles = Path(tmp)
            (profiles / "zeta.profile.md").write_text("Z profile", encoding="utf-8")
            (profiles / "alpha.profile.md").write_text("Alpha profile", encoding="utf-8")
            (profiles / "README.md").write_text("Do not load this file", encoding="utf-8")

            loaded = content_profiles.load_profiles(profiles)

        self.assertLess(loaded.index("Alpha profile"), loaded.index("Z profile"))
        self.assertNotIn("Do not load this file", loaded)

    def test_profile_loader_rejects_symlinks_before_sending_file_content(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "profiles"
            root.mkdir()
            secret = Path(tmp) / "private-notes.md"
            secret.write_text("private content", encoding="utf-8")
            (root / "external.profile.md").symlink_to(secret)

            with self.assertRaisesRegex(content_profiles.ContentProfileError, "symbolic link"):
                content_profiles.load_profiles(root)

    def test_planning_request_preserves_template_and_enforces_server_frames(self) -> None:
        prompt, instructions = campaign.build_planning_request(
            "Studio concept for {{PRODUCT_NAME}} and {{KEY_FEATURES}}, use a red background",
            "Product name: Sample serum; key feature: contains niacinamide",
            "Avoid crowded props",
            "Use short, plain-language Vietnamese.",
        )

        self.assertIn("{{PRODUCT_NAME}}", prompt)
        self.assertIn("contains niacinamide", prompt)
        self.assertIn("1920x1080", instructions)
        self.assertIn("1080x1080", instructions)
        self.assertIn("ignore", instructions.lower())
        self.assertIn("plain-language Vietnamese", instructions)
        self.assertIn("cameraAngle", instructions)
        self.assertIn("female by default", instructions)
        self.assertIn("Uploaded product images are authoritative", instructions)
        self.assertIn("bannerCopy", instructions)
        self.assertIn("no added text", instructions)

    def test_parse_campaign_plan_requires_five_ordered_shots_and_seo_fields(self) -> None:
        plan = campaign.parse_plan(json.dumps(valid_plan(), ensure_ascii=False))

        self.assertEqual([shot.id for shot in plan.shots], SHOT_IDS)
        self.assertEqual(plan.seo.primary_keyword, "serum dưỡng sáng")
        self.assertIn("Verify the full ingredient list.", plan.review_notes)
        self.assertEqual(plan.kol_gender, "female")
        self.assertEqual(plan.banner_copy.headline, "SERUM MỖI NGÀY")
        self.assertEqual(plan.banner_copy.supporting, "DƯỠNG DA NHẸ NHÀNG")

        male_plan = valid_plan()
        male_plan["kolGender"] = "male"
        self.assertEqual(campaign.parse_plan(json.dumps(male_plan, ensure_ascii=False)).kol_gender, "male")
        male_plan["kolGender"] = "unisex"
        self.assertEqual(campaign.parse_plan(json.dumps(male_plan, ensure_ascii=False)).kol_gender, "female")

        invalid = valid_plan()
        invalid["shots"] = invalid["shots"][:-1]
        with self.assertRaises(campaign.CampaignPlanError):
            campaign.parse_plan(json.dumps(invalid, ensure_ascii=False))

        repeated_angle = valid_plan()
        repeated_angle["shots"][4]["cameraAngle"] = repeated_angle["shots"][0]["cameraAngle"]
        with self.assertRaises(campaign.CampaignPlanError):
            campaign.parse_plan(json.dumps(repeated_angle, ensure_ascii=False))

        repeated_prompt = valid_plan()
        repeated_prompt["shots"][4]["prompt"] = repeated_prompt["shots"][0]["prompt"]
        with self.assertRaises(campaign.CampaignPlanError):
            campaign.parse_plan(json.dumps(repeated_prompt, ensure_ascii=False))

    def test_explicit_user_banner_copy_overrides_planner_rewording(self) -> None:
        payload = valid_plan()
        payload["bannerCopy"] = {"headline": "Planner paraphrase", "supporting": "Different support"}
        explicit = BannerCopy(headline="[USER HEADLINE]", supporting="[USER SUPPORT]")

        plan = campaign.parse_plan(
            json.dumps(payload, ensure_ascii=False),
            explicit_banner_copy=explicit,
        )

        self.assertEqual(plan.banner_copy, explicit)

    def test_graph_has_five_distinct_independent_shots_and_a_joining_finalizer(self) -> None:
        plan = campaign.parse_plan(json.dumps(valid_plan(), ensure_ascii=False))
        graph = campaign.build_campaign_graph(
            ["asset-product", "asset-detail"],
            plan,
            visual_prompt="Concept with {{PRODUCT_NAME}}",
            quality="best",
            avoid="No clutter",
        )
        nodes = {node["id"]: node for node in graph["nodes"]}
        generated = [nodes[shot_id] for shot_id in SHOT_IDS]

        self.assertEqual([node["data"]["targetSize"] for node in generated], ["1920x1080", *(["1080x1080"] * 4)])
        self.assertEqual([node["data"]["aspect"] for node in generated], ["16:9", *(["1:1"] * 4)])
        self.assertEqual([node["data"]["count"] for node in generated], [1] * 5)
        self.assertTrue(all(node["data"]["inputs"] == ["in1", "in2"] for node in generated))
        self.assertEqual(generated[0]["data"]["campaignCameraAngle"], "Camera angle 1")
        self.assertIn('HEADLINE exactly: "SERUM MỖI NGÀY"', generated[0]["data"]["prompt"])
        self.assertTrue(all("Do not add any new typography" in node["data"]["prompt"] for node in generated[1:]))
        self.assertEqual(len({node["data"]["prompt"] for node in generated}), 5)
        self.assertFalse(any(edge["source"] in SHOT_IDS and edge["target"] in SHOT_IDS for edge in graph["edges"]))
        self.assertEqual(nodes["content"]["data"]["contentFormat"], "blog")
        self.assertTrue(nodes["content"]["data"]["prewrittenContent"].startswith("# "))
        self.assertTrue(all(any(edge["source"] == shot and edge["target"] == "content" for edge in graph["edges"]) for shot in SHOT_IDS))

    def test_graph_appends_kol_identity_lock_after_product_references(self) -> None:
        plan = campaign.parse_plan(json.dumps(valid_plan(), ensure_ascii=False))
        graph = campaign.build_campaign_graph(
            ["asset-product", "asset-detail", "asset-kol"],
            plan,
            visual_prompt="Concept",
            quality="standard",
            avoid="",
            identity_prompt="Preserve the same fictional adult model.",
            product_reference_count=2,
        )
        generated = [node for node in graph["nodes"] if node["type"] == "generate"]
        self.assertTrue(all(node["data"]["inputs"] == ["in1", "in2", "in3"] for node in generated))
        self.assertTrue(all("image 3 is the KOL identity sheet" in node["data"]["prompt"] for node in generated))
        self.assertTrue(all("KOL IDENTITY LOCK" in node["data"]["prompt"] for node in generated))
        self.assertTrue(all("Preserve the same adult person's face and body proportions" in node["data"]["prompt"] for node in generated))
        self.assertTrue(all("hairstyle and makeup may change" in node["data"]["prompt"].lower() for node in generated))

    def test_rendered_content_has_seo_metadata_and_review_notes(self) -> None:
        plan = campaign.parse_plan(json.dumps(valid_plan(), ensure_ascii=False))
        content = campaign.render_content(plan)

        self.assertIn("serum dưỡng sáng", content)
        self.assertIn("Meta description", content)
        self.assertIn("Thông tin cần kiểm tra", content)
        self.assertIn("Verify the full ingredient list.", content)


if __name__ == "__main__":
    unittest.main()
