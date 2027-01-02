"""Read-only package inventory. Run with python3 -I -B; never imports sibling scripts."""
import argparse
import ast
import hashlib
from importlib.util import find_spec
import json
import os
from pathlib import Path
import re
import stat

FILES = {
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


class Mismatch(ValueError):
    """Relative names only; never the absolute location."""

    def __init__(self, seen, irregular=()):
        super().__init__('package contents differ')
        self.details = dict(missing=sorted(FILES - seen),
                            unexpected=sorted((seen - FILES) | set(irregular)))


def cache_mode():
    if os.environ.get('IC_NO_CACHE', '') not in ('', '0'):  # same rule as ic_replay
        return 'disabled'
    home = Path(os.environ.get('HERMES_HOME', ''))
    try:
        if not home.is_absolute() or not home.is_dir():
            return 'no_profile'
        try:
            (home / '.invariant-check-client').lstat()
        except FileNotFoundError:
            if find_spec('fcntl') and hasattr(os, 'O_NOFOLLOW'):
                return 'local_supported'
            return 'unsupported'
        return 'client'
    except OSError:
        return 'unavailable'


def inventory(root):
    paths, irregular = set(), set()
    for folder in ('', 'references', 'scripts'):
        parent = root / folder
        if parent.is_symlink():
            raise ValueError('linked directory')
        for path in parent.iterdir():
            name = path.relative_to(root).as_posix()
            mode = path.lstat().st_mode
            if name in ('references', 'scripts', 'scripts/__pycache__') and stat.S_ISDIR(mode):
                continue
            if not stat.S_ISREG(mode):
                irregular.add(name)
            paths.add(name)
    if irregular or paths != FILES:
        raise Mismatch(paths, irregular)
    digest = hashlib.sha256()
    functions = []
    for name in sorted(paths):
        data = (root / name).read_bytes()
        digest.update(name.encode() + b'\0' + hashlib.sha256(data).digest())
        if name == 'SKILL.md':
            header = data.decode('utf-8').split('---', 2)
            if len(header) != 3 or header[0] != '':
                raise ValueError('missing header')
            versions = re.findall(r'^version: ([0-9]+[.][0-9]+[.][0-9]+)$', header[1], re.M)
            version, = versions
        if name.endswith('.py'):
            tree = ast.parse(data)
            if name in ('scripts/invariants.py', 'scripts/ic_replay.py'):
                functions.extend(Path(name).stem + '.' + node.name for node in tree.body
                                 if isinstance(node, ast.FunctionDef) and not node.name.startswith('_'))
    return dict(version=version, sha256=digest.hexdigest(), functions=sorted(functions),
                z3_detected=find_spec('z3') is not None, cache=cache_mode())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--expect', help='compare package with a known SHA-256 digest')
    args = parser.parse_args()
    if args.expect is not None and not re.fullmatch('[a-fA-F0-9]{64}', args.expect):
        parser.error('expected 64 hexadecimal digits')
    try:
        result = inventory(Path(__file__).absolute().parents[1])
    except Mismatch as exc:
        print(json.dumps(dict(status='invalid_package', **exc.details), sort_keys=True))
        return 2
    except (OSError, ValueError, SyntaxError, RecursionError):
        print(json.dumps(dict(status='invalid_package')))
        return 2
    if args.expect is not None:
        result['matches'] = args.expect.lower() == result['sha256']
    print(json.dumps(result, sort_keys=True))
    return 0 if result.get('matches', True) else 1


if __name__ == '__main__':
    raise SystemExit(main())
