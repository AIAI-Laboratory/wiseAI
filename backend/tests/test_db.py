import sqlite3
import unittest
from unittest.mock import patch

from app import db


class LegacySchemaMigrationTests(unittest.TestCase):
    def _legacy_connection(self) -> sqlite3.Connection:
        connection = sqlite3.connect(":memory:")
        connection.row_factory = sqlite3.Row
        connection.executescript(
            """
            CREATE TABLE workflows (id TEXT PRIMARY KEY);
            CREATE TABLE social_concepts (id TEXT PRIMARY KEY);
            CREATE TABLE runs (id TEXT PRIMARY KEY, workflow_id TEXT);
            CREATE INDEX runs_workflow ON runs(workflow_id);
            """
        )
        return connection

    def test_removes_empty_legacy_tables_and_unused_run_column(self) -> None:
        connection = self._legacy_connection()
        try:
            with patch.object(db, "_conn", connection):
                db._remove_empty_legacy_workflow_data()

            tables = {row["name"] for row in connection.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
            columns = {row["name"] for row in connection.execute("PRAGMA table_info(runs)")}
            self.assertNotIn("workflows", tables)
            self.assertNotIn("social_concepts", tables)
            self.assertNotIn("workflow_id", columns)
        finally:
            connection.close()

    def test_preserves_nonempty_legacy_data(self) -> None:
        connection = self._legacy_connection()
        connection.execute("INSERT INTO workflows VALUES ('legacy-workflow')")
        connection.execute("INSERT INTO social_concepts VALUES ('legacy-concept')")
        connection.execute("INSERT INTO runs VALUES ('legacy-run', 'legacy-workflow')")
        try:
            with patch.object(db, "_conn", connection):
                db._remove_empty_legacy_workflow_data()

            self.assertEqual(connection.execute("SELECT id FROM workflows").fetchone()[0], "legacy-workflow")
            self.assertEqual(connection.execute("SELECT id FROM social_concepts").fetchone()[0], "legacy-concept")
            self.assertEqual(connection.execute("SELECT workflow_id FROM runs").fetchone()[0], "legacy-workflow")
        finally:
            connection.close()


if __name__ == "__main__":
    unittest.main()
