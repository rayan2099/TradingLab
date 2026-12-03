"""Synthetic tests for qualification proxies; no expert labels."""
import unittest
from opportunity_qualification import context,evaluate
from pattern_recognition import recognize
STEP=300000
def rows(*values):
    return [dict(t=i*STEP,end=(i+1)*STEP,o=o,h=h,l=l,c=c,v=100) for i,(o,h,l,c) in enumerate(values)]
class QualificationTests(unittest.TestCase):
    def test_pivot_is_not_known_until_right_wing_closes(self):
        a=rows((10,11,9,10),(10,11,8,9),(9,10,7,8),(8,11,8,10),(10,12,9,11))
        self.assertFalse(any(z["price"]==7 for z in context({5:a[:-1]},4*STEP)["zones"]))
        z=next(z for z in context({5:a},5*STEP)["zones"] if z["price"]==7)
        self.assertEqual(z["known_at"],5*STEP)
    def test_future_context_rejected(self):
        a=rows((10,11,9,10),(10,11,8,9))
        with self.assertRaises(ValueError):context({5:a},STEP)
    def test_missing_location_remains_auditable(self):
        a=rows((10,11,9,9.5),(9.5,11,9,10.5))
        res=evaluate("US:TEST",{5:a},recognize(a,2*STEP),2*STEP)
        self.assertEqual(res["status"],"location_unresolved")
        self.assertFalse(res["trade_signal"]);self.assertEqual(res["golden_rule_status"],"unverified")
        self.assertIsNone(res["alternatives"][0]["net_rr_proxy"])
    def test_reference_and_economics(self):
        a=rows((10,12,9.8,10),(10,11,9.5,10),(10,13,8,10),(10,11,9.5,10),(10,11,9.8,10),(10,10.5,8,8.5),(8.5,10.5,8,10))
        result=evaluate("US:TEST",{5:a},recognize(a,7*STEP),7*STEP)
        alt=next(x for x in result["alternatives"] if x["pattern"]["rule_id"]=="pattern.engulf_bull")
        self.assertTrue(alt["location_supported"])
        self.assertEqual(alt["stop_proxy"],8)
        self.assertEqual(alt["target_proxy"]["price"],13)
        self.assertGreater(alt["net_rr_proxy"],1)
        self.assertLess(alt["net_rr_proxy"],1.5)
        self.assertEqual(result["status"],"priority_review")
    def test_bearish_only_and_market_reference(self):
        a=rows((9,11,8,10),(10,11,8,9))
        self.assertIsNone(evaluate("US:TEST",{5:a},recognize(a,2*STEP),2*STEP))
        b=rows((10,11,8,9),(9,11,8,10))
        self.assertIsNone(evaluate("US:SPY",{5:b},recognize(b,2*STEP),2*STEP))
    def test_stale_alert_rejected(self):
        a=rows((10,11,8,9),(9,11,8,10),(10,11,9,10))
        with self.assertRaises(ValueError):evaluate("US:TEST",{5:a},recognize(a[:2],2*STEP),3*STEP)
    def test_volume_threshold_is_proxy(self):
        a=rows(*[(10,11,9,10)]*21)
        a[-1]["v"]=200
        self.assertEqual(context({5:a},21*STEP)["volume_references"][0]["kind"],"relative_volume_proxy")
if __name__=="__main__":unittest.main()
