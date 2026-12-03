"""Structural recognition regression tests; all candles synthetic."""
import unittest
from pattern_recognition import recognize
STEP=300000
def bars(*rows):
    return [dict(t=i*STEP,end=(i+1)*STEP,o=o,h=h,l=l,c=c,v=100) for i,(o,h,l,c) in enumerate(rows)]
def hits(rows,rule):
    return [x for x in recognize(rows,rows[-1]["end"]) if x["rule_id"]==rule]
class RecognitionTests(unittest.TestCase):
    def test_engulf_body_and_full(self):
        a=bars((10,10.5,8.5,9),(9,10.2,8.8,10.1))
        self.assertEqual(hits(a,"pattern.engulf_bull")[0]["kind"],"body")
        a[1].update(h=10.6,l=8.4)
        self.assertEqual(hits(a,"pattern.engulf_bull")[0]["kind"],"full_range")
    def test_bear_and_failure_strict(self):
        a=bars((9,10.2,8.9,10),(10,10.4,8.8,9),(9,10.4,8.9,10.4),(10.4,10.6,10.3,10.5))
        self.assertTrue(hits(a[:2],"pattern.engulf_bear"))
        self.assertFalse(hits(a[:3],"pattern.failed_bear"))
        self.assertTrue(hits(a,"pattern.failed_bear"))
    def test_false_break(self):
        a=bars((10,11,9,10),(10,10.5,8,9),(9,11,8.5,10.8))
        h=hits(a,"pattern.false_break");self.assertTrue(h);self.assertEqual(h[0]["stop_reference"],8)
        a.append(dict(t=3*STEP,end=4*STEP,o=10.8,h=11.5,l=10.5,c=11.2,v=100))
        self.assertFalse(any(x["reference_price"]==10.5 for x in hits(a,"pattern.false_break")))
    def test_inside_requires_close(self):
        a=bars((10,12,8,11),(10,11,9,10),(10,12.5,9,12))
        self.assertFalse(hits(a,"pattern.inside"))
        a[-1]["c"]=12.1
        self.assertTrue(hits(a,"pattern.inside"))
    def test_fakey_requires_child(self):
        a=bars((10,12,8,11),(10,11,9,10),(10,11,7,9),(9,13,8,12.5))
        self.assertTrue(hits(a,"pattern.fakey"))
        a=bars((10,12,8,11),(10,11,7,9),(9,13,8,12.5))
        self.assertFalse(hits(a,"pattern.fakey"))
    def test_no_future_no_gap(self):
        a=bars((10,11,9,9.5),(9.5,11.5,9,11))
        with self.assertRaises(ValueError):recognize(a,STEP)
        a[1]["t"]+=STEP;a[1]["end"]+=STEP
        self.assertEqual(recognize(a,a[-1]["end"]),[])
    def test_no_trade_signal(self):
        a=bars((10,11,9,9.5),(9.5,11.5,9,11))
        for h in recognize(a,a[-1]["end"]):
            self.assertFalse(h["trade_signal"]);self.assertFalse(h["methodology_verified"])
if __name__=="__main__":unittest.main()
