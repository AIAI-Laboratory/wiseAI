import json
import tempfile
import unittest
from pathlib import Path

from app import campaign, content_profiles


SHOT_IDS = ["banner", "square_1", "square_2", "square_3", "square_4"]


def valid_plan() -> dict:
    return {
        "concept": "Warm studio campaign with a consistent product identity",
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

    def test_parse_campaign_plan_requires_five_ordered_shots_and_seo_fields(self) -> None:
        plan = campaign.parse_plan(json.dumps(valid_plan(), ensure_ascii=False))

        self.assertEqual([shot.id for shot in plan.shots], SHOT_IDS)
        self.assertEqual(plan.seo.primary_keyword, "serum dưỡng sáng")
        self.assertIn("Verify the full ingredient list.", plan.review_notes)

        invalid = valid_plan()
        invalid["shots"] = invalid["shots"][:-1]
        with self.assertRaises(campaign.CampaignPlanError):
            campaign.parse_plan(json.dumps(invalid, ensure_ascii=False))

        repeated_angle = valid_plan()
        repeated_angle["shots"][4]["cameraAngle"] = repeated_angle["shots"][0]["cameraAngle"]
        with self.assertRaises(campaign.CampaignPlanError):
            campaign.parse_plan(json.dumps(repeated_angle, ensure_ascii=False))

    def test_graph_is_fixed_size_sequential_and_references_the_same_campaign(self) -> None:
        plan = campaign.parse_plan(json.dumps(valid_plan(), ensure_ascii=False))
        graph = campaign.build_campaign_graph(
            ["asset-product", "asset-kol"],
            plan,
            visual_prompt="Concept with {{PRODUCT_NAME}}",
            product_text="Product facts",
            quality="best",
            avoid="No clutter",
        )
        nodes = {node["id"]: node for node in graph["nodes"]}
        generated = [nodes[shot_id] for shot_id in SHOT_IDS]

        self.assertEqual([node["data"]["targetSize"] for node in generated], ["1920x1080", *(["1080x1080"] * 4)])
        self.assertEqual([node["data"]["aspect"] for node in generated], ["16:9", *(["1:1"] * 4)])
        self.assertEqual([node["data"]["count"] for node in generated], [1] * 5)
        self.assertEqual(generated[0]["data"]["inputs"], ["in1", "in2"])
        self.assertEqual(generated[0]["data"]["campaignCameraAngle"], "Camera angle 1")
        self.assertEqual(generated[2]["data"]["inputs"], ["in1", "in2", "banner", "square_1"])
        self.assertEqual(generated[4]["data"]["inputs"], ["in1", "in2", "banner", "square_3"])
        self.assertEqual(nodes["content"]["data"]["contentFormat"], "blog")
        self.assertTrue(nodes["content"]["data"]["prewrittenContent"].startswith("# "))
        self.assertTrue(any(edge["source"] == "square_3" and edge["target"] == "square_4" for edge in graph["edges"]))

    def test_rendered_content_has_seo_metadata_and_review_notes(self) -> None:
        plan = campaign.parse_plan(json.dumps(valid_plan(), ensure_ascii=False))
        content = campaign.render_content(plan)

        self.assertIn("serum dưỡng sáng", content)
        self.assertIn("Meta description", content)
        self.assertIn("Thông tin cần kiểm tra", content)
        self.assertIn("Verify the full ingredient list.", content)


if __name__ == "__main__":
    unittest.main()
