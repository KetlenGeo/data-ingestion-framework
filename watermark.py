"""Paginação por watermark simples ou composto, com replay sem regressão."""
import sqlite3
from typing import Callable


def scan(db: sqlite3.Connection, consume: Callable[[sqlite3.Connection, list[tuple]], None], *,
         compound: bool = True, batch_size: int = 1000,
         replay: tuple[int, int] | None = None) -> int:
    """Origem imutável; cursor único (version, id), ou version única no modo simples.

    O consumidor deve usar a mesma conexão e não confirmar transações.
    Replay usa intervalo fechado de versões e não altera o checkpoint.
    """
    if batch_size <= 0 or (replay and replay[0] > replay[1]):
        raise ValueError('Intervalo ou lote inválido.')
    db.execute('BEGIN IMMEDIATE')
    try:
        db.execute('CREATE TABLE IF NOT EXISTS watermarks(mode TEXT PRIMARY KEY, version INTEGER NOT NULL, id INTEGER NOT NULL)')
        mode = 'compound' if compound else 'simple'
        if not compound and db.execute('SELECT 1 FROM source_rows GROUP BY version HAVING COUNT(*) > 1 LIMIT 1').fetchone():
            raise ValueError('Watermark simples exige versão única.')
        cursor = db.execute('SELECT version,id FROM watermarks WHERE mode=?', (mode,)).fetchone()
        cursor = (replay[0]-1, 0) if replay else (cursor or (-1, 0))
        condition = '(version,id) > (?,?)' if compound else 'version > ?'
        total = 0
        while True:
            params = cursor if compound else (cursor[0],)
            query = 'SELECT version,id,value FROM source_rows WHERE ' + condition
            if replay:
                query += ' AND version <= ?'
                params += (replay[1],)
            rows = db.execute(query + ' ORDER BY version,id LIMIT ?', (*params,batch_size)).fetchall()
            if not rows:
                break
            consume(db, rows)
            cursor = rows[-1][:2]
            total += len(rows)
        if not replay and total:
            db.execute('INSERT INTO watermarks VALUES (?,?,?) ON CONFLICT(mode) DO UPDATE SET version=excluded.version,id=excluded.id', (mode,*cursor))
        db.commit()
        return total
    except BaseException:
        db.rollback()
        raise
