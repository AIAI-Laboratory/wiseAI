import unittest

from app.generation_prompts import (
    BannerCopy,
    apply_generation_rules,
    detect_requested_aspect,
    extract_explicit_banner_copy,
)


class GenerationPromptRulesTests(unittest.TestCase):
    def test_product_reference_overrides_conflicting_product_text_but_keeps_concept(self) -> None:
        prompt = apply_generation_rules(
            "Use the uploaded bottle in a tennis-court concept",
            product_reference_count=1,
        )

        self.assertIn("authoritative source of truth for product identity, packaging and any worn garment", prompt)
        self.assertIn("ignore conflicting product names", prompt)
        self.assertIn("Keep the user's concept, style, camera, lighting and setting", prompt)
        self.assertIn("preserve its exact silhouette, cut, coverage", prompt)
        self.assertIn("ruffle layers, trim, bow/closure type", prompt)
        self.assertIn("count and placement of each detail", prompt)
        self.assertIn("Preserve text already printed on the packaging", prompt)

    def test_explicit_labeled_banner_copy_is_extracted_without_brackets(self) -> None:
        copy = extract_explicit_banner_copy(
            "Main Text: [SUNSCREEN DAY]" + chr(10) + "Supporting Text: [GO ULTRA-LIGHT. GO ESSENCE.]",
        )

        self.assertIsNotNone(copy)
        assert copy is not None
        self.assertEqual(copy.headline, "SUNSCREEN DAY")
        self.assertEqual(copy.supporting, "GO ULTRA-LIGHT. GO ESSENCE.")

    def test_banner_prompt_reserves_text_area_for_deterministic_overlay(self) -> None:
        prompt = apply_generation_rules(
            "Premium product hero banner",
            product_reference_count=1,
            banner_copy=BannerCopy(headline="SUNSCREEN DAY", supporting="GO ULTRA-LIGHT. GO ESSENCE."),
            is_banner=True,
        )

        self.assertIn("Generate a clean, text-free background only", prompt)
        self.assertIn("separate local typography pass", prompt)
        self.assertIn("validated headline and supporting line are composited after image generation", prompt)
        self.assertIn("Do not draw letters, words, pseudo-text", prompt)
        self.assertNotIn("SUNSCREEN DAY", prompt)
        self.assertNotIn("GO ULTRA-LIGHT", prompt)

    def test_aspect_inference_requires_one_unambiguous_supported_ratio(self) -> None:
        self.assertEqual(detect_requested_aspect("Vertical banner, 4:5"), "4:5")
        self.assertEqual(detect_requested_aspect("Vertical banner, 4 : 5"), "4:5")
        self.assertIsNone(detect_requested_aspect("Use 4:5 or 9:16"))
        self.assertIsNone(detect_requested_aspect("Use a vertical portrait composition"))

    def test_non_banner_shots_forbid_added_text_but_preserve_packaging(self) -> None:
        prompt = apply_generation_rules("Square product shot", product_reference_count=1)

        self.assertIn("Do not add any new typography", prompt)
        self.assertIn("Preserve text already printed on the packaging", prompt)
        self.assertNotIn("HEADLINE exactly", prompt)


if __name__ == "__main__":
    unittest.main()
