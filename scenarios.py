"""Pedidos fictícios determinísticos, com atributos de negócio e versões."""
from datetime import date, timedelta
import json
from collections.abc import Iterator
from load_modes import Record


def order_record(i: int, version: int = 1) -> Record:
    quantity = i % 8 + 1
    cents = 1000 + i % 90000
    data = {
        "order_id": f"pedido-{i:09d}",
        "customer_id": f"cliente-{0 if i % 10 < 7 else i % 10000:05d}",
        "product_id": f"produto-{i % 250:04d}",
        "order_date": (date(2025, 1, 1) + timedelta(days=i % 365)).isoformat(),
        "status": "PAID" if version > 1 else "OPEN",
        "quantity": quantity,
        "unit_price_cents": cents,
        "total_cents": quantity * cents,
        "currency": "BRL",
        "channel": ("APP", "WEB", "STORE")[i % 3],
        "store": f"loja-{i % 30:03d}",
        "payment_reference": None if i % 7 == 0 else f"ref-{i:09d}",
        "description": f"Pedido fictício de produto {i % 250:04d}",
    }
    return Record(data["order_id"], version, json.dumps(data, ensure_ascii=False, separators=(",", ":")))


def orders(start: int, stop: int, version: int = 1) -> Iterator[Record]:
    return (order_record(i, version) for i in range(start, stop))
