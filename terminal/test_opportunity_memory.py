import unittest
from opportunity_memory import plan,update,prioritize,STEP
def bar(end,c):
    return dict(t=end-STEP,end=end,o=c,h=c+0.1,l=c-0.1,c=c,v=100)
def obs():
    return dict(cutoff=STEP,decision="wait",next_condition_ar="إغلاق أعلى المستوى",levels=[dict(kind="trigger",price=11,frame=5,bar_end=STEP)])
class MemoryTests(unittest.TestCase):
    def test_wait_then_cross_and_latch(self):
        m=plan("US:TEST",obs())
        m=update(m,[bar(STEP,10),bar(2*STEP,10.5)],2*STEP)
        self.assertEqual(m["state"],"tracking")
        m=update(m,[bar(2*STEP,10.5),bar(3*STEP,11.5)],3*STEP)
        self.assertEqual(m["state"],"review_due")
        self.assertEqual(update(m,[bar(3*STEP,11.5),bar(4*STEP,11.6)],4*STEP),m)
        self.assertEqual(plan("US:TEST",dict(obs(),cutoff=4*STEP),m)["revision"],2)
    def test_expiry(self):
        m=plan("US:TEST",obs())
        self.assertEqual(update(m,[bar(12*STEP,10),bar(13*STEP,10)],13*STEP)["state"],"expired")
    def test_future_rejected(self):
        with self.assertRaises(ValueError):update(plan("US:TEST",obs()),[bar(3*STEP,12)],2*STEP)
    def test_discovery_cooldown_and_due_priority(self):
        screen={"candidates":[dict(symbol="US:NEW",priority=3,signals=[])]}
        m=plan("US:TEST",obs())
        self.assertEqual(prioritize(screen,{"US:TEST":m},{},2*STEP,STEP),[])
        self.assertEqual(prioritize(screen,{"US:TEST":m},{},4*STEP,STEP)[0]["symbol"],"US:NEW")
        m=update(m,[bar(STEP,10),bar(2*STEP,12)],2*STEP)
        self.assertEqual(prioritize(screen,{"US:TEST":m},{},2*STEP,STEP)[0]["symbol"],"US:TEST")
if __name__=="__main__":unittest.main()
