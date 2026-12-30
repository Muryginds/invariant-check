import unittest
from itertools import product
from copy import deepcopy
import eval_pairs as e


class Pairs(unittest.TestCase):
    def test_absent_task(self):
        plan = ['engine:Q','engine:U']
        packet, key = e.prepare('fixture', 1, {'engine:Q': (b'a', b'b')}, plan, e.digest(plan))
        marks = {k:[True, '', 'answer', 1, 1, v[1]] for k,v in packet.items() if v[1]}
        out = e.count(packet,key,e.digest([packet,key]),marks,e.digest(marks))
        self.assertEqual((out['full'],out['planned'],len(out['missing'])), (1,2,2))
        with self.assertRaises(ValueError):
            e.prepare('fixture', 1, {}, plan[:1], e.digest(plan))

    def test_inventory(self):
        data = e.inventory()
        for name, ids in [('reason', 'L1 L2 C1 C2 F1 F2 V I P U D S1 S2 S3 S4'.split()),
                          ('engine', list('QNDUR')), ('field', [f'Q{i:02}' for i in range(1, 19)])]:
            self.assertCountEqual([k.split(':')[1] for k in data if k.startswith(name + ':')], ids)
        self.assertIn('Новые данные', data['reason:U'])
        self.assertNotEqual(data['reason:U'], data['engine:U'])
        for bad in ['## A\nx\n## A\ny', '## A\nx\n## B\n', '## A\nx\n## C\ny', '## A\nx\n## B\nx']:
            with self.assertRaises(ValueError):
                e.parse(bad, {'A', 'B'})

    def setUp(self):
        self.packet, self.key = e.prepare('fixture', 1, {'engine:U': (b'title\r\nalpha', b'title\r\nbeta')},
                                          ['engine:U'], e.digest(['engine:U']))
        self.pin = e.digest([self.packet, self.key])
        self.marks = {k: [True, '', 'answer', 1, 1, 'title'] for k in self.packet}

    def total(self):
        return e.count(self.packet, self.key, self.pin, self.marks, e.digest(self.marks))

    def test_integrity(self):
        self.assertCountEqual(list(self.packet.values()), [['engine:U', 'title\r\nalpha'], ['engine:U', 'title\r\nbeta']])
        a, b = self.key['pairs']['engine:U']
        self.assertNotIn('fixture', str(self.packet))
        self.assertEqual(self.total()['both'], 1)
        pin = e.digest(self.marks)
        self.marks[a][0] = None
        with self.assertRaises(ValueError):
            e.count(self.packet, self.key, self.pin, self.marks, pin)
        for index, value in [(0, 'na'), (3, 2), (5, 'beta'), (4, True)]:
            old = deepcopy(self.marks)
            self.marks[a][index] = value
            with self.assertRaises(ValueError):
                self.total()
            self.marks = old
        self.key['pairs']['engine:U'].reverse()
        with self.assertRaises(ValueError):
            self.total()
        self.key['pairs']['engine:U'].reverse()
        self.packet[b][1] += '!'
        with self.assertRaises(ValueError):
            self.total()

    def test_table(self):
        for outcomes, expected in zip(product([True, False, None], repeat=2),
                                      'both A ? B neither ? ? ? ?'.split()):
            for i, (k, ok) in enumerate(zip(self.key['pairs']['engine:U'], outcomes)):
                self.marks[k][:2] = [ok, '' if ok else str(i)]
            summary = self.total()
            self.assertEqual([summary[x] for x in ('A','B','both','neither')],
                             [int(x == expected) for x in ('A','B','both','neither')])
            self.assertEqual(bool(summary['missing']), expected == '?')
            self.assertEqual(summary['rate_B'] is None, expected == '?')
            if expected == 'neither':
                self.assertEqual(summary['new'], {'engine:U': '1'})
        self.marks.clear()
        self.assertEqual(len(self.total()['missing']), 2)

    def test_provenance(self):
        original = self.total()
        late = deepcopy(self.marks)
        late[next(iter(late))][5] = 'not a reason'
        self.assertEqual(original, self.total())
        self.assertEqual(original['scope'], 'reported judgments only')
