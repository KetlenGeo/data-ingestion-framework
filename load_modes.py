"""Estratégias de carga para uma base demonstrativa SQLite."""
from contextlib import closing
from dataclasses import dataclass
from enum import Enum
import sqlite3
from time import monotonic
from typing import Iterable


class Mode(str, Enum):
    APPEND = 'append'
    OVERWRITE = 'overwrite'
    UPSERT = 'upsert'
    MERGE = 'merge'


@dataclass(frozen=True)
class Record:
    key: str
    version: int
    value: str


class Loader:
    def __init__(self, path: str):
        self.path = path
        with closing(sqlite3.connect(path)) as db:
            db.executescript('''
            CREATE TABLE IF NOT EXISTS records (
                key TEXT PRIMARY KEY, version INTEGER NOT NULL, value TEXT NOT NULL,
                deleted_at TEXT);
            CREATE TABLE IF NOT EXISTS load_audit (
                id INTEGER PRIMARY KEY, mode TEXT NOT NULL, status TEXT NOT NULL,
                received INTEGER NOT NULL, affected INTEGER NOT NULL,
                seconds REAL NOT NULL, error TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP);
            ''')

    def load(self, records: Iterable[Record], mode: Mode, *,
             delete_keys: Iterable[str] = (), soft_delete: bool = False,
             complete_snapshot: bool = False, allow_empty: bool = False) -> int:
        mode = Mode(mode)
        start = monotonic()
        received = affected = 0
        with closing(sqlite3.connect(self.path)) as db:
            try:
                db.execute('BEGIN IMMEDIATE')
                db.execute('CREATE TEMP TABLE stage(key TEXT PRIMARY KEY, version INTEGER NOT NULL, value TEXT NOT NULL)')
                db.execute('CREATE TEMP TABLE removals(key TEXT PRIMARY KEY)')
                db.executemany('INSERT INTO stage VALUES (?, ?, ?)',
                               ((r.key, r.version, r.value) for r in records))
                received = db.execute('SELECT COUNT(*) FROM stage').fetchone()[0]
                db.executemany('INSERT INTO removals VALUES (?)', ((k,) for k in delete_keys))
                count = db.execute('SELECT COUNT(*) FROM removals').fetchone()[0]
                if count and mode != Mode.MERGE:
                    raise ValueError('Exclusões explícitas exigem merge.')
                if db.execute('SELECT 1 FROM stage JOIN removals USING(key) LIMIT 1').fetchone():
                    raise ValueError('Uma chave não pode ser atualizada e excluída na mesma carga.')
                if complete_snapshot and mode not in (Mode.OVERWRITE, Mode.MERGE):
                    raise ValueError('Snapshot completo exige overwrite ou merge.')
                if mode == Mode.OVERWRITE and not complete_snapshot:
                    raise ValueError('Overwrite exige confirmação de snapshot completo.')
                if complete_snapshot and not received and not allow_empty:
                    raise ValueError('Snapshot vazio exige autorização explícita.')
                if mode == Mode.OVERWRITE:
                    affected += db.execute('DELETE FROM records').rowcount
                sql = 'INSERT INTO records(key, version, value) SELECT key, version, value FROM stage WHERE 1 '
                if mode == Mode.APPEND:
                    sql += 'ON CONFLICT(key) DO NOTHING'
                else:
                    sql += ('ON CONFLICT(key) DO UPDATE SET version=excluded.version, '
                            'value=excluded.value, deleted_at=NULL WHERE excluded.version > records.version')
                affected += db.execute(sql).rowcount
                if mode == Mode.MERGE:
                    predicate = 'key IN (SELECT key FROM removals)'
                    if complete_snapshot:
                        predicate += ' OR NOT EXISTS (SELECT 1 FROM stage WHERE stage.key=records.key)'
                    if soft_delete:
                        affected += db.execute('UPDATE records SET deleted_at=CURRENT_TIMESTAMP WHERE deleted_at IS NULL AND (' + predicate + ')').rowcount
                    else:
                        affected += db.execute('DELETE FROM records WHERE ' + predicate).rowcount
                db.execute('INSERT INTO load_audit(mode,status,received,affected,seconds) VALUES (?, ?, ?, ?, ?)',
                           (mode.value, 'success', received, affected, monotonic()-start))
                db.commit()
                return affected
            except Exception as exc:
                db.rollback()
                with db:
                    db.execute('INSERT INTO load_audit(mode,status,received,affected,seconds,error) VALUES (?, ?, ?, ?, ?, ?)',
                               (mode.value, 'failure', received, 0, monotonic()-start, type(exc).__name__))
                raise
