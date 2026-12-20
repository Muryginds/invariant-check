"""Synthetic two-host acceptance. Use a disposable absolute HERMES_HOME.

Without arguments the whole exchange plays in a fresh temporary profile that
HERMES_HOME of the caller never touches, one process per step:
client offline -> owner CLI remember demo-stock craft.max v1 --synthetic 6 9
-> owner -> owner CLI recall -> client online (IC_REPLAY_REPLY).
The scripts of this copy are imported first, so no PYTHONPATH is needed.
Single modes offline, owner and online read HERMES_HOME from the environment
and name the missing step instead of failing on a bare assertion. The owner
profile must be an empty test directory named ic-test-owner before CLI use;
a client profile must hold the empty marker file and nothing else.
"""
import os
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent / 'invariant-check' / 'scripts'
if not SCRIPTS.is_dir():
    raise SystemExit(f'scripts directory of this copy not found: {SCRIPTS}')
sys.path.insert(0, str(SCRIPTS))  # this copy first, whatever PYTHONPATH says
import ic_replay as store

if Path(store.__file__).resolve().parent != SCRIPTS:
    raise SystemExit(f'ic_replay imported from {store.__file__}, expected {SCRIPTS}')

scope = ('demo-stock', 'craft.max', 'v1')
domain = [(a, b) for a in range(16) for b in range(16)]
FILE, MARKER = '.invariant-check-v1.bin', '.invariant-check-client'


def run(cap):
    def ref(pair):
        a, b = pair
        return max(n for n in range(16) if 2*n <= a and 3*n <= b)

    def candidate(pair):
        return min(cap, pair[0]//2, pair[1]//3)

    return store.check([(0, 0), (2, 3)], ref, candidate, scope=scope,
                       valid=lambda v: v in domain, domain=domain)


def profile(root, keep):
    """Refuse anything but the kept files of a disposable profile; delete nothing."""
    if not root.is_absolute() or not root.is_dir() or root.is_symlink():
        raise SystemExit(f'Use an absolute disposable test profile directory, got {root}')
    extra = sorted(p.name for p in root.iterdir() if p.name not in keep)
    if extra:
        raise SystemExit(f'unexpected files in the test profile {root}: {extra}')


def client(online):
    root = Path(os.getenv('HERMES_HOME', ''))
    marker = root / MARKER
    profile(root, {MARKER})
    if not marker.is_file() or marker.is_symlink():
        raise SystemExit('Client test profile must hold the regular marker file ' + MARKER)
    if marker.stat().st_size:
        raise SystemExit('Marker ' + MARKER + ' must be empty')
    hints = [(8, 12), (6, 9)] if online else []
    recalled = store.recall(*scope)
    if recalled != hints:
        step = ('run the owner step first, then pass its CLI recall output in IC_REPLAY_REPLY'
                if online else 'unset IC_REPLAY_REPLY')
        raise SystemExit(f'recalled {recalled}, expected {hints}: {step}')
    assert not store.recall('unrelated', *scope[1:]) and not store.recall(*scope[:2], 'v2')
    cap = 3 if online else 2
    result = run(cap)
    assert result == run(cap) and result['status'] == 'FAIL'
    assert result['phase'] == ('replay' if online else 'full')
    assert result['input'] == (((8, 12),) if online else ((6, 9),))
    assert (result['expected'], result['actual']) == (cap+1, cap)
    print('online' if online else 'offline', result)
    times = []
    for _ in range(51):
        start = time.perf_counter_ns()
        again = run(3)
        times.append((time.perf_counter_ns()-start)/1e6)
        assert again['input'] == ((8, 12),)
    print('cap=3, checks:', again['checks'], 'median ms:', round(statistics.median(times), 4))
    fixed = run(16)
    assert fixed['status'] == 'EXHAUSTIVE' and fixed['count'] == 256
    print('fixed:', fixed)
    assert store.remember(*scope, (6, 9), synthetic=True) == 'UNAVAILABLE'
    assert not (root / FILE).exists()


def owner():
    root = Path(os.getenv('HERMES_HOME', ''))
    cache = root / FILE
    if not root.is_absolute() or root.name != 'ic-test-owner':
        raise SystemExit('Use a disposable owner profile named ic-test-owner')
    profile(root, {FILE})
    if cache.is_symlink():
        raise SystemExit(FILE + ' must be a regular file')
    if store.recall(*scope) != [(6, 9)]:
        raise SystemExit('Owner store must hold exactly (6, 9): run ic_bridge.py remember '
                         + ' '.join(scope) + ' --synthetic 6 9 first')
    replay = run(2)
    assert (replay['phase'], replay['expected'], replay['actual']) == ('replay', 3, 2)
    print('from client:', replay)
    new = run(3)
    assert (new['phase'], new['input'], new['expected'], new['actual']) == ('full', ((8, 12),), 4, 3)
    assert new == run(3)
    print('from owner:', new)
    assert store.remember(*scope, new['input'][0], synthetic=True) == 'SAVED'
    assert store.recall(*scope) == [(8, 12), (6, 9)]
    elapsed = []
    for _ in range(11):
        start = time.perf_counter_ns()
        packet = subprocess.check_output([sys.executable, '-B', str(SCRIPTS / 'ic_bridge.py'),
                                          'recall', *scope], env={'HERMES_HOME': str(root)}, timeout=5)
        elapsed.append((time.perf_counter_ns()-start)/1e6)
        assert store._reply(packet, b''.join(store._key(*scope))) == [(8, 12), (6, 9)]
    print('owner CLI median ms:', round(statistics.median(elapsed), 3), 'bytes with LF:', len(packet))


def exchange():
    """Every step in its own process inside one disposable profile, in the only valid order."""
    bridge, script = str(SCRIPTS / 'ic_bridge.py'), str(Path(__file__).resolve())
    reply = ''
    with tempfile.TemporaryDirectory(prefix='ic-exchange-') as tmp:
        owner_home, client_home = Path(tmp) / 'ic-test-owner', Path(tmp) / 'client'
        for home in (owner_home, client_home):
            home.mkdir(mode=0o700)
        (client_home / MARKER).touch()
        plan = [('client offline', client_home, [script, 'offline']),
                ('owner CLI remember (6, 9)', owner_home, [bridge, 'remember', *scope, '--synthetic', '6', '9']),
                ('owner', owner_home, [script, 'owner']),
                ('owner CLI recall', owner_home, [bridge, 'recall', *scope]),
                ('client online', client_home, [script, 'online'])]
        for label, home, command in plan:
            env = {'HERMES_HOME': str(home), 'IC_NO_CACHE': '0',
                   'IC_REPLAY_REPLY': reply if label == 'client online' else ''}
            out = subprocess.run([sys.executable, '-B', *command], env=env, text=True,
                                 stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=120)
            print(f'{label}: rc={out.returncode}')
            print((out.stdout + out.stderr).rstrip())
            if out.returncode:
                raise SystemExit(f'step failed: {label}')
            if label == 'owner CLI recall':
                reply = out.stdout.strip()
        left = (set(client_home.iterdir()), set(owner_home.iterdir()))
        if left != ({client_home / MARKER}, {owner_home / FILE}):
            raise SystemExit(f'unexpected files left in the test profiles: {left}')
    print('Exchange OK: offline, owner and online steps passed in a disposable profile')


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Run without optimization')
    mode = sys.argv[1] if len(sys.argv) > 1 else 'all'
    if mode == 'all':
        exchange()
    elif mode == 'owner':
        owner()
    elif mode in ('offline', 'online'):
        client(mode == 'online')
    else:
        raise SystemExit('Modes: all (default), offline, owner, online')
