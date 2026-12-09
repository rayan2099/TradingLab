"""TL-ISSUE-002: the live agent reads the computed observations and can ask for more market, without changing a decision."""
import json, sys, tempfile, unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
from agent import Agent, Platform, ROOT  # noqa: E402
from terminal import load  # noqa: E402

DATA = ROOT / 'market_data/AAPL_5m_20261123_20261125.json'


def run(perception, advances=2):
    rows, sha = load(DATA)
    out = Path(tempfile.mkdtemp()) / 'r'
    a = Agent(Platform(rows, sha, 78), out, (), advances, perception=perception, legacy_perception_ack=None if perception else 'frozen baseline for comparison')
    while not a.done:
        a.step()
    return a


@unittest.skipUnless(DATA.exists(), 'private sample data not present')
class AgentPerception(unittest.TestCase):
    def test_default_constructor_is_unchanged_and_perception_changes_no_decision(self):
        off, on = run(False), run(True)
        self.assertEqual(json.dumps(off.decisions, sort_keys=True), json.dumps(on.decisions, sort_keys=True))
        acts = lambda a: [e['action'] for e in a.events]
        self.assertNotIn('PERCEPTION_OBSERVE', acts(off))
        self.assertNotIn('MARKET_REQUEST', acts(off))
        self.assertIn('PERCEPTION_OBSERVE', acts(on))
        self.assertIn('MARKET_REQUEST', acts(on))

    def test_observe_event_lists_all_sections_and_data_gaps(self):
        e = next(x for x in run(True, 0).events if x['action'] == 'PERCEPTION_OBSERVE')['evidence']
        self.assertEqual({m['name'] for m in e['section_manifest']}, set(e['sections']))
        self.assertTrue(any('1w' in g for g in e['data_gaps']))          # three days of 5m data: no complete week, reported not hidden
        self.assertEqual(e['schema'], 'tradinglab.observations.v1')

    def test_market_request_is_causal_logged_and_exact(self):
        a = run(True, 0)
        n = len(a.events)
        r = a.market('candles', frame=5, n=5)
        self.assertTrue(r['ok'])
        self.assertEqual(r['cutoff_ms'], a.p.cutoff)
        self.assertEqual(len(a.events), n + 1)
        self.assertEqual(a.events[-1]['action'], 'MARKET_REQUEST')
        self.assertFalse(a.market('sma', frame=5)['ok'])                   # period has no default

    def test_http_market_endpoint_answers_and_logs(self):
        import threading, http.client
        from http.server import ThreadingHTTPServer
        from agent import handler
        a = run(True, 0)
        srv = ThreadingHTTPServer(('127.0.0.1', 0), handler(a))
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            n = len(a.events)
            c = http.client.HTTPConnection('127.0.0.1', srv.server_address[1])
            c.request('POST', '/agent/market', body=json.dumps({'op': 'volume', 'frame': 5, 'n': 3}), headers={'Content-Type': 'application/json'})
            r = c.getresponse()
            body = json.loads(r.read())
            self.assertEqual((r.status, body['ok'], body['op']), (200, True, 'volume'))
            self.assertEqual(len(a.events), n + 1)
            c.request('POST', '/agent/market', body=json.dumps({'op': 'sma', 'frame': 5}), headers={'Content-Type': 'application/json'})
            r = c.getresponse(); r.read()
            self.assertEqual(r.status, 200)       # an op error is an answer with ok=false, not a crash
        finally:
            srv.shutdown()


if __name__ == '__main__':
    unittest.main()
