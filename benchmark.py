"""Benchmark local: cada cenário executado em um processo e banco novos."""
import argparse
import json
import platform
import sqlite3
import subprocess
import sys
import tempfile
from contextlib import closing
from pathlib import Path
from time import perf_counter
from statistics import median

from load_modes import Loader, Mode, Record


def peak_rss_mib() -> float | None:
    # No Windows, resource não está disponível na biblioteca padrão.
    if sys.platform not in ('linux', 'darwin'):
        return None
    import resource
    divisor = 1024 if sys.platform == 'linux' else 1024**2
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / divisor


def run_case(mode: Mode, n: int) -> dict:
    with tempfile.TemporaryDirectory() as directory:
        path = str(Path(directory) / 'benchmark.sqlite3')
        loader = Loader(path)
        half = n // 2
        if mode != Mode.APPEND:
            loader.load((Record(str(i), 1, 'ficticio') for i in range(n)), Mode.APPEND)
        offset = half if mode == Mode.MERGE else 0
        start = perf_counter()
        affected = loader.load(
            (Record(str(i), 2, 'ficticio-atualizado') for i in range(offset, offset+n)),
            mode, complete_snapshot=mode in (Mode.OVERWRITE, Mode.MERGE),
        )
        elapsed = perf_counter() - start
        with closing(sqlite3.connect(path)) as db:
            count, = db.execute('SELECT COUNT(*) FROM records').fetchone()
            if count != n:
                raise RuntimeError(f'Contagem inesperada: {count}')
            if db.execute('SELECT COUNT(*) FROM records WHERE version=2').fetchone()[0] != n:
                raise RuntimeError('Versões inesperadas')
        return {'seconds': elapsed, 'rows_per_second': n / elapsed,
                'peak_rss_mib': peak_rss_mib(), 'affected': affected}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--sizes', nargs='+', type=int, default=[10000,100000,1000000])
    parser.add_argument('--repeats', type=int, default=3)
    parser.add_argument('--case', choices=[m.value for m in Mode])
    args = parser.parse_args()
    if min(args.sizes) <= 0 or args.repeats <= 0:
        parser.error('Volumes e repetições devem ser positivos.')
    if args.case:
        print(json.dumps(run_case(Mode(args.case), args.sizes[0])))
        return
    print(json.dumps({'python':platform.python_version(), 'sqlite':sqlite3.sqlite_version,
                      'platform':platform.platform(), 'repeats':args.repeats}), flush=True)
    for n in args.sizes:
        for mode in Mode:
            samples = [json.loads(subprocess.check_output([sys.executable, __file__, '--case', mode.value,
                        '--sizes', str(n)], text=True)) for _ in range(args.repeats)]
            memory = [s['peak_rss_mib'] for s in samples if s['peak_rss_mib'] is not None]
            print(json.dumps({'mode':mode.value, 'rows':n, 'samples':samples,
                              'median_seconds':median(s['seconds'] for s in samples),
                              'median_rows_per_second':median(s['rows_per_second'] for s in samples),
                              'max_rss_mib':max(memory, default=None)}), flush=True)


if __name__ == '__main__':
    main()
