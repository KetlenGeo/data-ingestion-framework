import sqlite3
import unittest

from ingestion import initialize, ingest_batch


class IngestionTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        initialize(self.db)
        self.db.executemany("INSERT INTO source_events VALUES (?, ?, ?)",
                            [(1, 10, "novo"), (3, 20, "novo"), (4, 10, "entregue")])
        self.db.commit()

    def test_incremental_and_idempotent(self):
        self.assertEqual(ingest_batch(self.db, 2).end_seq, 3)
        self.assertEqual(ingest_batch(self.db, 2).end_seq, 4)
        self.assertEqual(ingest_batch(self.db, 2).records, 0)
        self.assertEqual(self.db.execute("SELECT payload FROM target_entities WHERE entity_id=10").fetchone()[0], "entregue")
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM target_entities").fetchone()[0], 2)
        self.assertEqual(self.db.execute("SELECT SUM(records) FROM audit").fetchone()[0], 3)

    def test_atomic_rollback_and_retry(self):
        self.db.execute("CREATE TRIGGER fail_audit BEFORE INSERT ON audit BEGIN SELECT RAISE(ABORT, 'falha'); END")
        with self.assertRaises(sqlite3.IntegrityError):
            ingest_batch(self.db)
        self.assertEqual(self.db.execute("SELECT seq FROM checkpoint").fetchone()[0], 0)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM target_entities").fetchone()[0], 0)
        self.db.execute("DROP TRIGGER fail_audit")
        self.assertEqual(ingest_batch(self.db).records, 3)

    def test_new_events(self):
        ingest_batch(self.db)
        self.db.execute("INSERT INTO source_events VALUES (5, 30, 'novo')")
        self.db.commit()
        self.assertEqual(ingest_batch(self.db).records, 1)

    def test_invalid_batch(self):
        with self.assertRaises(ValueError):
            ingest_batch(self.db, 0)
