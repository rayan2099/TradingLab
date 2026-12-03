"""Persistent conservative API budget ledger. Estimates are not billed-cost claims."""
import json,os,time
from pathlib import Path

PRICES={'gpt-6.2-astra':{'input':8.0,'cached':0.40,'write_30m':10.0,'write_12h':20.0,'output':40.0}}
class BudgetError(ValueError):pass
class Budget:
    def __init__(self,path,model,max_calls,max_request_bytes,max_total_bytes,max_usd,prices=None):
        self.path=Path(path);self.model=model;self.max_calls=max_calls;self.max_request_bytes=max_request_bytes
        self.max_total_bytes=max_total_bytes;self.max_usd=max_usd;self.prices=(prices or PRICES).get(model)
        if not self.prices:raise BudgetError('verified pricing is not configured for this model')
        if self.path.exists():
            self.state=json.loads(self.path.read_text())
            expected={'model':model,'max_calls':max_calls,'max_request_bytes':max_request_bytes,'max_total_bytes':max_total_bytes,'max_usd':max_usd}
            if any(self.state.get(k)!=v for k,v in expected.items()):raise BudgetError('budget authorization differs from persisted ledger')
            self.state.setdefault('authorized_estimated_usd',self.state.get('estimated_usd',0.0))
        else:
            self.state=dict(version=1,model=model,max_calls=max_calls,max_request_bytes=max_request_bytes,
                max_total_bytes=max_total_bytes,max_usd=max_usd,attempted=0,completed=0,request_bytes=0,
                input_tokens=0,output_tokens=0,reasoning_tokens=0,cached_tokens=0,cache_write_tokens=0,
                cache_write_30m_tokens=0,cache_write_12h_tokens=0,estimated_usd=0.0,authorized_estimated_usd=0.0,actual_billed_usd=None,
                started_at=time.time(),stop_reason=None,by_opportunity={});self._save()
    def _save(self):
        tmp=self.path.with_suffix(self.path.suffix+'.tmp');self.path.parent.mkdir(parents=True,exist_ok=True)
        with tmp.open('w') as f:json.dump(self.state,f,sort_keys=True);f.flush();os.fsync(f.fileno())
        os.replace(tmp,self.path)
    def preflight(self,request_bytes,max_output_tokens,opportunity='market-scan'):
        # UTF-8 bytes/2 is deliberately conservative for mixed Arabic/JSON input.
        estimated_input=(request_bytes+1)//2
        estimated=(estimated_input*self.prices['input']+max_output_tokens*self.prices['output'])/1_000_000
        if request_bytes>self.max_request_bytes:reason='request_size'
        elif self.state['request_bytes']+request_bytes>self.max_total_bytes:reason='request_bytes'
        elif self.state['attempted']>=self.max_calls:reason='call_limit'
        elif self.state['authorized_estimated_usd']+estimated>self.max_usd:reason='spend_limit'
        else:
            self.state['attempted']+=1;self.state['request_bytes']+=request_bytes
            self.state['authorized_estimated_usd']+=estimated
            self.state['by_opportunity'].setdefault(opportunity,{'attempted':0,'completed':0,'estimated_usd':0.0})['attempted']+=1
            self._save();return estimated
        self.state['stop_reason']=reason;self._save();raise BudgetError(reason)
    def complete(self,usage,opportunity='market-scan'):
        inp=usage.get('input_tokens',0);out=usage.get('output_tokens',0);ind=usage.get('input_tokens_details') or {};oud=usage.get('output_tokens_details') or {}
        cached=ind.get('cached_tokens',0);written=ind.get('cache_write_tokens',0);wd=ind.get('cache_write_tokens_details') or {}
        w30=wd.get('ttl_30m_tokens',0);w12=wd.get('ttl_12h_tokens',0)
        # The request builder uses a 12h stable-prefix policy. If usage omits
        # the TTL split, price the write at that higher authorized rate.
        if written and not (w30 or w12):w12=written
        ordinary=max(0,inp-cached-written)
        cost=(ordinary*self.prices['input']+cached*self.prices['cached']+w30*self.prices['write_30m']+
              w12*self.prices['write_12h']+out*self.prices['output'])/1_000_000
        for k,v in [('input_tokens',inp),('output_tokens',out),('reasoning_tokens',oud.get('reasoning_tokens',0)),
                    ('cached_tokens',cached),('cache_write_tokens',written),('cache_write_30m_tokens',w30),('cache_write_12h_tokens',w12)]:self.state[k]+=v
        self.state['completed']+=1;self.state['estimated_usd']+=cost
        item=self.state['by_opportunity'].setdefault(opportunity,{'attempted':0,'completed':0,'estimated_usd':0.0});item['completed']+=1;item['estimated_usd']+=cost
        self._save();return cost
    def snapshot(self):
        s=dict(self.state);s['remaining_calls']=self.max_calls-s['attempted'];s['remaining_estimated_usd']=max(0,self.max_usd-s['authorized_estimated_usd'])
        elapsed=max(1,(time.time()-s['started_at'])/3600);s['estimated_usd_per_hour']=s['estimated_usd']/elapsed
        s['cache_hit_rate']=s['cached_tokens']/s['input_tokens'] if s['input_tokens'] else 0.0
        return s

