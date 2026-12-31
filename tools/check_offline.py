"""One offline gate for PRs and local runs. No model, browser or desktop startup."""
import argparse
import os
from pathlib import Path
import re
import subprocess
import sys
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
MONTAGE = {
    'film_approval_test.FilmApproval.test_auto_full',
    'film_approval_test.FilmApproval.test_manual_full',
    'film_approval_test.FilmApproval.test_no_cross_mode_or_stale_approval',
    'film_tools_test.Checks.test_native_checkpoint_does_not_approve_or_overwrite',
    'film_tools_test.JsonPatch.test_draft_repair_no_approval_and_conflicts',
    'film_tools_test.Stage.test_engine_manifest_and_current_contract',
}


def node():
    files = sorted(ROOT.glob('tests/*.test.mjs'))
    if not files:
        raise RuntimeError('No Node test files found')
    proc = subprocess.run(['node', '--test', '--test-reporter=tap', *files],
                          cwd=ROOT, stdout=subprocess.PIPE, text=True)
    print(proc.stdout, end='')
    counts = {k: int(n) for k, n in re.findall(
        r'^# (tests|pass|fail|cancelled|skipped|todo) (\d+)$', proc.stdout, re.M)}
    passed = counts.get('pass', 0)
    skipped = counts.get('skipped', 0) + counts.get('todo', 0)
    failed = counts.get('fail', 0) + counts.get('cancelled', 0)
    ok = proc.returncode == 0 and passed >= 23 and passed == counts.get('tests') and not (failed or skipped)
    return passed, failed, skipped, ok


def python(full):
    suite = unittest.defaultTestLoader.discover(str(ROOT/'tests'), pattern='*_test.py')
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    expected = set() if full else MONTAGE
    skipped = {test.id() for test, _ in result.skipped}
    if skipped != expected:
        print('Unexpected skip set (missing or additional):', sorted(skipped ^ expected))
    failed = len(result.failures) + len(result.errors) + len(result.unexpectedSuccesses)
    omitted = len(result.skipped) + len(result.expectedFailures)
    passed = max(0, result.testsRun - failed - omitted)
    ok = result.wasSuccessful() and skipped == expected and omitted == len(expected) and result.testsRun >= 43
    return passed, failed, omitted, ok


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--full', action='store_true', help='require FILM_TEST_ROOT and zero skips')
    args = parser.parse_args()
    if args.full:
        path = os.environ.get('FILM_TEST_ROOT')
        if not path or not (Path(path)/'lib/checkpoint.py').is_file():
            parser.error('--full requires a trusted OpenMontage checkout at FILM_TEST_ROOT')
        os.environ['FILM_ENGINE_ROOT'] = os.environ['FILM_TEST_ROOT'] = str(Path(path).resolve())
    else:
        for key in ('FILM_TEST_ROOT', 'FILM_ENGINE_ROOT'):
            os.environ.pop(key, None)

    summary = ['| Suite | Passed | Failed | Skipped | Seconds | Gate |',
               '|---|---:|---:|---:|---:|---|']
    success = True
    for label, run in [('Node', node), ('Python', lambda: python(args.full))]:
        start = time.monotonic()
        try:
            passed, failed, skipped, ok = run()
        except Exception:
            import traceback
            traceback.print_exc()
            passed, failed, skipped, ok = '-', 'error', '-', False
        success &= ok
        seconds = time.monotonic() - start
        summary.append(f"| {label} | {passed} | {failed} | {skipped} | {seconds:.2f} | {'PASS' if ok else 'FAIL'} |")
    if not args.full:
        summary += ['', 'Only the six named OpenMontage integration tests may skip without the engine.']
    print('\n'.join(summary))
    if os.environ.get('GITHUB_STEP_SUMMARY'):
        with open(os.environ['GITHUB_STEP_SUMMARY'], 'a', encoding='utf-8') as stream:
            print('\n'.join(summary), file=stream)
    return 0 if success else 1


if __name__ == '__main__':
    sys.exit(main())
