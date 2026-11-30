"""Ingestão incremental de eventos fictícios com checkpoint transacional."""
import sqlite3
from dataclasses import dataclass
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS source_events (
    seq INTEGER PRIMARY KEY CHECK (seq > 0), entity_id INTEGER NOT NULL,
    payload TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS target_entities (
    entity_id INTEGER PRIMARY KEY, seq INTEGER NOT NULL, payload TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS checkpoint (
    id INTEGER PRIMARY KEY CHECK (id = 1), seq INTEGER NOT NULL
);
INSERT OR IGNORE INTO checkpoint VALUES (1, 0);
CREATE TABLE IF NOT EXISTS audit (
    id INTEGER PRIMARY KEY, start_seq INTEGER NOT NULL, end_seq INTEGER NOT NULL,
    records INTEGER NOT NULL, committed_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
"""


@dataclass(frozen=True)
class BatchResult:
    start_seq: int
    end_seq: int
    records: int


def initialize(db: sqlite3.Connection) -> None:
    db.executescript(SCHEMA)


def ingest_batch(db: sqlite3.Connection, batch_size: int = 1000) -> BatchResult:
    if batch_size <= 0:
        raise ValueError("O tamanho do lote deve ser positivo.")
    # Serializa escritores e mantém destino, checkpoint e auditoria atômicos.
    db.execute("BEGIN IMMEDIATE")
    try:
        start = db.execute("SELECT seq FROM checkpoint WHERE id = 1").fetchone()[0]
        rows = db.execute(
            "SELECT seq, entity_id, payload FROM source_events "
            "WHERE seq > ? ORDER BY seq LIMIT ?", (start, batch_size)
        ).fetchall()
        end = rows[-1][0] if rows else start
        if rows:
            db.executemany(
                "INSERT INTO target_entities (seq, entity_id, payload) VALUES (?, ?, ?) "
                "ON CONFLICT(entity_id) DO UPDATE SET seq=excluded.seq, payload=excluded.payload "
                "WHERE excluded.seq > target_entities.seq", rows
            )
            db.execute("UPDATE checkpoint SET seq = ? WHERE id = 1", (end,))
            db.execute("INSERT INTO audit(start_seq, end_seq, records) VALUES (?, ?, ?)",
                       (start, end, len(rows)))
        db.commit()
        return BatchResult(start, end, len(rows))
    except BaseException:
        db.rollback()
        raise


def demo(path: Path) -> None:
    with sqlite3.connect(path) as db:
        initialize(db)
        db.executemany("INSERT OR IGNORE INTO source_events VALUES (?, ?, ?)",
                       [(1, 10, "pedido criado"), (2, 20, "pedido criado"),
                        (3, 10, "pedido entregue")])
        db.commit()
        while (result := ingest_batch(db, 2)).records:
            print(result)
        print(db.execute("SELECT * FROM target_entities ORDER BY entity_id").fetchall())


if __name__ == "__main__":
    demo(Path("demo.sqlite3"))
