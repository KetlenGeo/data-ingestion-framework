import sqlite3
import tempfile
import unittest
from pathlib import Path
from load_modes import Loader, Mode, Record
from watermark import scan


class Tests(unittest.TestCase):
    def test_modes(self):
        with tempfile.TemporaryDirectory() as d:
            path = str(Path(d)/'demo.db')
            loader = Loader(path)
            a = Record('a',1,'fictício')
            self.assertEqual(loader.load([a],Mode.APPEND),1)
            self.assertEqual(loader.load([a],Mode.APPEND),0)
            self.assertEqual(loader.load([Record('a',2,'novo')],Mode.UPSERT),1)
            self.assertEqual(loader.load([a],Mode.UPSERT),0)
            loader.load([],Mode.MERGE,delete_keys=['a'],soft_delete=True)
            with sqlite3.connect(path) as db:
                self.assertIsNotNone(db.execute('SELECT deleted_at FROM records').fetchone()[0])
            loader.load([],Mode.MERGE,delete_keys=['a'])
            loader.load([a],Mode.OVERWRITE,complete_snapshot=True)
            with self.assertRaises(ValueError):
                loader.load([],Mode.OVERWRITE,complete_snapshot=True)
            with self.assertRaises(sqlite3.IntegrityError):
                loader.load([a,a],Mode.OVERWRITE,complete_snapshot=True)
            with sqlite3.connect(path) as db:
                self.assertEqual(db.execute('SELECT COUNT(*) FROM records').fetchone()[0],1)
                self.assertEqual(db.execute("SELECT COUNT(*) FROM load_audit WHERE status='failure'").fetchone()[0],2)
            loader.load([Record('b',1,'outro')],Mode.MERGE,complete_snapshot=True)
            with sqlite3.connect(path) as db:
                self.assertEqual(db.execute('SELECT key FROM records').fetchall(),[('b',)])

    def test_watermark(self):
        with sqlite3.connect(':memory:') as db:
            db.executescript('CREATE TABLE source_rows(version INTEGER, id INTEGER, value TEXT, PRIMARY KEY(version,id)); CREATE TABLE target(version INTEGER,id INTEGER,value TEXT, PRIMARY KEY(version,id)); INSERT INTO source_rows VALUES (1,1,"a"),(1,2,"b"),(2,1,"c");')
            def consume(conn,rows):
                conn.executemany('INSERT OR IGNORE INTO target VALUES (?,?,?)',rows)
            self.assertEqual(scan(db,consume,batch_size=1),3)
            self.assertEqual(scan(db,consume),0)
            self.assertEqual(scan(db,consume,replay=(1,1)),2)
            self.assertEqual(scan(db,consume),0)
            with self.assertRaises(ValueError):
                scan(db,consume,compound=False)
            db.execute('DELETE FROM source_rows WHERE version=1 AND id=2')
            db.commit()
            self.assertEqual(scan(db,consume,compound=False),2)
