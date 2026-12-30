import unittest
from copy import deepcopy
from trigger_protocol import schedule, validate, signs, compare as planned_compare, _contrast as compare
from eval_pairs import digest


class Protocol(unittest.TestCase):
    def test_missing_block(self):
        rows = schedule()
        slots = {(r['task'],r['repeat']) for r in rows}
        self.assertEqual(len(slots), 12)
        results = {k:[(False,True,'other'), (True,True,''), (True,True,'')] for k in slots}
        args = (rows, digest(rows))
        self.assertEqual(planned_compare(results,0,*args)['decision'], 'candidate')
        for k in slots:
            if k[0] == 'engine:Q':
                results[k][0] = (True,True,'')
        self.assertEqual(planned_compare(results,0,*args)['decision'], 'fragile')
        del results[next(iter(slots))]
        out = planned_compare(results, 0, *args)
        self.assertEqual((out['full'],out['planned'],out['decision']), (11,12,'blocked'))

    def test_schedule(self):
        rows = schedule()
        self.assertEqual(len(rows), 36)
        for task in ('engine:Q','reason:L1'):
            block = [r for r in rows if r['task']==task]
            self.assertCountEqual([''.join(r['mode'] for r in block if r['repeat']==i) for i in range(1,7)],
                                  ['ABC','ACB','BAC','BCA','CAB','CBA'])
        validate(rows, digest(rows))
        for i, field, value in [(0,'load','fragment'), (1,'load','wrong'), (1,'session',rows[0]['session']),
                                (0,'model','other'), (2,'limit',0)]:
            edited = deepcopy(rows)
            edited[i][field] = value
            for pin in (digest(rows), digest(edited)):
                with self.assertRaises(ValueError):
                    validate(edited, pin)

    def test_signs(self):
        for events, expected in [('read', (True,False,None,False)),
                                 ('promise', (False,False,None,False)),
                                 ('rule run', (False,True,True,False)),
                                 ('read rule run checked', (True,True,True,True)),
                                 ('rule proof', (False,True,None,True))]:
            self.assertEqual(signs(events.split()), expected)

    def test_thresholds(self):
        good, bad = (True,True,''), (False,True,'other')
        rows = {str(i): [bad, good, good] for i in range(3)}
        self.assertEqual(compare(rows, 1)['decision'], 'tie')
        self.assertEqual(compare(rows, 0)['decision'], 'candidate')
        rows['0'][0] = rows['1'][0] = good
        self.assertEqual(compare(rows, 0)['decision'], 'fragile')
        rows['0'][1] = (False, True, 'miss')
        self.assertEqual(compare(rows, 0)['decision'], 'blocked')
        rows['0'][1] = (False, True, 'alarm')
        rows['1'][0] = bad
        self.assertEqual(compare(rows, 0)['decision'], 'blocked')
        rows['1'][2] = None
        rows['2'] = [(True,False,''), bad, good]
        result = compare(rows, 0)
        self.assertEqual(result['scores'], [1,0,2])
        self.assertEqual(result['missing'], ['1'])
        self.assertEqual(result['decision'], 'blocked')
