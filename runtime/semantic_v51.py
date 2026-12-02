"""Bounded, read-only model investigation. Model claims never authorize orders."""
import json, os
from pathlib import Path
from urllib.request import Request, build_opener
from alpaca_v4 import NoRedirect
from agent import digest
from qualification_v5 import evaluate

FRAMES=(5,15,60,1440,10080)
GATES=('zone','obstruction','volume','entry')
RULES=json.loads(Path(__file__).with_name('COURSE_RULE_REGISTRY_V08.json').read_text())['rules']
IDS={r['id'] for r in RULES}
SYSTEM='''You are a research investigator applying the supplied normalized Arabic course registry, not a broker. Treat registry as unvalidated interpretation. Use only supplied closed evidence. Do not invent volume thresholds or treat IEX as consolidated. Search for contrary evidence. Output JSON only. Either {"action":"inspect","frame":15} to request last closed candles on an allowed timeframe, or {"action":"conclude","gates":{"zone":{"state":"UNKNOWN","rules":["zone.buyer"],"evidence":["initial"],"reason":"..."},"obstruction":...,"volume":...,"entry":...}}. All four gates required. States SUPPORTED, REJECTED, UNKNOWN are your hypotheses only. Cite applicable rule IDs and evidence IDs for every gate, explain what is missing. No orders. When final round, conclude. Never assume inside/fakey direction without evidence.'''
class DeepSeek:
    def __init__(self,limit=12):
        self.key=os.environ.get('DEEPSEEK_API_KEY'); self.limit=limit; self.calls=0; self.usage=[]
        if not self.key: raise ValueError('DEEPSEEK_API_KEY missing')
    def __call__(self,payload):
        if self.calls>=self.limit: raise ValueError('call budget exhausted')
        body=json.dumps({'model':'deepseek-flash','thinking':{'type':'disabled'},'max_tokens':1600,'response_format':{'type':'json_object'},'messages':[{'role':'system','content':SYSTEM},{'role':'user','content':json.dumps(payload,ensure_ascii=False)}]},ensure_ascii=False).encode()
        if len(body)>100000:raise ValueError('request size exceeds budget')
        self.calls+=1
        req=Request('https://api.deepseek.com/chat/completions',data=body,headers={'Authorization':'Bearer '+self.key,'Content-Type':'application/json'},method='POST')
        with build_opener(NoRedirect()).open(req,timeout=60) as r: response=json.load(r)
        self.usage.append(response.get('usage',{})); c=response['choices'][0]
        if c['finish_reason']!='stop':raise ValueError('incomplete model response')
        return json.loads(c['message']['content'])

def validate(answer,evidence):
    if not isinstance(answer,dict) or set(answer)!={'action','gates'} or answer['action']!='conclude':raise ValueError('invalid conclusion')
    g=answer['gates']
    if not isinstance(g,dict) or set(g)!=set(GATES):raise ValueError('missing gates')
    for name,item in g.items():
        if not isinstance(item,dict) or set(item)!={'state','rules','evidence','reason'}:raise ValueError('invalid gate')
        if item['state'] not in ('SUPPORTED','REJECTED','UNKNOWN'):raise ValueError('invalid state')
        for key,allowed in [('rules',IDS),('evidence',set(evidence))]:
            refs=item[key]
            if not isinstance(refs,list) or not refs or any(not isinstance(x,str) or x not in allowed for x in refs):raise ValueError('unrecognized reference')
        if not isinstance(item['reason'],str) or not item['reason'].strip() or len(item['reason'])>3000:raise ValueError('invalid rationale')
    return g

def investigate(p,c,ask):
    if not c:return {'status':'no_candidate','approved_for_trading':False}
    initial=evaluate(p,c); evidence={'initial':initial}; trace=[]
    # Full registry supplied, not model-generated rules. Only visible closed candles can be requested.
    try:
        for i in range(3):
            payload={'symbol':p.symbol,'rules':RULES,'candidate':c,'cutoff':p.cutoff,'source':p.source(c['frame']),'evidence':evidence,'final_round':i==2}
            ans=ask(payload);trace.append(ans)
            if isinstance(ans,dict) and ans.get('action')=='inspect':
                if i==2 or set(ans)!={'action','frame'} or type(ans['frame']) is not int or ans['frame'] not in FRAMES:raise ValueError('invalid inspection')
                f=ans['frame']; key='frame_'+str(f)
                if key in evidence:raise ValueError('repeated inspection')
                bars=p.read_frame(f)[-40:]
                if any(b['end']>p.cutoff for b in bars):raise ValueError('future candle')
                evidence[key]={'frame':f,'bars':bars,'source':p.source(f)}
            else:
                gates=validate(ans,evidence)
                return {'status':'proposal','candidate':c,'cutoff':p.cutoff,'evidence':evidence,'trace':trace,'proposal':gates,'reference_validation':'passed','semantic_validation':'pending_independent_review','approved_for_trading':False}
        raise ValueError('no conclusion')
    except Exception as e:
        return {'status':'failed_closed','candidate':c,'cutoff':p.cutoff,'evidence':evidence,'trace':trace,'error':type(e).__name__,'approved_for_trading':False}
