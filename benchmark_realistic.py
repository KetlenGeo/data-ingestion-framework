"""Mede cargas de pedidos com JSON e operações de escrita representativas."""
import argparse
import json
import platform
import sqlite3
import subprocess
import sys
import tempfile
from contextlib import closing
from pathlib import Path
from statistics import median
from time import perf_counter

from load_modes import Loader, Mode
from scenarios import order_record, orders


def run_case(mode: Mode, size: int) -> dict:
    with tempfile.TemporaryDirectory() as directory:
        path = str(Path(directory) / "orders.sqlite3")
        loader = Loader(path)
        if mode != Mode.APPEND:
            loader.load(orders(0,size), Mode.APPEND)
        offset = size // 2 if mode in (Mode.UPSERT,Mode.MERGE) else 0
        start = perf_counter()
        affected = loader.load(orders(offset,offset+size,2), mode,
                               complete_snapshot=mode in (Mode.OVERWRITE,Mode.MERGE))
        elapsed = perf_counter() - start
        first = 0 if mode != Mode.MERGE else offset
        end = offset + size
        with closing(sqlite3.connect(path)) as db:
            expected_count = end-first
            expected_affected = size + (size if mode == Mode.OVERWRITE else offset if mode == Mode.MERGE else 0)
            if affected != expected_affected:
                raise RuntimeError("Operações afetadas divergentes.")
            cursor = db.execute("SELECT key,version,value,deleted_at FROM records ORDER BY key")
            # Conferência integral de chaves, versões e conteúdo, fora da medição.
            for i in range(first,end):
                version = 1 if mode == Mode.UPSERT and i < offset else 2
                r = order_record(i,version)
                if cursor.fetchone() != (r.key,r.version,r.value,None):
                    raise RuntimeError(f"Registro divergente: {i}")
            if cursor.fetchone() is not None:
                raise RuntimeError("Registros excedentes.")
        rss = None
        if sys.platform in ("linux","darwin"):
            import resource
            rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / (1024 if sys.platform == "linux" else 1024**2)
        return {"seconds":elapsed,"input_rows_per_second":size/elapsed,"peak_rss_mib":rss,
                "affected":affected,"destination_rows":expected_count}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sizes",nargs="+",type=int,default=[10000,100000,1000000])
    parser.add_argument("--repeats",type=int,default=3)
    parser.add_argument("--case",choices=[m.value for m in Mode])
    args = parser.parse_args()
    if min(args.sizes)<2 or args.repeats<1:
        parser.error("Volumes >= 2 e repetições positivas.")
    if args.case:
        print(json.dumps(run_case(Mode(args.case),args.sizes[0])))
        return
    print(json.dumps({"scenario":"orders","python":platform.python_version(),"sqlite":sqlite3.sqlite_version,
                      "platform":platform.platform(),"repeats":args.repeats}),flush=True)
    for size in args.sizes:
        for mode in Mode:
            samples = [json.loads(subprocess.check_output([sys.executable,__file__,"--case",mode.value,"--sizes",str(size)],text=True)) for _ in range(args.repeats)]
            memory = [s["peak_rss_mib"] for s in samples if s["peak_rss_mib"] is not None]
            print(json.dumps({"mode":mode.value,"rows":size,"samples":samples,
                              "median_seconds":median(s["seconds"] for s in samples),
                              "median_rows_per_second":median(s["input_rows_per_second"] for s in samples),
                              "max_rss_mib":max(memory,default=None)}),flush=True)


if __name__ == "__main__":
    main()
