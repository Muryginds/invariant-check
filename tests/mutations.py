"""Exercise real regression tests against one defect at a time in disposable copies."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
# module, single edit, targeted test, required failure signal
CASES = [
    ('demo', "product('ABC',", "product('ABB',", 'test_demo.Demo.test_plain_run_stays_green_without_z3',
     'coverage or negative control failed: COVERAGE_MISMATCH'),
    ('invariants', 'wanted.remove(key)', 'pass',
     'test_declared.DeclaredCoverage.test_exact_axis_membership_not_just_totals', 'EXHAUSTIVE'),
    ('invariants', 'if type(actual) is not type(expected):', 'if False:',
     'test_grid.Checks.test_coverage', 'EXHAUSTIVE'),
    ('invariants', 'for _ in range(budget):', 'for _ in range(budget - 1):',
     'test_probe.Fast.test_partial', 'SAMPLE'),
    ('ic_replay', 'eligible[:PER_RULE]', 'eligible[:1]',
     'test_release.Release.test_bad_hint_cannot_hide_a_failure', 'SAMPLE'),
    ('invariants', 'for calls in range(3):', 'for calls in range(4):',
     'test_review.Review.test_unending_novelty', 'axxx'),
]


def run(case, *, mutate):
    module, before, after, test, signal = case
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp) / 'invariant-check/scripts'
        folder.mkdir(parents=True)
        tests = Path(tmp) / 'tests'
        tests.mkdir()
        filename = test.split('.')[0] + '.py'
        shutil.copyfile(ROOT / 'tests' / filename, tests / filename)
        for path in (ROOT / 'invariant-check/scripts').glob('*.py'):
            shutil.copyfile(path, folder / path.name)
        target = folder / (module + '.py')
        text = target.read_text(encoding='utf-8')
        if text.count(before) != 1:
            raise RuntimeError(f'Update mutation anchor: {before}')
        if mutate:
            target.write_text(text.replace(before, after), encoding='utf-8')
        env = dict(os.environ, PYTHONPATH=os.pathsep.join([str(folder), str(tests)]))
        result = subprocess.run([sys.executable, '-B', '-m', 'unittest', test], cwd=folder,
                                env=env, text=True, capture_output=True, timeout=30)
        log = result.stderr
        if mutate:
            ok = (result.returncode == 1 and 'AssertionError' in log and signal in log
                  and 'FAIL: ' + test.split('.')[-1] in log and 'ERROR:' not in log)
        else:
            ok = result.returncode == 0 and 'Ran 1 test' in log and log.strip().endswith('OK')
        if not ok:
            raise RuntimeError(f'{test}: unexpected outcome (mutate={mutate})\n{log}')


if __name__ == '__main__':
    for case in CASES:
        run(case, mutate=False)
        run(case, mutate=True)
        print('Detected:', case[3])
    print('Mutation checks:', len(CASES))
