import unittest
from datetime import date
from focus_engine import validate, dashboard, plan, priority, workload, level, capacity_forecast

class FocusTests(unittest.TestCase):
    def setUp(self):
        self.today=date(2026,12,1)
        self.task=dict(validate(dict(name='TP',course='DDP1',kind='TP',due='2026-12-03',hours='8',difficulty='5',weight='15')),id=1,done=0)
    def test_workload(self): self.assertAlmostEqual(workload(self.task),8*5/3*1.3)
    def test_completed(self): self.assertEqual(dashboard([dict(self.task,done=1)],self.today)['weeks'][0]['load'],0)
    def test_urgency(self): self.assertGreater(priority(dict(self.task,due='2026-12-01'),self.today),priority(self.task,self.today))
    def test_overdue(self): self.assertEqual(dashboard([dict(self.task,due='2026-11-30')],self.today)['overdue'],1)
    def test_capacity(self):
        data=dashboard([self.task],self.today); sessions,warnings=plan(data['active'],self.today,3)
        self.assertEqual(sum(s['hours'] for s in sessions),6); self.assertTrue(warnings)
    def test_collision(self): self.assertEqual(dashboard([self.task,dict(self.task,id=2)],self.today)['collisions'],[('2026-12-03',2)])
    def test_invalid(self):
        with self.assertRaises(ValueError): validate(dict(self.task,hours='nan'))
    def test_boundaries(self): self.assertEqual([level(x) for x in (0,12,22,34)],['Ringan','Sedang','Berat','Sangat berat'])
    def test_unknown_weight(self): self.assertTrue(0<=priority(dict(self.task,weight=None),self.today)<=100)
    def test_shared_capacity(self):
        data=dashboard([self.task,dict(self.task,id=2)],self.today); sessions,_=plan(data['active'],self.today,3)
        self.assertLessEqual(sum(s['hours'] for s in sessions),6)

    def test_forecast_remaining_days(self):
        weeks=dashboard([self.task],self.today)['weeks']
        result=capacity_forecast(weeks,self.today,1)
        self.assertEqual(result[0]['capacity'],6)
        self.assertEqual(result[0]['percent'],133.3)
        self.assertEqual(result[0]['excess'],2)
        self.assertEqual(result[1]['capacity'],7)
    def test_forecast_empty(self):
        result=capacity_forecast(dashboard([],self.today)['weeks'],self.today,3)
        self.assertEqual(result[0]['percent'],0)
        self.assertFalse(result[0]['over'])
    def test_forecast_invalid(self):
        with self.assertRaises(ValueError): capacity_forecast([],self.today,0)
    def test_priority_label(self):
        t=dict(self.task,due='2026-11-30')
        self.assertEqual(dashboard([t],self.today)['active'][0]['priority_label'],'Terlambat')
