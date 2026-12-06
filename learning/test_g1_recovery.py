import json
import pytest
from g1_recovery import recover, gate_summary, MODEL, THINK, CLOSE, END, RECOVERABLE, TRUNCATED
PAYLOAD = '{"tool":"get_ohlcv","args":{"symbol":"SIM_C","frame":5}}'
RAW = MODEL+THINK+'7.12 < 7.13'+CLOSE+MODEL+PAYLOAD+END

def mock_decode(msg, term, symbols):
    obj=json.loads(msg['content'])
    a=obj.get('args',{})
    return (obj,'parsed') if obj.get('tool')=='get_ohlcv' and a.get('symbol') in symbols and type(a.get('frame')) is int and a['frame'] in (5,15) else (None,'invalid')

def run(raw=RAW, term='malformed', n=702, valid=True):
    return recover(raw,term,[1]*n,{'SIM_C'},mock_decode,lambda req:valid)

def test_recovery():
    assert run()==(json.loads(PAYLOAD),'recovered')

@pytest.mark.parametrize('raw,term,n,valid',[(RAW,'stop_sequence',702,True),(RAW,'malformed',4096,True),(RAW[:-1],'malformed',702,True),(RAW+' ','malformed',702,True),(RAW.replace(PAYLOAD,PAYLOAD+PAYLOAD),'malformed',702,True),(RAW.replace('"frame":5','"frame":5,"frame":15'),'malformed',702,True),(RAW.replace('SIM_C','SIM_Z'),'malformed',702,True),(RAW,'malformed',702,False),(MODEL+PAYLOAD+ CLOSE+RAW,'malformed',702,True),(RAW.replace('7.12 < 7.13',MODEL+PAYLOAD),'malformed',702,True)])
def test_reject(raw,term,n,valid):
    assert run(raw,term,n,valid)[0] is None

def rows():
    req=json.loads(PAYLOAD)
    out=[dict(episode=f'mock_{i}',turn=0,parse_status='parsed',request=req,replayed_request=req,replay_status='parsed',strict_validated=True,termination='stop_sequence',sampled_tokens=[1]) for i in range(68)]
    for ep,t in RECOVERABLE|TRUNCATED:
        good=(ep,t) in RECOVERABLE
        out.append(dict(episode=ep,turn=t,parse_status='termination',request=None,replayed_request=req if good else None,replay_status='recovered' if good else 'rejected_output_ceiling',strict_validated=good,termination='malformed',sampled_tokens=[1]*(702 if good else 4096)))
    return out

def test_gate():
    r=gate_summary(rows());assert r['pass_gate'] and r['total_valid_parsed']==71

def test_rejected_attempt_not_false_acceptance():
    rr=rows();r=next(x for x in rr if x['replay_status']=='recovered');r.update(replayed_request=None,replay_status='rejected_invalid_json',strict_validated=False)
    s=gate_summary(rr);assert not s['pass_gate'] and s['new_false_acceptances']==0 and s['recoverable_renderer_failures']==2

def test_false_acceptance():
    rr=rows();r=next(x for x in rr if x['replay_status']=='rejected_output_ceiling');r.update(replayed_request=json.loads(PAYLOAD),replay_status='recovered',strict_validated=True)
    s=gate_summary(rr);assert not s['pass_gate'] and s['new_false_acceptances']==1 and s['truncated_responses_rejected']==1
