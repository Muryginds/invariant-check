"""Synthetic two-host acceptance. Use a disposable absolute HERMES_HOME.

Client: offline -> owner CLI remember demo-stock craft.max v1 --synthetic 6 9
Owner: owner -> CLI recall demo-stock craft.max v1 -> client: online (IC_REPLAY_REPLY).
The owner profile must be an empty test directory named ic-test-owner before CLI use.
"""
import os
import statistics
import subprocess
import sys
import time
from pathlib import Path

import ic_replay as store

scope = ('demo-stock', 'craft.max', 'v1')
domain = [(a, b) for a in range(16) for b in range(16)]


def run(cap):
    def ref(pair):
        a, b = pair
        return max(n for n in range(16) if 2*n <= a and 3*n <= b)

    def candidate(pair):
        return min(cap, pair[0]//2, pair[1]//3)

    return store.check([(0, 0), (2, 3)], ref, candidate, scope=scope,
                       valid=lambda v: v in domain, domain=domain)


def main(mode):
    root = Path(os.getenv('HERMES_HOME', ''))
    cache = root / '.invariant-check-v1.bin'
    marker = root / '.invariant-check-client'
    if not __debug__ or not root.is_absolute() or mode not in ('offline', 'online', 'owner'):
        raise SystemExit('Use a test profile and run without optimization')
    if mode == 'owner':
        assert root.name == 'ic-test-owner' and not root.is_symlink()
        assert set(root.iterdir()) == {cache} and not cache.is_symlink()
        assert store.recall(*scope) == [(6, 9)]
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
            packet = subprocess.check_output([sys.executable, '-B', str(Path(store.__file__).with_name('ic_bridge.py')),
                                              'recall', *scope], env={'HERMES_HOME': str(root)}, timeout=5)
            elapsed.append((time.perf_counter_ns()-start)/1e6)
            assert store._reply(packet, b''.join(store._key(*scope))) == [(8, 12), (6, 9)]
        print('owner CLI median ms:', round(statistics.median(elapsed), 3), 'bytes with LF:', len(packet))
        return
    assert marker.is_file() and not cache.exists()
    online = mode == 'online'
    assert store.recall(*scope) == ([(8, 12), (6, 9)] if online else [])
    assert not store.recall('unrelated', *scope[1:]) and not store.recall(*scope[:2], 'v2')
    cap = 3 if online else 2
    result = run(cap)
    assert result == run(cap) and result['status'] == 'FAIL'
    assert result['phase'] == ('replay' if online else 'full')
    assert result['input'] == (((8, 12),) if online else ((6, 9),))
    assert (result['expected'], result['actual']) == (cap+1, cap)
    print(mode, result)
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
    assert not cache.exists()


if __name__ == '__main__':
    main(sys.argv[1])
