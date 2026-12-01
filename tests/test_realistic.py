import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from load_modes import Loader, Mode
from scenarios import order_record, orders
from watermark import scan


class RealisticTests(unittest.TestCase):
    def test_order_lifecycle(self):
        with tempfile.TemporaryDirectory() as directory:
            path = str(Path(directory) / "orders.sqlite3")
            loader = Loader(path)
            self.assertEqual(loader.load(orders(0, 1000), Mode.APPEND), 1000)
            self.assertEqual(loader.load(orders(0, 1000), Mode.APPEND), 0)
            self.assertEqual(loader.load(orders(500, 1500, 2), Mode.UPSERT), 1000)
            self.assertEqual(loader.load(orders(500, 1000), Mode.UPSERT), 0)
            loader.load([], Mode.MERGE, delete_keys=[order_record(i).key for i in range(100)], soft_delete=True)
            loader.load([], Mode.MERGE, delete_keys=[order_record(i).key for i in range(100, 200)])
            with closing(sqlite3.connect(path)) as db:
                self.assertEqual(db.execute("SELECT COUNT(*) FROM records").fetchone()[0], 1400)
                self.assertEqual(db.execute("SELECT COUNT(*) FROM records WHERE deleted_at IS NOT NULL").fetchone()[0], 100)
                self.assertEqual(db.execute("SELECT COUNT(*) FROM records WHERE version=2").fetchone()[0], 1000)
            with self.assertRaises(ValueError):
                loader.load([], Mode.OVERWRITE, complete_snapshot=True)
            with self.assertRaises(sqlite3.IntegrityError):
                loader.load([order_record(1), order_record(1)], Mode.OVERWRITE, complete_snapshot=True)
            with closing(sqlite3.connect(path)) as db:
                self.assertEqual(db.execute("SELECT COUNT(*) FROM records").fetchone()[0], 1400)
                self.assertEqual(db.execute("SELECT COUNT(*) FROM load_audit WHERE status='failure'").fetchone()[0], 2)
            loader.load(orders(1000, 2000, 3), Mode.MERGE, complete_snapshot=True)
            with closing(sqlite3.connect(path)) as db:
                actual = db.execute("SELECT key,version,value FROM records ORDER BY key").fetchall()
                self.assertEqual(actual, [(r.key,r.version,r.value) for r in orders(1000,2000,3)])
            loader.load(orders(0, 1000, 4), Mode.OVERWRITE, complete_snapshot=True)
            with closing(sqlite3.connect(path)) as db:
                self.assertEqual(db.execute("SELECT COUNT(*) FROM records WHERE version=4").fetchone()[0], 1000)

    def test_compound_checkpoint_and_replay(self):
        with closing(sqlite3.connect(":memory:")) as db:
            db.executescript("CREATE TABLE source_rows(version INTEGER,id INTEGER,value TEXT,PRIMARY KEY(version,id)); CREATE TABLE target(version INTEGER,id INTEGER,value TEXT,PRIMARY KEY(version,id));")
            db.executemany("INSERT INTO source_rows VALUES (?,?,?)", ((i//10,i,order_record(i).value) for i in range(1000)))
            db.commit()
            def consume(conn, rows):
                conn.executemany("INSERT OR IGNORE INTO target VALUES (?,?,?)", rows)
            self.assertEqual(scan(db, consume, batch_size=17), 1000)
            self.assertEqual(scan(db, consume, replay=(10,20), batch_size=17), 110)
            self.assertEqual(scan(db, consume), 0)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM target").fetchone()[0], 1000)
            self.assertEqual(db.execute("SELECT version,id FROM watermarks").fetchone(), (99,999))
            db.execute("INSERT INTO source_rows VALUES (?,?,?)",(100,1000,order_record(1000).value))
            db.commit()
            def fail(conn, rows):
                consume(conn, rows)
                raise RuntimeError("Falha simulada")
            with self.assertRaises(RuntimeError):
                scan(db, fail)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM target").fetchone()[0],1000)
            self.assertEqual(scan(db, consume),1)
