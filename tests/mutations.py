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
    ('invariants', 'if run(candidate) == key:', 'if run(candidate) is not None:',
     'test_reduce_args.Reduction.test_same_bug', 'wrong failure identity'),
    ('invariants', 'while candidate is not None and calls < budget - 1:',
     'while candidate is not None and calls < budget:',
     'test_reduce_args.Reduction.test_budgets', 'EXHAUSTIVE'),
    ('invariants', 'if valid(args) is not True:', 'fn(*args)\n    if valid(args) is not True:',
     'test_counterexample.Counterexample.test_no_early_call', 'called before validation'),
]


def run(case, *, mutate, joint=False):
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
            text = text.replace(before, after)
            if joint:
                for src, dst in JOINT_EDITS:
                    if text.count(src) != 1:
                        raise RuntimeError(f'Update joint mutation anchor: {src}')
                    text = text.replace(src, dst)
            target.write_text(text, encoding='utf-8')
        env = dict(os.environ, PYTHONPATH=os.pathsep.join([str(folder), str(tests)]))
        result = subprocess.run([sys.executable, '-B', '-m', 'unittest', test], cwd=folder,
                                env=env, text=True, capture_output=True, timeout=30)
        log = result.stderr
        if mutate:
            ok = (result.returncode == 1 and 'AssertionError' in log and signal in log
                  and 'FAIL: ' + test.split('.')[-1] in log and 'ERROR:' not in log)
        else:
            ok = result.returncode == 0 and 'Ran 1 test' in log and log.strip().endswith('OK')
        if mutate and joint:
            ok = ok and 'exceeded budget' in log and 'failures=2' in log
        if not ok:
            raise RuntimeError(f'{test}: unexpected outcome (mutate={mutate})\n{log}')


JOINT_EDITS = [('calls < budget - 1:', 'calls < budget:')]
JOINT = ('invariants', 'if run(candidate) == key:', 'if run(candidate) is not None:',
         'test_reduce_args.Reduction.test_joint_control', 'wrong failure identity')


if __name__ == '__main__':
    for case in CASES:
        run(case, mutate=False)
        run(case, mutate=True)
        print('Detected:', case[3])
    run(JOINT, mutate=False)
    run(JOINT, mutate=True, joint=True)
    print('Mutation checks:', len(CASES), 'single and 1 joint')
