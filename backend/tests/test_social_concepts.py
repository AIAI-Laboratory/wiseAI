import tempfile
import unittest
from pathlib import Path

from app import config, db


class SocialConceptTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.original = config.APP_DIR, config.DB_PATH
        config.APP_DIR = Path(self.temp.name) / "app"
        config.DB_PATH = config.APP_DIR / "studio.db"
        db.init()

    def tearDown(self) -> None:
        db._conn.close()
        db._conn = None
        config.APP_DIR, config.DB_PATH = self.original
        self.temp.cleanup()

    def test_concept_records_round_trip_through_database(self) -> None:
        concept_id = db.new_id()
        db.execute("INSERT INTO social_concepts(id, name, platform, brief, prompt_template, settings, created_at, updated_at) VALUES(?, ?, ?, ?, ?, ?, ?, ?)",
                   (concept_id, "Product launch", "instagram", "New ceramic cup", "Show {product} in warm light", '{"aspect":"4:3"}', 1.0, 1.0))
        stored = db.one("SELECT * FROM social_concepts WHERE id = ?", (concept_id,))
        self.assertEqual(stored["name"], "Product launch")
        self.assertEqual(stored["platform"], "instagram")
        self.assertEqual(stored["brief"], "New ceramic cup")
        self.assertEqual(stored["prompt_template"], "Show {product} in warm light")
        self.assertEqual(stored["settings"], '{"aspect":"4:3"}')


if __name__ == "__main__":
    unittest.main()
