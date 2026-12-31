"""Trusted Linux/WSL checkout only. Never run a fork's code against local runtimes."""
import argparse
import json
import os
from pathlib import Path
from statistics import median
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import monotonic

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--runs', type=int, default=3, choices=range(1, 11))
    args = parser.parse_args()
    inputs = ['build/frontend/index.html', 'host/archives.json']
    inputs += ['build/' + name + '.tgz' for name in ('runtime', 'engine', 'montage', 'plugins')]
    missing = [name for name in inputs if not (ROOT/name).is_file()]
    if missing:
        raise SystemExit('Local runtime required (see BUILDING.md): ' + ', '.join(missing))

    # Do not inherit credentials, user profiles, or the normal project library.
    with TemporaryDirectory(prefix='film-host-') as home:
        env = dict(HOME=home, PATH=os.environ['PATH'], LANG='C.UTF-8')
        timings = {}
        def run(name, *cmd):
            start = monotonic()
            subprocess.run([sys.executable, '-IB', *cmd], cwd=ROOT, env=env, check=True, timeout=420)
            elapsed = round(monotonic() - start, 3)
            timings.setdefault(name, []).append(elapsed)
            print(f'{name}: {elapsed}s', flush=True)

        run('prepare', 'host/start.py', '--test', '--prepare')
        for _ in range(args.runs):
            run('handshake', 'tools/smoke.py')
            run('engine', 'tools/engine-test.py')
        report = {key: {'seconds': data, 'median': median(data)} for key, data in timings.items()}
        folder = ROOT/'checks'
        folder.mkdir(exist_ok=True)
        (folder/'runtime.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
        print(json.dumps(report))


if __name__ == '__main__':
    main()
