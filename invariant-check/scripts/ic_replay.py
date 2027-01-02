"""Disposable, local replay hints. Only synthetic integer vectors, never verdicts."""
import hashlib
import os
from pathlib import Path
import stat
import struct
import time
import zlib
from contextlib import contextmanager
try:
    import fcntl
except ImportError:
    fcntl = None

MAGIC = b'IC03'
BODY = struct.Struct('>4s16s16sQQB32i71x')
CRC = struct.Struct('>I')
SIZE = BODY.size + CRC.size
SLOTS, PER_PROJECT, PER_RULE = 128, 16, 2
CAP = SIZE * SLOTS
TTL = 30 * 86400


def _disabled():
    """Any value except an empty string or 0 opts out: a typo must not enable storage."""
    return os.environ.get('IC_NO_CACHE', '') not in ('', '0')


def _key(project, rule, revision):
    if not all(type(v) is str and 0 < len(v) <= 512 and v.strip() and '\0' not in v
               for v in (project, rule, revision)):
        raise ValueError('scope required')
    def digest(s):
        return hashlib.blake2s(s.encode(), digest_size=16).digest()
    return digest(project), digest(rule + '\0' + revision)


def _path(path):
    if path is not None:  # trusted isolated test fixture only
        return Path(path)
    home = os.environ.get('HERMES_HOME', '')
    if not home or not Path(home).is_absolute():
        raise ValueError('profile unavailable')
    root = Path(home)
    try:
        (root / '.invariant-check-client').lstat()
    except FileNotFoundError:
        return root / '.invariant-check-v1.bin'
    raise OSError('client has no local store')


