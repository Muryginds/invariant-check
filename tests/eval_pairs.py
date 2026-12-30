"""Offline, synthetic UTF-8 judgments. Pins must come from an independent record."""
import hashlib
import json
from pathlib import Path
import re
import secrets


def digest(value):
    data = json.dumps(value, sort_keys=True, allow_nan=False, separators=(',', ':'))
    return hashlib.sha256(data.encode()).hexdigest()


def parse(text, expected, engine=False):
    pattern = r'^- \*\*([^*\n]*)\*\* ' if engine else r'^## ([^\n]*)\n'
    parts = re.split(pattern, text, flags=re.M)
    ids, questions = parts[1::2], [s.strip() for s in parts[2::2]]
    if (not expected or set(ids) != expected or len(ids) != len(expected)
            or not all(questions) or len(set(questions)) != len(ids)):
        raise ValueError('invalid inventory')
    return dict(zip(ids, questions))


def inventory():
    out = {}
    for name, file, ids, pin in [
        ('reason', 'reasoning-cases', 'L1 L2 C1 C2 F1 F2 V I P U D S1 S2 S3 S4'.split(),
         '46d9d09afe9e913be03756b33377c9fb90ca9118aefe9bbb579f48e12a9247d7'),
        ('engine', 'engine-scenarios', 'QNDUR',
         '5025c87b4d0e6901cfb8cfa390848c2294e87669cf795dae3014346b60b156a8'),
        ('field', 'field-cases', [f'Q{i:02}' for i in range(1, 19)],
         'b925c4641298152afd5dfb3c1f5ac7a433744bd0bf6d8aeb30b7813926d57e8c')]:
        raw = Path(__file__).with_name(file + '.md').read_bytes()
        if hashlib.sha256(raw).hexdigest() != pin:
            raise ValueError('question source changed')
        questions = parse(raw.decode(), set(ids), name == 'engine')
        out.update({name + ':' + k: v for k, v in questions.items()})
    return out


def prepare(route, repeat, answers, plan, plan_pin):
    questions = inventory()
    if (not plan or digest(plan) != plan_pin or len(set(plan)) != len(plan)
            or not set(answers) <= set(plan) <= questions.keys() or not isinstance(route, str)
            or not route.strip() or type(repeat) is not int or repeat < 1):
        raise ValueError('invalid plan')
    packet, pairs = {}, {}
    for task in plan:
        pair = answers.get(task, (b'', b''))
        if len(pair) != 2:
            raise ValueError('pair required')
        pairs[task] = []
        for raw in pair:
            label = secrets.token_hex(16)
            if label in packet or type(raw) is not bytes:
                raise ValueError('invalid sample')
            packet[label] = [task, raw.decode('utf-8')]
            pairs[task].append(label)
    return dict(sorted(packet.items())), dict(route=route, repeat=repeat, pairs=pairs, plan=plan_pin,
                                             questions=digest(questions))


def check_mark(text, mark):
    ok, code, field, lo, hi, quote = mark
    lines = text.splitlines(keepends=True)
    if ((ok is not None and type(ok) is not bool) or type(code) is not str
            or (code != '' if ok else not code.strip()) or field != 'answer'
            or type(lo) is not int or type(hi) is not int or not 1 <= lo <= hi <= len(lines)
            or not isinstance(quote, str) or not quote.strip()
            or ''.join(lines[lo-1:hi]).rstrip('\r\n') != quote):
        raise ValueError('invalid judgment or evidence')
    return ok, code


def count(packet, key, pin, marks, frozen):
    if (digest([packet, key]) != pin or digest(marks) != frozen
            or key['questions'] != digest(inventory()) or not marks.keys() <= packet.keys()):
        raise ValueError('changed evidence')
    result = dict(A=0, B=0, both=0, neither=0, missing={}, new={},
                  planned=len(key['pairs']), scope='reported judgments only')
    for task, labels in key['pairs'].items():
        values = []
        for label in labels:
            sample, text = packet[label]
            if sample != task:
                raise ValueError('cross-task label')
            ok, code = check_mark(text, marks[label]) if label in marks else (None, 'unmarked')
            if ok is None:
                result['missing'][label] = code
            values.append((ok, code))
        (a, old), (b, new) = values
        if a is None or b is None:
            continue
        result[{(True, True): 'both', (False, False): 'neither',
                (True, False): 'A', (False, True): 'B'}[a, b]] += 1
        if not b and new != old:
            result['new'][task] = new
    n = sum(result[k] for k in ('A', 'B', 'both', 'neither'))
    result.update(full=n, rate_B=(result['both'] + result['B']) / n if n else None)
    return result
