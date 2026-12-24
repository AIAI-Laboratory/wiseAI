import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app import api


class RunDeletionTests(unittest.IsolatedAsyncioTestCase):
    async def test_deleting_run_trashes_generated_outputs_but_keeps_input_images(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            run_folder = Path(tmp) / "2026-12-23" / "run-test"
            run_folder.mkdir(parents=True)
            output = run_folder / "generated.png"
            output.write_bytes(b"image")
            run = {
                "id": "run-1",
                "status": "done",
                "folder": str(run_folder),
                "graph": json.dumps({"nodes": [
                    {"id": "input", "type": "image"},
                    {"id": "gen", "type": "generate"},
                ]}),
            }
            with patch.object(api, "get_run", return_value=run), \
                 patch.object(api.db, "one", return_value={"outputs": json.dumps(["generated-id"])}), \
                 patch.object(api.db, "get_asset", return_value={"id": "generated-id", "path": str(output)}), \
                 patch.object(api.db, "execute") as execute, \
                 patch.object(api.files, "safe_path", side_effect=lambda raw, must_exist=True: Path(raw)), \
                 patch.object(api.files, "move_to_trash", return_value="trash-id") as move, \
                 patch.object(api.broker, "publish") as publish:
                result = await api.delete_run("run-1")

        self.assertEqual(result, {"trashIds": ["trash-id"], "deletedPaths": [str(output)]})
        move.assert_called_once_with(output)
        execute.assert_any_call("DELETE FROM assets WHERE id = ?", ("generated-id",))
        self.assertEqual(publish.call_count, 1)

    async def test_soft_delete_prunes_empty_run_and_date_folders(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            date_folder = Path(tmp) / "2026-12-23"
            run_folder = date_folder / "run-test"
            run_folder.mkdir(parents=True)
            output = run_folder / "generated.png"
            output.write_bytes(b"image")
            run = {
                "id": "run-3",
                "status": "done",
                "folder": str(run_folder),
                "graph": json.dumps({"nodes": [{"id": "gen", "type": "generate"}]}),
            }

            def move_image_to_trash(path: Path) -> str:
                path.unlink()
                return "trash-id"

            with patch.object(api, "get_run", return_value=run), \
                 patch.object(api.db, "one", return_value={"outputs": json.dumps(["generated-id"])}), \
                 patch.object(api.db, "get_asset", return_value={"id": "generated-id", "path": str(output)}), \
                 patch.object(api.db, "execute"), \
                 patch.object(api.files, "safe_path", side_effect=lambda raw, must_exist=True: Path(raw)), \
                 patch.object(api.files, "move_to_trash", side_effect=move_image_to_trash):
                result = await api.delete_run("run-3")

            self.assertEqual(result, {"trashIds": ["trash-id"], "deletedPaths": [str(output)]})
            self.assertFalse(run_folder.exists())
            self.assertFalse(date_folder.exists())

    def test_undo_restores_trashed_symlink_without_touching_its_target(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "user-photo.png"
            target.write_bytes(b"user image")
            trash_folder = Path(tmp) / "trash"
            trash_folder.mkdir()
            trashed_link = trash_folder / "trash-id-generated.png"
            trashed_link.symlink_to(target)
            original_folder = Path(tmp) / "2026-12-23" / "run-owned"
            original_folder.mkdir(parents=True)
            row = {"trash_path": str(trashed_link), "original_path": str(original_folder / "generated.png")}

            with patch.object(api.files.db, "one", return_value=row), \
                 patch.object(api.files.db, "execute"), \
                 patch.object(api.files, "safe_path", side_effect=lambda raw, must_exist=True: Path(raw)):
                restored = api.files.restore_from_trash("trash-id")

            self.assertTrue(restored.is_symlink())
            self.assertEqual(restored.parent, original_folder)
            self.assertTrue(target.exists())
            self.assertFalse(trashed_link.exists())

    async def test_delete_refuses_generated_assets_outside_the_recorded_run_folder(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            run_folder = Path(tmp) / "2026-12-23" / "run-owned"
            run_folder.mkdir(parents=True)
            outside_output = Path(tmp) / "user-photo.png"
            outside_output.write_bytes(b"user image")
            run = {
                "id": "run-outside",
                "status": "done",
                "folder": str(run_folder),
                "graph": json.dumps({"nodes": [{"id": "gen", "type": "generate"}]}),
            }
            with patch.object(api, "get_run", return_value=run), \
                 patch.object(api.db, "one", return_value={"outputs": json.dumps(["generated-id"])}), \
                 patch.object(api.db, "get_asset", return_value={"id": "generated-id", "path": str(outside_output)}), \
                 patch.object(api.db, "execute") as execute, \
                 patch.object(api.files, "safe_path", side_effect=lambda raw, must_exist=True: Path(raw).resolve()), \
                 patch.object(api.files, "move_to_trash") as move:
                with self.assertRaisesRegex(api.HTTPException, "isn't inside its recorded run folder"):
                    await api.delete_run("run-outside")

            execute.assert_not_called()
            move.assert_not_called()
            self.assertTrue(outside_output.exists())

    async def test_library_trash_rejects_symlink_images_without_touching_target(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "user-photo.png"
            target.write_bytes(b"user image")
            link = Path(tmp) / "visible-photo.png"
            link.symlink_to(target)
            with patch.object(api.files, "safe_path", side_effect=lambda raw, must_exist=True: Path(raw).resolve()), \
                 patch.object(api.db, "one", return_value=None), \
                 patch.object(api.files, "move_to_trash", side_effect=lambda path: path.unlink()):
                with self.assertRaises(api.HTTPException):
                    await api.trash(api.PathBody(path=str(link)))
            self.assertTrue(target.exists())
            self.assertTrue(link.is_symlink())

    async def test_soft_delete_moves_symlink_output_without_touching_its_target(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            date_folder = Path(tmp) / "2026-12-23"
            run_folder = date_folder / "03-04-05-123456-campaign-title-id"
            run_folder.mkdir(parents=True)
            external_file = Path(tmp) / "user-photo.png"
            external_file.write_bytes(b"user image")
            output_link = run_folder / "generated.png"
            output_link.symlink_to(external_file)
            run = {
                "id": "run-link",
                "status": "done",
                "folder": str(run_folder),
                "graph": json.dumps({"nodes": [{"id": "gen", "type": "generate"}]}),
            }
            moved: list[Path] = []

            def move_to_trash(path: Path) -> str:
                moved.append(path)
                path.unlink()
                return "trash-link"

            with patch.object(api, "get_run", return_value=run), \
                 patch.object(api.db, "one", return_value={"outputs": json.dumps(["generated-id"])}), \
                 patch.object(api.db, "get_asset", return_value={"id": "generated-id", "path": str(output_link)}), \
                 patch.object(api.db, "execute"), \
                 patch.object(api.files, "safe_path", side_effect=lambda raw, must_exist=True: Path(raw).resolve()), \
                 patch.object(api.files, "move_to_trash", side_effect=move_to_trash):
                result = await api.delete_run("run-link")

            self.assertEqual(moved, [output_link])
            self.assertTrue(external_file.exists())
            self.assertFalse(output_link.exists())
            self.assertEqual(result["trashIds"], ["trash-link"])

    async def test_soft_delete_trashes_campaign_sidecars_and_prunes_title_named_run_folder(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            date_folder = Path(tmp) / "2026-12-23"
            run_folder = date_folder / "03-04-05-123456-campaign-title-id"
            run_folder.mkdir(parents=True)
            output = run_folder / "generated.png"
            output.write_bytes(b"image")
            sidecars = {
                name: run_folder / name
                for name in ("content.md", "social.md", "images.json")
            }
            for path in sidecars.values():
                path.write_text("generated campaign artifact", encoding="utf-8")
            run = {
                "id": "run-4",
                "status": "done",
                "folder": str(run_folder),
                "graph": json.dumps({"nodes": [{"id": "gen", "type": "generate"}]}),
            }
            moved: list[str] = []

            def move_to_trash(path: Path) -> str:
                moved.append(path.name)
                path.unlink()
                return f"trash-{path.name}"

            with patch.object(api, "get_run", return_value=run), \
                 patch.object(api.db, "one", return_value={"outputs": json.dumps(["generated-id"])}), \
                 patch.object(api.db, "get_asset", return_value={"id": "generated-id", "path": str(output)}), \
                 patch.object(api.db, "execute"), \
                 patch.object(api.files, "safe_path", side_effect=lambda raw, must_exist=True: Path(raw)), \
                 patch.object(api.files, "move_to_trash", side_effect=move_to_trash):
                result = await api.delete_run("run-4")

            self.assertEqual(set(moved), {"generated.png", *sidecars})
            self.assertEqual(set(result["trashIds"]), {f"trash-{name}" for name in moved})
            self.assertFalse(run_folder.exists())
            self.assertFalse(date_folder.exists())

    async def test_permanent_delete_removes_run_folder_and_generated_outputs(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            date_folder = Path(tmp) / "2026-12-23"
            folder = date_folder / "03-04-05-123456-campaign-title-id"
            folder.mkdir(parents=True)
            output = folder / "generated.png"
            output.write_bytes(b"image")
            for name in ("content.md", "social.md", "images.json"):
                (folder / name).write_text("generated campaign artifact", encoding="utf-8")
            run = {
                "id": "run-2",
                "status": "done",
                "folder": str(folder),
                "graph": json.dumps({"nodes": [
                    {"id": "input", "type": "image"},
                    {"id": "gen", "type": "generate"},
                ]}),
            }
            with patch.object(api, "get_run", return_value=run), \
                 patch.object(api.db, "one", return_value={"outputs": json.dumps(["generated-id"])}), \
                 patch.object(api.db, "get_asset", return_value={"id": "generated-id", "path": str(output)}), \
                 patch.object(api.db, "execute"), \
                 patch.object(api.files, "safe_path", side_effect=lambda raw, must_exist=True: Path(raw)), \
                 patch.object(api.broker, "publish"):
                result = await api.delete_run("run-2", permanent=True)

            self.assertEqual(result, {"trashIds": [], "deletedPaths": [str(output)]})
            self.assertFalse(folder.exists())


if __name__ == "__main__":
    unittest.main()
