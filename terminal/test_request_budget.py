import json,tempfile,unittest
from pathlib import Path
from request_builder import build_request
from api_budget import Budget,BudgetError

class RequestBuilderTests(unittest.TestCase):
    def test_stable_prefix_and_dynamic_suffix(self):
        a,ha=build_request('gpt-6.2-astra','medium',1000,'تعليمات',[{'id':'r1'}],{'type':'object'},{'cutoff':1,'bars':[[1,2,3,4,5]]})
        b,hb=build_request('gpt-6.2-astra','medium',1000,'تعليمات',[{'id':'r1'}],{'type':'object'},{'cutoff':2,'bars':[[6,7,8,9,10]]})
        self.assertEqual(ha,hb);self.assertNotEqual(a,b)
        body=json.loads(a);self.assertNotIn('instructions',body)
        prefix=body['input'][0];self.assertEqual(prefix['role'],'developer')
        self.assertEqual(prefix['content'][0]['prompt_cache_breakpoint']['ttl'],'12h')
        self.assertIn('methodology_rules',prefix['content'][0]['text'])
    def test_compact_encoding_is_deterministic(self):
        a,_=build_request('gpt-6.2-astra','low',1000,'x',[],{}, {'ohlcv_fields':['t','o','h','l','c','v'],'bars':[[1,2,3,4,5,6]]})
        b,_=build_request('gpt-6.2-astra','low',1000,'x',[],{}, {'bars':[[1,2,3,4,5,6]],'ohlcv_fields':['t','o','h','l','c','v']})
        self.assertEqual(a,b)

class BudgetTests(unittest.TestCase):
    def setUp(self):self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.path=Path(self.tmp.name)/'budget.json'
    def test_usage_and_cache_cost_persist(self):
        b=Budget(self.path,'gpt-6.2-astra',3,10000,30000,2.0);b.preflight(1000,1000,'AAPL')
        cost=b.complete({'input_tokens':1200,'output_tokens':100,'input_tokens_details':{'cached_tokens':400,'cache_write_tokens':600,'cache_write_tokens_details':{'ttl_12h_tokens':600}},'output_tokens_details':{'reasoning_tokens':50}},'AAPL')
        self.assertAlmostEqual(cost,(200*8+400*.4+600*20+100*40)/1_000_000)
        restored=Budget(self.path,'gpt-6.2-astra',3,10000,30000,2.0).snapshot()
        self.assertEqual(restored['completed'],1);self.assertEqual(restored['reasoning_tokens'],50);self.assertGreater(restored['cache_hit_rate'],0)
    def test_unspecified_cache_write_ttl_is_priced_as_12h(self):
        b=Budget(self.path,'gpt-6.2-astra',1,10000,10000,2.0);b.preflight(100,100,'SPY')
        cost=b.complete({'input_tokens':600,'output_tokens':0,'input_tokens_details':{'cache_write_tokens':600}},'SPY')
        self.assertAlmostEqual(cost,600*20/1_000_000)
        self.assertEqual(b.snapshot()['cache_write_12h_tokens'],600)
    def test_limits_fail_closed_and_cannot_be_silently_changed(self):
        b=Budget(self.path,'gpt-6.2-astra',1,100,100,0.001)
        with self.assertRaises(BudgetError):b.preflight(101,1000)
        with self.assertRaises(BudgetError):Budget(self.path,'gpt-6.2-astra',2,100,100,0.001)
    def test_preflight_reservation_survives_without_response(self):
        b=Budget(self.path,'gpt-6.2-astra',2,10000,20000,0.01)
        b.preflight(100,120,'AAPL')
        with self.assertRaises(BudgetError):b.preflight(100,120,'MSFT')
        restored=Budget(self.path,'gpt-6.2-astra',2,10000,20000,0.01).snapshot()
        self.assertEqual(restored['attempted'],1);self.assertGreater(restored['authorized_estimated_usd'],0)

if __name__=='__main__':unittest.main()
