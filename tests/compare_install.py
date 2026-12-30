"""Read-only comparison of offline package snapshots; run with python3 -IB."""
import argparse
import hashlib
import json
import os
from contextlib import ExitStack
from pathlib import Path
import runpy
import stat

FILES = runpy.run_path(str(Path(__file__).resolve().parents[1] /
                           'invariant-check/scripts/doctor.py'))['FILES']


def classify(base, local, target):
    if local == target:
        return 'same' if base in (None, local) else 'parallel'
    if base is None:
        return 'different'
    if local == base:
        return 'update'
    return 'local' if target == base else 'conflict'

def _stamp(info):
    return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns)


def _folder(stack, name, parent=None):
    fd = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent)
    stack.callback(os.close, fd)
    return fd


def _read(parent, name):
    info = os.stat(name, dir_fd=parent, follow_symlinks=False)
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > 4 * 1024**2:
        raise ValueError('invalid entry')
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
    with os.fdopen(os.open(name, flags, dir_fd=parent), 'rb') as stream:
        if _stamp(os.fstat(stream.fileno())) != _stamp(info):
            raise ValueError('replaced')
        data = stream.read(info.st_size + 1)
        if len(data) != info.st_size or _stamp(os.fstat(stream.fileno())) != _stamp(info):
            raise ValueError('unstable')
    return hashlib.sha256(data).digest(), _stamp(info)


def _check_names(actual, expected):
    missing = expected - actual
    if missing:
        raise ValueError('missing: ' + ', '.join(sorted(missing)))
    if actual != expected:
        raise ValueError('unexpected entries')


def snapshot(root):
    with ExitStack() as stack:
        path = Path(root)
        fd = _folder(stack, path.anchor or '.')
        for part in path.parts[bool(path.anchor):]:
            fd = _folder(stack, part, fd)
        dirs = {'': fd}
        actual = set(os.listdir(fd))
        expected = {'SKILL.md', 'references', 'scripts'}
        inaccessible = False
        for folder in ('references', 'scripts'):
            if folder not in actual:
                continue
            try:
                sub = dirs[folder] = _folder(stack, folder, fd)
                names = os.listdir(sub)
            except OSError:
                inaccessible = True
                continue
            actual.update(folder + '/' + n for n in names)
            expected.update(n for n in FILES if n.startswith(folder + '/'))
        cache = 'scripts/__pycache__'
        _check_names(actual - {cache}, expected)
        if inaccessible:
            raise ValueError('invalid folder')
        if cache in actual:
            _folder(stack, '__pycache__', dirs['scripts'])
        stamps = {key: _stamp(os.fstat(value)) for key, value in dirs.items()}
        hashes = {}
        total = hashlib.sha256()
        for name in sorted(FILES):
            parent, _, leaf = name.rpartition('/')
            hashes[name], stamps[name] = _read(dirs[parent], leaf)
            total.update(name.encode() + b'\0' + hashes[name])
        if any(stamps[k] != _stamp(os.fstat(v)) for k, v in dirs.items()):
            raise ValueError('unstable folder')
        return total.hexdigest(), hashes, stamps


def compare(local, target, base=None, expected=None):
    roots = dict(local=local, target=target)
    if base is not None:
        roots['base'] = base
    copies = {k: snapshot(v) for k, v in roots.items()}
    digests = {k: v[0] for k, v in copies.items()}
    if digests.get('base') != expected:
        raise ValueError('unverified base')
    for key, root in roots.items():
        if snapshot(root) != copies[key]:
            raise ValueError('changed between passes')
    before = copies['base'][1] if base is not None else {}
    rows = {n: classify(before.get(n), copies['local'][1][n], copies['target'][1][n])
            for n in sorted(FILES)}
    return dict(rows=rows, digests=digests, matches=digests['local'] == digests['target'])

def review(report, choices):
    """Record human decisions for this report only; never infer semantic equivalence."""
    pending = {name: ('review', state) for name, state in report['rows'].items()
               if state in ('local', 'conflict', 'different')}
    for name, (action, reason) in choices.items():
        if (name not in pending or action not in ('preserve', 'covered', 'review')
                or not isinstance(reason, str) or not reason.strip()):
            raise ValueError('unsupported decision')
        pending[name] = (action, reason)
    return pending

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('local')
    parser.add_argument('target')
    parser.add_argument('--base')
    parser.add_argument('--expect', help='trusted base package digest, required with --base')
    args = parser.parse_args()
    try:
        report = compare(args.local, args.target, args.base, args.expect)
    except (OSError, ValueError) as error:
        status = str(error) if str(error).startswith('missing: ') else 'invalid snapshot or base pin'
        print(json.dumps(dict(matches=None, status=status)))
        return 2
    report['decisions'] = review(report, {})
    print(json.dumps(report, sort_keys=True, indent=2))
    return 0 if report['matches'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
