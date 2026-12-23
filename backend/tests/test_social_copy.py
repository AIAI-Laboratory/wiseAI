import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import AsyncMock, patch

from app import api


class SocialCopyTests(unittest.IsolatedAsyncioTestCase):
    def test_dated_run_folder_separates_each_run_under_its_day(self) -> None:
        timestamp = datetime(2025, 3, 8, 20, 5, 6, 7, tzinfo=timezone.utc)
        with tempfile.TemporaryDirectory() as tmp, patch.object(api.files, "safe_dest", side_effect=lambda raw: Path(raw)):
            first = api.dated_run_folder(tmp, timestamp=timestamp, run_id="run-a")
            second = api.dated_run_folder(tmp, timestamp=timestamp, run_id="run-b")

        self.assertEqual(first.parent.name, "2025-03-09")
        self.assertEqual(first.name, "run-03-05-06-000007-run-a")
        self.assertNotEqual(first, second)

    async def test_social_copy_uses_mocked_llm_and_saves_text_in_its_run_folder(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "2025-03-08" / "run-14-05-06-test"
            mocked_enhance = AsyncMock(return_value="Bài viết quảng cáo\n#sanpham")
            with patch.object(api, "run_folder", return_value=tmp), \
                 patch.object(api, "dated_run_folder", return_value=target), \
                 patch.object(api.ckey_client, "enhance", mocked_enhance), \
                 patch.object(api.db, "upsert_folder"):
                response = await api.social_copy(api.SocialCopyBody(productText="Thông tin sản phẩm thô"))

            self.assertEqual(response["text"], "Bài viết quảng cáo\n#sanpham")
            self.assertEqual(response["folder"], str(target))
            self.assertEqual(Path(response["file"]).read_text(encoding="utf-8"), "Bài viết quảng cáo\n#sanpham\n")
            self.assertIn("Thông tin sản phẩm thô", mocked_enhance.await_args.args[0])
            self.assertEqual(mocked_enhance.await_args.args[1], [])


if __name__ == "__main__":
    unittest.main()
