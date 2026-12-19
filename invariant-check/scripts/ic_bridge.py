"""One-shot owner command. Transport is the existing approved Desktop tool."""
import json
import os
import re
import sys
from pathlib import Path

import ic_replay as store


def main(args):
    if not 4 <= len(args) <= 37:
        return 2
    op, *scope = args[:4]
    if any(not re.fullmatch(r'[a-z0-9][a-z0-9_.-]{0,62}', s) for s in scope):
        return 2
    root = Path(os.environ.get('HERMES_HOME', ''))
    if not root.is_absolute() or os.environ.get('IC_NO_CACHE') == '1':
        return 3
    try:
        (root / '.invariant-check-client').lstat()
    except FileNotFoundError:
        pass
    else:
        return 3
    if op == 'recall' and len(args) == 4:
        key = b''.join(store._key(*scope)).hex()
        rows = store.recall(*scope)
        print(json.dumps(['ic1', key, rows], separators=(',', ':')))
        return 0
    if op == 'remember' and len(args) >= 6 and args[4] == '--synthetic':
        if any(not re.fullmatch(r'-?(0|[1-9][0-9]{0,9})', x) for x in args[5:]):
            return 2
        status = store.remember(*scope, tuple(map(int, args[5:])), synthetic=True)
        print(status)
        return 0 if status in ('SAVED', 'DUPLICATE') else 3
    return 2


if __name__ == '__main__':
    try:
        sys.exit(main(sys.argv[1:]))
    except (OSError, ValueError):
        sys.exit(3)
