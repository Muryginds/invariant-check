"""Release gate: run with the Hermes interpreter and repository on PYTHONPATH."""
from pathlib import Path
from tools.skills_guard import scan_skill

package = Path(__file__).resolve().parents[1] / 'invariant-check'
expected = {
    'SKILL.md',
    'references/challenge-reduce.md',
    'references/deep.md',
    'references/desktop.md',
    'references/grid.md',
    'references/numbers.md',
    'references/probe.md',
    'references/projects.md',
    'references/prove.md',
    'references/recovery.md',
    'references/release.md',
    'references/replay.md',
    'references/results.md',
    'references/review.md',
    'references/schedules.md',
    'references/state.md',
    'scripts/demo.py',
    'scripts/doctor.py',
    'scripts/ic_bridge.py',
    'scripts/ic_replay.py',
    'scripts/invariants.py',
}
entries = list(package.rglob('*'))
actual = {p.relative_to(package).as_posix() for p in entries if p.is_file()}
if package.is_symlink() or any(p.is_symlink() for p in entries) or actual != expected:
    raise SystemExit('Unexpected package contents; inspect the clean checkout')
result = scan_skill(package, trust_level='community')
print('Hermes:', result.verdict, 'findings:', len(result.findings), 'files:', len(actual))
if result.verdict != 'safe' or result.findings:
    raise SystemExit('Release blocked: review the package')
