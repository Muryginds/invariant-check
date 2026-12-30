"""One reviewed synthetic case, not a general-purpose serializer or test generator."""
from fractions import Fraction
import json
import os
import stat
from tempfile import NamedTemporaryFile


# Schema 1: [integer, boolean, [numerator, denominator]]. The entire canonical
# record is the allowlist. No arbitrary strings, callables or extra data fields.
FIXTURE = json.dumps({
    'schema': 1, 'rule': 'signed-floor', 'version': 'truncating-v1',
    'status': 'FAIL', 'property': 'result <= total < result + 1',
    'failure': 'NEGATIVE_ROUNDED_UP',
    'original': [7, True, [-1, 3]], 'reduced': [1, True, [-1, 3]],
}, sort_keys=True, separators=(',', ':')).encode('ascii')


def load(raw, *, valid):
    if type(raw) is not bytes or raw != FIXTURE:
        raise ValueError('not the approved synthetic fixture')
    record = json.loads(raw)
    inputs = []
    for key in ('original', 'reduced'):
        count, enabled, rate = record[key]
        args = count, enabled, Fraction(*rate)
        if valid(args) is not True:
            raise ValueError('outside the target domain')
        inputs.append(args)
    return tuple(inputs)


def export(raw, *, valid, observe):
    """Return draft data only. Callbacks belong to the trusted regression test."""
    for args in load(raw, valid=valid):
        if observe(args) != 'NEGATIVE_ROUNDED_UP':
            raise ValueError('failure not reproduced')
    return raw


def save(root, raw, *, valid, observe):
    """Explicit opt-in, trusted private scratch directory on a hard-link filesystem."""
    draft = export(raw, valid=valid, observe=observe)
    target = root / 'signed-floor-v1.json'
    with NamedTemporaryFile(dir=root, delete=False) as stream:
        try:
            stream.write(draft)
            stream.flush()
            os.fsync(stream.fileno())
            stream.close()
            try:
                os.link(stream.name, target)
            except FileExistsError:
                info = target.lstat()
                if (stat.S_ISREG(info.st_mode) and info.st_size == len(draft)
                        and target.read_bytes() == draft):
                    return False
                raise
            return True
        finally:
            os.unlink(stream.name)