@contextmanager
def _open(path, write):
    if fcntl is None or _disabled() or not hasattr(os, 'O_NOFOLLOW'):
        raise OSError('disabled')
    flags = (os.O_RDWR | os.O_CREAT) if write else os.O_RDONLY
    fd = os.open(_path(path), flags | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
    try:
        fcntl.flock(fd, (fcntl.LOCK_EX if write else fcntl.LOCK_SH) | fcntl.LOCK_NB)
        st = os.fstat(fd)
        if (not stat.S_ISREG(st.st_mode) or st.st_uid != os.getuid() or st.st_nlink != 1
                or st.st_mode & 0o077 or st.st_size > CAP):
            raise OSError('unsafe or malformed file')
        data = os.read(fd, CAP)
        if len(data) != st.st_size or (data and not _ours(data)):
            raise OSError('not a cache')
        yield fd, data
    finally:
        os.close(fd)


def _intact(data, pos):
    return (data.startswith(MAGIC, pos) and pos + SIZE <= len(data)
            and zlib.crc32(data[pos:pos+BODY.size]) == CRC.unpack_from(data, pos+BODY.size)[0])


def _ours(data):
    """One intact record, even an expired one, tells a damaged cache from a foreign file."""
    return data.startswith(MAGIC) or any(_intact(data, i) for i in range(0, len(data), SIZE))


def _records(data, now, prefix=MAGIC):
    start = 0
    while True:
        pos = data.find(prefix, start)
        if pos < 0:
            break
        start = pos + 1
        if pos % SIZE:
            continue
        start = pos + SIZE
        if not _intact(data, pos):  # damaged or torn: the slot is free for the next write
            continue
        _, p, r, ts, seq, n, *values = BODY.unpack_from(data, pos)
        if 0 <= now-ts < TTL and 1 <= n <= 32 and 0 < seq < (1 << 63):
            yield seq, pos, p, r, tuple(values[:n])


def _reply(packet, key):
    import json
    if not packet or len(packet) > 1024:
        return []
    try:
        version, fingerprint, rows = json.loads(packet)
    except (TypeError, ValueError, RecursionError):
        return []
    if (version != 'ic1' or fingerprint != key.hex() or type(rows) is not list
            or len(rows) > PER_RULE or any(type(row) is not list or not 1 <= len(row) <= 32
            or any(type(x) is not int or not -(1<<31) <= x < (1<<31) for x in row) for row in rows)):
        return []
    return [tuple(row) for row in rows]


def recall(project, rule, revision, *, path=None):
    """Two most recent compatible vectors at most. A miss is never a verdict."""
    try:
        p, r = _key(project, rule, revision)
        if path is None and not _disabled():
            home = Path(os.environ.get('HERMES_HOME', ''))
            if home.is_absolute():
                try:
                    (home / '.invariant-check-client').lstat()
                except FileNotFoundError:
                    pass
                else:
                    return _reply(os.environ.get('IC_REPLAY_REPLY', ''), p+r)
        with _open(path, False) as (_, data):
            matches = sorted(_records(data, int(time.time()), MAGIC+p+r), reverse=True)
        return [row[-1] for row in matches[:PER_RULE]]
    except (OSError, ValueError, TypeError, OverflowError):
        return []


def remember(project, rule, revision, case, *, synthetic=False, path=None):
    """Opt in only after reproducing a sanitized failure. Does not extend duplicate TTL."""
    if (synthetic is not True or type(case) is not tuple or not 1 <= len(case) <= 32
            or any(type(x) is not int or not -(1<<31) <= x < (1<<31) for x in case)):
        return 'SKIP'
    try:
        p, r = _key(project, rule, revision)
        with _open(path, True) as (fd, data):
            now = int(time.time())
            live = list(_records(data, now))
            own = [a for a in live if a[2] == p]
            same = [a for a in own if a[3] == r]
            if any(row[-1] == case for row in same):
                return 'DUPLICATE'
            if len(same) >= PER_RULE:
                pos = min(same)[1]
            elif len(own) >= PER_PROJECT:
                pos = min(own)[1]
            elif len(live) >= SLOTS:
                pos = min(live)[1]
            else:
                used = {a[1] for a in live}
                pos = next(i for i in range(0, CAP, SIZE) if i not in used)
            seq = max((a[0] for a in live), default=0)+1
            body = BODY.pack(MAGIC, p, r, now, seq, len(case), *case, *([0]*(32-len(case))))
            os.lseek(fd, pos, os.SEEK_SET)
            return 'SAVED' if os.write(fd, body+CRC.pack(zlib.crc32(body))) == SIZE else 'UNAVAILABLE'
    except (OSError, ValueError, TypeError, OverflowError, struct.error):
        return 'UNAVAILABLE'


def check(cases, reference, candidate, *, scope=None, valid=None, domain=None,
          budget=16, limit=100000, declared_domain=None):
    """One invariant, pure deterministic functions. Replay is extra, never coverage.

    If domain is given it must be the full finite list of valid cases. A scope
    is (project, rule, contract_revision); valid must check current membership.
    declared_domain checks a snapshot before replay; checked counts full only.
    Only remember a counterexample after confirming its replay separately.
    """
    from invariants import grid, probe, _prepare_declared, _axis_key
    if type(budget) is not int or budget < 1:
        raise ValueError('positive integer budget required')
    strict = declared_domain is not None
    if strict:
        if type(limit) is not int or limit < 1:
            raise ValueError('positive integer limit required')
        if domain is None:
            raise ValueError('declared_domain requires domain')
        pools, coverage = _prepare_declared((domain,), (declared_domain,), limit)
        if pools is None:
            return dict(coverage, phase='coverage', checks=0)
        domain = pools[0]
        allowed = {_axis_key(value) for value in domain}

        def members(stream):
            for case in stream:
                if _axis_key(case) not in allowed:
                    raise ValueError('case outside declared_domain')
                yield case

        cases = members(cases)
    checks = 0
    replay_error = None

    def record(result, phase):
        nonlocal checks
        completed = result['count'] + int(result['status'] == 'FAIL')
        checks += completed
        if strict:
            result = dict(result, total=coverage['total'],
                          declared_total=coverage['declared_total'],
                          checked=completed if phase == 'full' else 0)
        return dict(result, phase=phase, checks=checks)

    if scope is not None:
        if type(scope) is not tuple or len(scope) != 3 or not callable(valid):
            raise ValueError('provide scope tuple and a membership predicate')
        eligible = []
        for vector in recall(*scope):
            try:
                if (not strict or _axis_key(vector) in allowed) and valid(vector) is True:
                    eligible.append(vector)
            except Exception:
                continue  # invalid old hints cannot prevent fresh checks
        matches = 0
        for vector in eligible[:PER_RULE]:
            hint = probe([vector], reference, candidate, budget=PER_RULE)
            if hint['status'] == 'FAIL':
                hint['count'] = matches
                out = record(hint, 'replay')
                return dict(out, replay_error=replay_error) if replay_error else out
            if hint['status'] == 'ERROR' and replay_error is None:
                replay_error = {k: hint[k] for k in ('stage', 'reason', 'input') if k in hint}
            matches += hint['count']
        checks += matches
    out = record(probe(cases, reference, candidate, budget=budget), 'probe')
    if domain is None or out['status'] not in ('SAMPLE', 'EMPTY'):
        return dict(out, replay_error=replay_error) if replay_error else out
    out = record(grid([domain], reference, candidate, limit=limit), 'full')
    return dict(out, replay_error=replay_error) if replay_error else out
