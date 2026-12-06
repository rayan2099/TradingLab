from copy import deepcopy
import json
import pytest
import tl_l004b_g1 as g
from test_g1_recovery import mock_decode, RAW, PAYLOAD

class Env:
    def __init__(self,ep):
        self.ep=ep;self.calls=0;self.duplicates=0;self.evidence={}
    def step(self,req):
        self.calls+=1
        if req in self.evidence.values():
            self.duplicates+=1;return {'error':'already retrieved'}
        if req is None:return {'error':'invalid request'}
        eid=f'E{self.calls:02}'
        self.evidence[eid]=req
        return {'evidence_id':eid}

def decode(msg,term,symbols):
    if g.normalize_term(term)!='stop_sequence':return None,'termination'
    return mock_decode(msg,term,symbols)

def visible(msg):return msg['content']

def test_actual_wrapper_contract_with_mock_controller():
    g.gateway_selftest({'market':{'SIM_C':{}}},Env,decode,visible)

def test_recovery_is_read_only_and_controller_bound():
    env=Env({'market':{'SIM_C':{}}}); before=deepcopy(env.__dict__)
    assert g.decode_g1({'content':RAW},'malformed',[1]*702,env,decode,visible)==(json.loads(PAYLOAD),'recovered')
    assert env.__dict__==before
    env.step(json.loads(PAYLOAD))
    assert g.decode_g1({'content':RAW},'malformed',[1]*702,env,decode,visible)==(None,'rejected_controller')

@pytest.mark.parametrize('term,n', [('malformed',4096),('stop_sequence',4096),('malformed',4097)])
def test_completion_cap(term,n):
    assert g.decode_g1({'content':RAW},term,[1]*n,Env({'market':{'SIM_C':{}}}),decode,visible)==(None,'rejected_output_ceiling')

def test_fixture_frame_normalization(tmp_path):
    frames={'5':[{'end':i} for i in range(5,56,5)],'15':[{'end':i} for i in (15,30,45)]}
    episodes=[dict(id=str(i),cutoff=55,expected=['SIM_A'] if i<8 else [],market={s:frames for s in ('SIM_A','SIM_B','SIM_C')}) for i in range(12)]
    p=tmp_path/'fixtures.json';p.write_text(json.dumps(episodes));before=p.read_bytes()
    actual=g.load_fixtures(tmp_path)
    assert set(actual[0]['market']['SIM_A'])=={5,15} and p.read_bytes()==before
