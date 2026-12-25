import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app import kol
from app.kol import classify_gender, load_reference


class KolSelectionTests(unittest.TestCase):
    def test_defaults_to_female_when_prompt_is_not_male_targeted(self) -> None:
        self.assertEqual(classify_gender("Create an ad for a skincare cream"), "female")
        self.assertEqual(classify_gender("Use a male model to advertise this skincare product"), "female")

    def test_selects_male_for_explicitly_male_oriented_products(self) -> None:
        self.assertEqual(classify_gender("Create a men's streetwear campaign"), "male")
        self.assertEqual(classify_gender("Quảng cáo giày nam, mẫu nam"), "male")
        self.assertEqual(classify_gender("Shoes designed for men"), "male")

    def test_does_not_mistake_female_for_male(self) -> None:
        self.assertEqual(classify_gender("Portrait of a female fashion model"), "female")

    def test_loads_matching_kol_image_and_reusable_identity_prompt(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            image = root / "female" / "female-kol-vn-fashion-001-master-reference.png"
            profile = root / "female" / "female-kol-vn-fashion-001-profile.md"
            image.parent.mkdir()
            image.write_bytes(b"test image")
            profile.write_text(
                "# Profile\n\n## 8. Reusable identity prompt\n\n> Keep the same fictional model.\n> Preserve her face.\n",
                encoding="utf-8",
            )

            reference = load_reference(root, "female")

            self.assertIsNotNone(reference)
            assert reference is not None
            self.assertEqual(reference.gender, "female")
            self.assertEqual(reference.image_path, image)
            self.assertEqual(reference.identity_prompt, "Keep the same fictional model. Preserve her face.")

    def test_kol_lock_preserves_face_and_body_but_allows_prompt_styling(self) -> None:
        prompt = kol.with_identity_prompt("User concept", "Profile describes long hair", 2)

        self.assertIn("Preserve the same adult person's face and body proportions", prompt)
        self.assertIn("Profile describes long hair", prompt)
        self.assertIn("face identity and facial clarity as the highest visual priority", prompt)
        self.assertIn("incidental clothes, accessories, swatches", prompt)
        self.assertIn("Hairstyle and makeup may change", prompt)
        self.assertIn("Follow the user's explicit brief for hairstyle, hair color, makeup", prompt)

    def test_missing_kol_reference_falls_back_to_text_only(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            self.assertIsNone(load_reference(Path(tmp), "female"))

    def test_profile_symlink_cannot_read_content_outside_kol_root(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "kol"
            outside = Path(tmp) / "secret.md"
            folder = root / "female"
            folder.mkdir(parents=True)
            image = folder / "female-kol-vn-fashion-001-master-reference.png"
            profile = folder / "female-kol-vn-fashion-001-profile.md"
            image.write_bytes(b"reference")
            outside.write_text("## Reusable identity prompt\\n> secret text", encoding="utf-8")
            profile.symlink_to(outside)

            reference = load_reference(root, "female")

        self.assertIsNotNone(reference)
        assert reference is not None
        self.assertNotIn("secret text", reference.identity_prompt)
        self.assertIn("identity anchor", reference.identity_prompt)

    def test_unknown_classifier_output_defaults_to_female(self) -> None:
        self.assertEqual(classify_gender("unsure"), "female")
        self.assertEqual(kol.parse_gender_response("unisex"), "female")
        self.assertEqual(kol.parse_gender_response("male"), "male")

    def test_kol_asset_registration_reuses_a_stable_database_id(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            image = root / "female" / "female-kol-vn-fashion-001-master-reference.png"
            profile = root / "female" / "female-kol-vn-fashion-001-profile.md"
            image.parent.mkdir()
            image.write_bytes(b"test image")
            profile.write_text("## Reusable identity prompt\n> Preserve the same model.", encoding="utf-8")
            reference = load_reference(root, "female")
            assert reference is not None
            with (
                patch.object(kol.db, "one", side_effect=[None, {"id": "stable-kol-id"}]),
                patch.object(kol.db, "insert_asset", return_value={"id": "stable-kol-id"}) as insert_asset,
                patch.object(kol.db, "get_asset", return_value={"id": "stable-kol-id"}),
                patch.object(kol.files, "open_image", return_value=(10, 10, False)),
            ):
                first = kol.register_asset(reference)
                second = kol.register_asset(reference)

        self.assertEqual(first["id"], "stable-kol-id")
        self.assertEqual(second["id"], "stable-kol-id")
        insert_asset.assert_called_once()


if __name__ == "__main__":
    unittest.main()
