import asyncio
import io
import json
import unittest
from datetime import datetime
from unittest.mock import AsyncMock, patch

from PIL import Image

from app import executor as executor_module
from app.executor import node_units, result_filename


class NodeUnitsTests(unittest.IsolatedAsyncioTestCase):
    def test_generate_default_is_five_variations(self) -> None:
        self.assertEqual(node_units({"type": "generate", "data": {"count": 5}}), 5)

    def test_generate_count_is_capped_at_five(self) -> None:
        self.assertEqual(node_units({"type": "generate", "data": {"count": 99}}), 5)

    def test_missing_legacy_count_stays_one(self) -> None:
        self.assertEqual(node_units({"type": "generate", "data": {}}), 1)

    def test_parallel_nodes_get_distinct_output_filenames(self) -> None:
        timestamp = datetime(2025, 1, 1, 12, 0, 0)
        banner = result_filename("Same prompt", "gen-1", 1, timestamp)
        square = result_filename("Same prompt", "gen-2", 1, timestamp)
        self.assertNotEqual(banner, square)
        self.assertIn("gen-1", banner)
        self.assertIn("gen-2", square)

    def test_campaign_shot_filenames_sort_banner_then_numbered_squares(self) -> None:
        timestamp = datetime(2025, 1, 1, 12, 0, 0)
        banner = result_filename("Prompt", "banner", 1, timestamp, shot_id="banner", shot_label="Hero banner")
        square_1 = result_filename("Prompt", "square_1", 1, timestamp, shot_id="square_1", shot_label="Square 1")
        square_4 = result_filename("Prompt", "square_4", 1, timestamp, shot_id="square_4", shot_label="Square 4")

        self.assertTrue(banner.startswith("00_banner_"))
        self.assertTrue(square_1.startswith("01_"))
        self.assertTrue(square_4.startswith("04_"))
        self.assertEqual(sorted([square_4, banner, square_1]), [banner, square_1, square_4])

    def test_banner_copy_is_composited_locally_and_target_size_is_not_reapplied(self) -> None:
        source = io.BytesIO()
        Image.new("RGB", (320, 180), (80, 120, 150)).save(source, format="PNG")
        original = source.getvalue()

        rendered, target_size, copy = executor_module.postprocess_generated_image(
            original,
            {"bannerCopy": {"headline": "Bikini BI02 bèo nhún", "supporting": "Thiết kế hai mảnh"}},
            (640, 360),
        )

        self.assertIsNone(target_size)
        self.assertEqual(copy, {"headline": "Bikini BI02 bèo nhún", "supporting": "Thiết kế hai mảnh"})
        self.assertNotEqual(rendered, original)
        with Image.open(io.BytesIO(rendered)) as image:
            self.assertEqual(image.size, (640, 360))

    def test_non_banner_images_bypass_banner_compositor(self) -> None:
        original = b"image bytes"
        rendered, target_size, copy = executor_module.postprocess_generated_image(
            original, {}, (1080, 1080),
        )

        self.assertEqual(rendered, original)
        self.assertEqual(target_size, (1080, 1080))
        self.assertIsNone(copy)

    async def test_advance_queues_all_independent_image_nodes_together(self) -> None:
        image_node = {"id": "in1", "type": "image", "data": {"asset": "source"}}
        generated = [
            {"id": f"gen-{index}", "type": "generate", "data": {"prompt": f"Prompt {index}", "inputs": ["in1"], "count": 1}}
            for index in range(1, 6)
        ]
        graph = {
            "nodes": [image_node, *generated],
            "edges": [{"id": f"e-{node['id']}", "source": "in1", "target": node["id"]} for node in generated],
        }
        states = [{"node_id": "in1", "status": "done"}] + [
            {"node_id": node["id"], "status": "waiting"} for node in generated
        ]
        run = {"id": "run-parallel-test", "status": "queued", "graph": json.dumps(graph)}
        scheduler = executor_module.executor
        with patch.object(executor_module.db, "one", return_value=run), \
             patch.object(executor_module.db, "all_rows", return_value=states), \
             patch.object(scheduler, "_set_node"), \
             patch.object(scheduler, "_run_node", new_callable=AsyncMock) as run_node:
            scheduler._advance(run["id"])
            tasks = [task for (run_id, _), task in scheduler._tasks.items() if run_id == run["id"]]
            self.assertEqual(len(tasks), 5)
            await asyncio.gather(*tasks)
            self.assertEqual(run_node.await_count, 5)
            for key in [key for key in scheduler._tasks if key[0] == run["id"]]:
                scheduler._tasks.pop(key, None)


if __name__ == "__main__":
    unittest.main()
