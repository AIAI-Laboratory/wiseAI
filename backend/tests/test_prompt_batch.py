import json
import unittest

from app.generation_prompts import is_banner_brief
from app.prompt_batch import PromptBatchError, build_prompt_plan, parse_prompt_plan


class PromptBatchTests(unittest.TestCase):
    def test_plan_requires_distinct_nonempty_prompts(self) -> None:
        prompts = [f"Distinct product composition {index}" for index in range(1, 6)]
        parsed = parse_prompt_plan(json.dumps({
            "prompts": prompts,
            "kolGender": "male",
            "bannerCopy": {"headline": "PRODUCT HERO"},
        }), 5)
        self.assertEqual(parsed.prompts, prompts)
        self.assertEqual(parsed.kol_gender, "male")

        repeated = prompts.copy()
        repeated[-1] = repeated[0]
        with self.assertRaisesRegex(PromptBatchError, "distinct"):
            parse_prompt_plan(json.dumps({"prompts": repeated}), 5)

    def test_plan_rejects_wrong_count_or_invalid_json(self) -> None:
        with self.assertRaisesRegex(PromptBatchError, "exactly 2"):
            parse_prompt_plan('{"prompts":["one"]}', 2)
        with self.assertRaises(PromptBatchError):
            parse_prompt_plan("not JSON", 2)

    def test_five_prompt_instruction_assigns_banner_and_square_roles(self) -> None:
        request, instructions = build_prompt_plan("Preserve this cream bottle", 5, "auto")
        self.assertIn("Preserve this cream bottle", request)
        self.assertIn("wide banner/hero", instructions)
        self.assertIn("four distinct square compositions", instructions)
        self.assertIn("close-up facial detail", instructions)
        self.assertIn("Only substitute a product-detail view when the user explicitly requests it", instructions)
        self.assertIn("do not preserve conflicting aspect-ratio", instructions)
        self.assertIn("use male only when the product is clearly designed or marketed for men", instructions)
        self.assertIn("uploaded product image(s) are authoritative", instructions)
        self.assertIn("face/identity the primary visual priority", instructions)
        self.assertIn("include them only when the brief explicitly requests", instructions)
        self.assertIn("Do not infer a detail board", instructions)
        self.assertIn("bannerCopy", instructions)
        self.assertIn("text-free background", instructions)
        self.assertIn("composites bannerCopy after image generation", instructions)
        self.assertIn("no added text", instructions)

    def test_banner_copy_preserves_explicit_text_without_square_brackets(self) -> None:
        prompts = [f"Shot {index}" for index in range(5)]
        plan = parse_prompt_plan(json.dumps({
            "prompts": prompts,
            "bannerCopy": {"headline": "[SUNSCREEN DAY]", "supporting": "[GO ULTRA-LIGHT. GO ESSENCE.]"},
        }), 5, banner_required=True)

        self.assertEqual(plan.banner_copy.headline, "SUNSCREEN DAY")
        self.assertEqual(plan.banner_copy.supporting, "GO ULTRA-LIGHT. GO ESSENCE.")

    def test_five_image_plan_requires_banner_copy(self) -> None:
        prompts = [f"Shot {index}" for index in range(5)]
        with self.assertRaisesRegex(PromptBatchError, "banner copy"):
            parse_prompt_plan(json.dumps({"prompts": prompts}), 5, banner_required=True)

    def test_banner_detection_for_single_poster_requests(self) -> None:
        self.assertTrue(is_banner_brief("Create one premium advertising poster"))
        self.assertTrue(is_banner_brief("Create a product banner"))
        self.assertTrue(is_banner_brief("Main Text: [SUNSCREEN DAY]"))
        self.assertFalse(is_banner_brief("Create a photorealistic product portrait"))

    def test_missing_or_invalid_kol_selection_defaults_to_female(self) -> None:
        prompts = ["one", "two"]
        self.assertEqual(parse_prompt_plan(json.dumps({"prompts": prompts}), 2).kol_gender, "female")
        self.assertEqual(parse_prompt_plan(json.dumps({"prompts": prompts, "kolGender": "unknown"}), 2).kol_gender, "female")


if __name__ == "__main__":
    unittest.main()
