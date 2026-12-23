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

        self.assertEqual(result, {"trashIds": ["trash-id"]})
        move.assert_called_once_with(output)
        execute.assert_any_call("DELETE FROM assets WHERE id = ?", ("generated-id",))
        self.assertEqual(publish.call_count, 1)


if __name__ == "__main__":
    unittest.main()
