import sqlite3
import unittest
from copy import deepcopy
from bench_report import report, freeze
from eval_pairs import digest


class Bench(unittest.TestCase):
    def test_two_defects_are_not_a_pair(self):
        self.plan['tasks']['y'][2] = 'defect'
        for r in self.rows:
            r['plan'] = digest(self.plan)
            if r['mode']=='A':
                r.update(correct=False,error='miss')
        self.assertEqual(self.summary()['AB']['decision'], 'blocked')

    def setUp(self):
        self.plan = dict(route='offline', rubric=digest('v1'), version=digest('fixture'), repeat=1,
                         tasks={k: [digest(k), 'ABC' if k != 'y' else 'CBA', kind, 'pair' if k != 'z' else None]
                                for k, kind in zip('xyz', ['defect','control','defect'])})
        self.rows = []
        for k in 'xyz':
            for m in 'ABC':
                self.rows.append(dict(task=k, mode=m, plan=digest(self.plan), correct=True,
                                      evidence=True, error='', reason='', dispute='',
                                      usage=dict(input=4, output=2, cache=1, included=True,
                                                 run_ms=3, wait_ms=1, judge_tokens=2, engine_ms=0)))

    def summary(self):
        return report(self.plan, self.rows, freeze(self.plan, self.rows))

    def test_loss(self):
        self.rows[0].update(correct=False, error='miss')
        self.rows[7].update(correct=False, error='miss')
        self.assertEqual(self.summary()['AB']['scores'], [2,2,3])
        self.assertEqual(self.summary()['AB']['risks'], {'z':'miss'})
        self.rows[3].update(reason='timeout', correct=None, evidence=None)
        result = self.summary()
        self.assertEqual(result['AB']['decision'], 'blocked')
        self.assertEqual(result['missing'], {'yA':'timeout'})
        self.assertEqual(result['incomplete_pairs'], ['pair'])
        self.assertEqual(result['usage']['run_ms'], 27)
        self.assertIsNone(result['rates']['B']['alarm'])
        self.rows = self.rows[:6]
        self.assertEqual(self.summary()['AB']['missing'], ['y','z'])

    def test_usage(self):
        self.assertEqual(self.summary()['usage']['input'], 36)
        self.rows[0]['usage']['included'] = False
        self.assertEqual(self.summary()['usage']['input'], 37)
        self.rows[0]['usage'] = {}
        self.assertIsNone(self.summary()['usage']['input'])
        self.assertEqual(self.summary()['known']['input'], 32)
        for name in ('route','rubric'):
            old = self.plan[name]
            self.plan[name] = 'other'
            with self.assertRaises(ValueError):
                self.summary()
            self.plan[name] = old

    def test_sql(self):
        self.rows[0].update(correct=False, error='miss')
        self.rows[2]['evidence'] = False
        self.rows[4].update(correct=False, error='alarm')
        self.rows[7].update(reason='no mark', correct=None, evidence=None)
        pin = freeze(self.plan, self.rows)
        baseline = self.summary()
        db = sqlite3.connect(':memory:')
        try:
            db.execute('create table t(k,m,c,e)')
            db.execute('create table conditions(k,kind)')
            db.executemany('insert into conditions values(?,?)', [('x','miss'),('y','alarm'),('z','miss')])
            db.executemany('insert into t values(?,?,?,?)', [(r['task'],r['mode'],r['correct'],r['evidence']) for r in self.rows])
            for mode, ok, n in db.execute('select m,sum(c*e),count(*) from t where k in '
                                          '(select k from t group by k having count(c*e)=3) group by m'):
                self.assertEqual((ok,n), (baseline['AB']['scores']['ABC'.index(mode)], baseline['AB']['full']))
            rates = list(db.execute('select m,kind,sum(1-c),count(*) from t join conditions using(k) '
                                    'where k in (select k from t group by k having count(c*e)=3) group by m,kind'))
            self.assertEqual(len(rates), 6)
            for mode,kind,errors,n in rates:
                self.assertEqual((errors,n), baseline['rates'][mode][kind])
        finally:
            db.close()
        self.rows.reverse()
        self.assertEqual(report(self.plan,self.rows,pin), baseline)
        self.rows.append(self.rows[0])
        with self.assertRaises(ValueError):
            self.summary()

    def test_dispute(self):
        for i in [0,3]:
            self.rows[i].update(evidence=False, dispute='title')
        before = deepcopy(self.rows)
        result = self.summary()
        self.assertEqual(result['AB']['decision'], 'candidate')
        self.assertEqual(result['alternative']['AB']['decision'], 'tie')
        self.assertEqual(self.rows, before)
        self.rows[0]['evidence'] = True
        self.assertEqual(self.summary()['AB']['decision'], 'fragile')
    def test_strict_controls(self):
        self.rows[0].update(correct=False,error='alarm')
        with self.assertRaises(ValueError):
            self.summary()
        self.rows[0].update(correct=True,error='')
        self.plan['tasks']['x'][3] = 'orphan'
        for r in self.rows:
            r['plan'] = digest(self.plan)
        self.assertEqual(self.summary()['alternative']['AB']['decision'], 'blocked')
