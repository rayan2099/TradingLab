"""No-provider tests of the deterministic shadow monitor."""
import unittest
from local_monitor import inspect
def candle(t,o,h,l,c,v=100):
    return dict(t=t,end=t+300000,o=o,h=h,l=l,c=c,v=v)
class MonitorTest(unittest.TestCase):
    def test_cross_and_evidence(self):
        bars=[candle(0,10,10.5,9.5,10),candle(300000,10,12,9.9,11.5)]
        levels=[dict(price=11,kind="trigger",frame=5,bar_end=300000),dict(price=11.2,kind="trigger",frame=5,bar_end=600000)]
        events=inspect("TEST",bars,levels,600000)
        self.assertEqual([x["price"] for x in events if x["kind"]=="close_cross_up"],[11])
    def test_future_rejected(self):
        with self.assertRaises(ValueError):inspect("TEST",[candle(0,1,2,1,2)],[],0)
    def test_pattern_and_volume(self):
        bars=[candle(i*300000,10,11,9,10) for i in range(19)]
        bars.extend([candle(19*300000,11,11.5,9.5,10),candle(20*300000,9.9,12,9.8,11.1,300)])
        kinds={x["kind"] for x in inspect("TEST",bars,[],21*300000)}
        self.assertEqual(kinds,{"bullish_body_engulf","volume_expansion"})
    def test_gap_and_empty(self):
        bars=[candle(0,1,2,1,2),candle(900000,2,3,2,3)]
        self.assertIn("session_gap",[x["kind"] for x in inspect("TEST",bars,[],1200000)])
        self.assertEqual(inspect("TEST",bars[:1],[],300000),[])
        self.assertEqual(inspect("TEST",bars,[],1500000),[])
if __name__=="__main__":unittest.main()
