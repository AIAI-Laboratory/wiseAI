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
        "social": {
            "post": "NguyenWise giới thiệu mẫu mới. Link ở bình luận ghim. #NguyenWise #Peinn #Bikini #BikiniNu #DoBoiNu #ThoiTrangBien",
            "pinnedComment": "Xem sản phẩm: https://example.com/item",
        },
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
        self.assertIn("under 200 characters", instructions)
        self.assertIn("female by default", instructions)
        self.assertIn("Uploaded product images are authoritative", instructions)
        self.assertIn("bannerCopy", instructions)
        self.assertIn("text-free background", instructions)
        self.assertIn("composites validated bannerCopy after image generation", instructions)
        self.assertIn("do not ask the image model to draw it", instructions)
        self.assertIn("no added text", instructions)
        self.assertIn("exactly one polished Vietnamese social post", instructions)
        self.assertIn("Do not put any URL in the post body", instructions)
        self.assertIn("#NguyenWise", instructions)

    def test_parse_campaign_plan_requires_five_ordered_shots_and_seo_fields(self) -> None:
        plan = campaign.parse_plan(json.dumps(valid_plan(), ensure_ascii=False))

        self.assertEqual([shot.id for shot in plan.shots], SHOT_IDS)
        self.assertEqual(plan.seo.primary_keyword, "serum dưỡng sáng")
        self.assertIn("Verify the full ingredient list.", plan.review_notes)
        self.assertEqual(plan.kol_gender, "female")
        self.assertEqual(plan.banner_copy.headline, "SERUM MỖI NGÀY")
        self.assertEqual(plan.banner_copy.supporting, "DƯỠNG DA NHẸ NHÀNG")

        descriptive_angles = valid_plan()
        descriptive_angles["shots"][0]["cameraAngle"] = "Camera angle " + "with detailed product framing " * 4
        self.assertGreater(len(descriptive_angles["shots"][0]["cameraAngle"]), 100)
        campaign.parse_plan(json.dumps(descriptive_angles, ensure_ascii=False))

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

        short_title = valid_plan()
        short_title["seo"]["title"] = "Bikini"
        with self.assertRaises(campaign.CampaignPlanError) as short_title_error:
            campaign.parse_plan(json.dumps(short_title, ensure_ascii=False))
        self.assertIn("seo.title", str(short_title_error.exception))
        self.assertNotIn("Bikini", str(short_title_error.exception))

    def test_product_cta_urls_must_match_official_source_and_social_body_is_link_free(self) -> None:
        product_url = "https://shop.example/products/peinn-bikini-42"
        product_text = f"### 11. Nguồn tham chiếu chính thức\n* Trang sản phẩm: [Peinn]({product_url})"
        payload = valid_plan()
        payload["article"] += f"\n\n[Xem sản phẩm]({product_url})"
        payload["social"]["pinnedComment"] = f"Xem sản phẩm: {product_url}"

        plan = campaign.parse_plan(json.dumps(payload, ensure_ascii=False), product_text=product_text)
        self.assertIn(product_url, plan.article)
        self.assertIn(product_url, plan.social.pinned_comment)

        wrong_comment_url = valid_plan()
        wrong_comment_url["article"] += f"\n\n[Xem sản phẩm]({product_url})"
        wrong_comment_url["social"]["pinnedComment"] = "Xem sản phẩm: https://other.example/item"
        with self.assertRaises(campaign.CampaignPlanError):
            campaign.parse_plan(json.dumps(wrong_comment_url, ensure_ascii=False), product_text=product_text)

        wrong_article_url = valid_plan()
        wrong_article_url["article"] += "\n\n[Xem sản phẩm](https://other.example/item)"
        wrong_article_url["social"]["pinnedComment"] = f"Xem sản phẩm: {product_url}"
        with self.assertRaises(campaign.CampaignPlanError):
            campaign.parse_plan(json.dumps(wrong_article_url, ensure_ascii=False), product_text=product_text)

        missing_brand = valid_plan()
        missing_brand["social"]["post"] = "Mẫu mới. Link ở bình luận ghim. #Peinn #Bikini #BikiniNu #DoBoiNu #ThoiTrangBien #DiBien"
        with self.assertRaises(campaign.CampaignPlanError) as missing_brand_error:
            campaign.parse_plan(json.dumps(missing_brand, ensure_ascii=False))
        self.assertIn("social", str(missing_brand_error.exception))
        self.assertIn("#NguyenWise", str(missing_brand_error.exception))

        url_in_post = valid_plan()
        url_in_post["social"]["post"] += " https://other.example/item"
        with self.assertRaises(campaign.CampaignPlanError):
            campaign.parse_plan(json.dumps(url_in_post, ensure_ascii=False))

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
        self.assertEqual(generated[0]["data"]["bannerCopy"], plan.banner_copy.model_dump())
        self.assertIsNone(generated[1]["data"]["bannerCopy"])
        self.assertIn("composited after image generation", generated[0]["data"]["prompt"])
        self.assertNotIn("SERUM MỖI NGÀY", generated[0]["data"]["prompt"])
        self.assertTrue(all("Do not add any new typography" in node["data"]["prompt"] for node in generated[1:]))
        self.assertEqual(len({node["data"]["prompt"] for node in generated}), 5)
        self.assertFalse(any(edge["source"] in SHOT_IDS and edge["target"] in SHOT_IDS for edge in graph["edges"]))
        self.assertEqual(nodes["content"]["data"]["contentFormat"], "blog")
        self.assertTrue(nodes["content"]["data"]["prewrittenContent"].startswith("---\ntitle:"))
        self.assertIn("# Bài đăng dùng chung", nodes["content"]["data"]["prewrittenSocial"])
        self.assertIn("## Bình luận ghim", nodes["content"]["data"]["prewrittenSocial"])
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

    def test_rendered_website_and_social_content_keep_editorial_notes_private(self) -> None:
        plan = campaign.parse_plan(json.dumps(valid_plan(), ensure_ascii=False))
        content = campaign.render_content(plan)
        social = campaign.render_social_content(plan)

        self.assertIn('title: "Serum dưỡng sáng: thành phần và cách chọn"', content)
        self.assertIn('type: "article"', content)
        self.assertIn('status: "draft"', content)
        self.assertNotIn("Thông tin cần xác minh", content)
        self.assertNotIn("Verify the full ingredient list.", content)
        self.assertIn("# Bài đăng dùng chung", social)
        self.assertIn("#NguyenWise", social)
        self.assertIn("## Bình luận ghim", social)
        self.assertNotIn("https://example.com/item", social.split("## Bình luận ghim", 1)[0])


if __name__ == "__main__":
    unittest.main()
