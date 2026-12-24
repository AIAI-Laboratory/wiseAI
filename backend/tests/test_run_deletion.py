import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app import api


class RunDeletionTests(unittest.IsolatedAsyncioTestCase):
    async def test_deleting_run_trashes_generated_outputs_but_keeps_input_images(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "generated.png"
            output.write_bytes(b"image")
            run = {
                "id": "run-1",
                "status": "done",
                "folder": str(Path(tmp) / "run-test"),
                "graph": json.dumps({"nodes": [
                    {"id": "input", "type": "image"},
                    {"id": "gen", "type": "generate"},
                ]}),
            }
            with patch.object(api, "get_run", return_value=run), \
                 patch.object(api.db, "one", return_value={"outputs": json.dumps(["generated-id"])}), \
                 patch.object(api.db, "get_asset", return_value={"id": "generated-id", "path": str(output)}), \
                 patch.object(api.db, "execute") as execute, \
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
                 patch.object(api.files, "move_to_trash", side_effect=move_image_to_trash):
                result = await api.delete_run("run-3")

            self.assertEqual(result, {"trashIds": ["trash-id"], "deletedPaths": [str(output)]})
            self.assertFalse(run_folder.exists())
            self.assertFalse(date_folder.exists())

    async def test_soft_delete_keeps_run_folder_with_non_image_content(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            date_folder = Path(tmp) / "2026-12-23"
            run_folder = date_folder / "run-campaign"
            run_folder.mkdir(parents=True)
            output = run_folder / "generated.png"
            output.write_bytes(b"image")
            content = run_folder / "content.md"
            content.write_text("Campaign content", encoding="utf-8")
            run = {
                "id": "run-4",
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
                 patch.object(api.files, "move_to_trash", side_effect=move_image_to_trash):
                await api.delete_run("run-4")

            self.assertTrue(run_folder.exists())
            self.assertEqual(content.read_text(encoding="utf-8"), "Campaign content")

    async def test_permanent_delete_removes_run_folder_and_generated_outputs(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "run-test"
            folder.mkdir()
            output = folder / "generated.png"
            output.write_bytes(b"image")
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
                 patch.object(api.broker, "publish"):
                result = await api.delete_run("run-2", permanent=True)

            self.assertEqual(result, {"trashIds": [], "deletedPaths": [str(output)]})
            self.assertFalse(folder.exists())


if __name__ == "__main__":
    unittest.main()
