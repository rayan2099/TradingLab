"""G1: offline replay by default. Explicit --run-free only after all gates.
Install beside the frozen learning/tl_l004a*.py files and g1_recovery.py.
No training, no paid model fallback, no changes to historical artifacts.
"""
import argparse
import asyncio
from collections import Counter
from copy import deepcopy
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys

from g1_recovery import recover, gate_summary

MODEL = 'thinkingmachines/Inkling-2-Mini:peft:65536:free'
MAX_TOKENS = 4096
MAX_REQUESTS = 120
SOURCE_NAME = 'TL-L004B-20261206T071459445137'
CLARIFICATION = ('All returned OHLCV bars are completely closed. The end field is the '
                 'bar END timestamp, not its start. Every returned bar with end <= cutoff '
                 'is closed. At cutoff 55 the 5m bar ending at 55 is closed, and the last '
                 'four closed 5m bars end at 40, 45, 50, 55. Do not exclude the bar ending '
                 'at the cutoff. No bar ending after cutoff is available.')


def require(ok, msg):
    if not ok:
        raise RuntimeError(msg)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_text())


def rows(path):
    return [json.loads(s) for s in path.read_text().splitlines() if s.strip()]


def snapshot(root):
    return {str(p.relative_to(root)): digest(p) for p in sorted(root.rglob('*')) if p.is_file()}


def frozen_state(learning, source):
    p = read(source / 'protocol.json')
    hashes = p['code_sha256']
    require(p['seed'] == 640058 and p['max_requests'] == MAX_REQUESTS, 'Unexpected frozen protocol')
    require('tl_l004b.py' in hashes and 'tl_l004a3.py' in hashes, 'Missing frozen code hashes')
    for name, expected in hashes.items():
        require(Path(name).name == name and digest(learning/name) == expected, 'Frozen code mismatch: '+name)
    protected = sorted(set(hashes) | {f.name for f in learning.glob('tl_l004a*.py')} | {'tl_l004b.py'})
    status = subprocess.check_output(['git','status','--porcelain=v1','--',*[str(learning/n) for n in protected]], cwd=learning.parent, text=True)
    require(not status.strip(), 'Protected source git status is not clean: '+status)
    return {'code_sha256': {n:digest(learning/n) for n in protected}, 'git_status':status,
            'original_artifacts_sha256': snapshot(source)}


def controller_valid(env, request):
    try:
        probe = deepcopy(env)
        response = probe.step(deepcopy(request))
        return ('error' not in response and probe.duplicates == env.duplicates
                and (response.get('accepted') is True if request['tool']=='submit_decision'
                     else isinstance(response.get('evidence_id'),str)))
    except (ValueError, TypeError, KeyError, RuntimeError, AssertionError):
        return False


def normalize_term(term):
    return str(getattr(term,'value',term)).lower().split('.')[-1]


def decode_g1(msg, term, tokens, env, decode, visible):
    if not tokens or any(type(t) is not int or t < 0 for t in tokens):
        return None,'rejected_token_record'
    if len(tokens) >= MAX_TOKENS:
        return None,'rejected_output_ceiling'
    req, status = decode(msg, term, set(env.ep['market']))
    if status != 'termination':
        return req, status
    # Only the original renderer's malformed raw-text fallback is eligible.
    if normalize_term(term) != 'malformed':
        return None, status
    return recover(visible(msg), 'malformed', tokens, env.ep['market'], decode,
                   lambda r: controller_valid(env,r), parse_status=status)


def gateway_selftest(episode, Controller, decode, visible):
    """Exercise actual frozen decoder/controller before every offline or live gate."""
    env=Controller(deepcopy(episode))
    symbol=next(iter(episode['market']))
    payload=json.dumps(dict(tool='get_ohlcv',args=dict(symbol=symbol,frame=5)))
    raw='<|message_model|><|content_thinking|>7.12 < 7.13<|end_message|><|message_model|>'+payload+'<|end_message|><|content_model_end_sampling|>'
    expected=json.loads(payload)
    checks=[(raw,'malformed',702,expected,'recovered'),
            (raw,'malformed',4096,None,'rejected_output_ceiling'),
            (raw[:-1],'malformed',702,None,'rejected_envelope'),
            (raw.replace(payload,payload+payload),'malformed',702,None,'rejected_invalid_json'),
            (payload,'stop_sequence',100,expected,'parsed')]
    for text,term,n,req,status in checks:
        actual=decode_g1({'content':text},term,[1]*n,env,decode,visible)
        require(actual==(req,status),'Gateway self-test failed: '+repr(actual))
    require(env.calls==0 and not env.evidence,'Recovery validation mutated controller')
    env.step(expected)
    require(decode_g1({'content':raw},'malformed',[1]*702,env,decode,visible)==(None,'rejected_controller'),'Duplicate recovery accepted')
    print('G1 gateway self-tests passed using frozen decoder and controller.')


def load_fixtures(source):
    episodes = read(source/'fixtures.json')
    require(len(episodes)==12 and sum(bool(e['expected']) for e in episodes)==8, 'Unexpected fixture distribution')
    require(len({e['id'] for e in episodes})==12, 'Duplicate fixture IDs')
    for ep in episodes:
        require(ep['cutoff']==55 and len(ep['market'])==3, 'Unexpected cutoff or market')
        for symbol, frames in ep['market'].items():
            require(set(frames)=={'5','15'}, 'Unexpected frame keys')
            ep['market'][symbol] = {int(k):v for k,v in frames.items()}
            require([b['end'] for b in frames['5']]==list(range(5,56,5)), 'Invalid 5m cutoff')
            require([b['end'] for b in frames['15']]==[15,30,45], 'Invalid 15m cutoff')
    return episodes


def replay(source, episodes, Controller, decode, visible):
    records=rows(source/'actions.jsonl')
    expected=read(source/'report.json')
    require(expected['calls']==73 and expected['episodes']==12 and expected['statuses']=={'parsed':68,'termination':5}, 'Unexpected historical report')
    envs={ep['id']:Controller(deepcopy(ep)) for ep in episodes}
    out=[]
    for r in records:
        env=envs[r['episode']]
        require(env.calls==r['turn'], 'Historical turn ordering mismatch')
        original, status=decode(r['message'],r['termination'],set(env.ep['market']))
        require(status==r['parse_status'] and original==r['request'], 'Original decoder regression')
        req, new_status=decode_g1(r['message'],r['termination'],r['sampled_tokens'],env,decode,visible)
        validated=controller_valid(env,req) if req is not None else False
        # Restore only the recorded trajectory; a recovered request is a
        # counterfactual and must never change later historical controller state.
        response=env.step(original)
        require(response==r['response'], 'Historical controller response mismatch')
        out.append(dict(r,termination=normalize_term(r['termination']),replayed_request=req,
                        replay_status=new_status,strict_validated=validated))
    require(all(env.calls>0 for env in envs.values()),'Missing episode')
    report=gate_summary(out)
    report['regressed']=report['original_parsed']-report['preserved']
    report['inference_requests']=0
    report['spend_usd']=0
    report['failure_details']=[{k:r[k] for k in ('episode','turn','termination','parse_status','replay_status','replayed_request','strict_validated')} | {'output_tokens':len(r['sampled_tokens'])} for r in out if r['parse_status']!='parsed']
    print(json.dumps(report,indent=2),flush=True)
    require(report['pass_gate'],'Phase A gate failed; no inference permitted')
    return report


def append(root,name,row):
    with (root/name).open('a',encoding='utf8') as f:
        f.write(json.dumps(row,ensure_ascii=False)+'\n'); f.flush(); os.fsync(f.fileno())


async def execute(root, episodes, Controller, decode, visible, PROMPT, START, next_history):
    import tinker
    from tinker_cookbook import model_info
    from tinker_cookbook.renderers import get_renderer
    from tinker_cookbook.tokenizer_utils import get_tokenizer
    renderer=get_renderer(model_info.get_recommended_renderer_name(MODEL),get_tokenizer(MODEL))
    # No alternative endpoint, training client, or application-level retries.
    client=await tinker.ServiceClient().create_sampling_client(base_model=MODEL)
    counts=Counter(); results=[]; calls=0
    for ep in episodes:
        env=Controller(deepcopy(ep)); history=[dict(role='user',content=PROMPT+START+'\n'+CLARIFICATION)]
        final=None; first=None; empty=0; invalid=0
        for turn in range(10):
            require(calls<MAX_REQUESTS,'Request ceiling reached')
            append(root,'attempts.jsonl',dict(episode=ep['id'],turn=turn)); calls+=1
            res=await client.sample(prompt=renderer.build_generation_prompt(history),num_samples=1,
                    sampling_params=tinker.SamplingParams(max_tokens=MAX_TOKENS,temperature=0.,stop=renderer.get_stop_sequences()))
            tok=list(res.sequences[0].tokens); msg,term=renderer.parse_response(tok)
            req,status=decode_g1(msg,term,tok,env,decode,visible)
            if first is None:first=status
            counts[status]+=1; empty+=status=='empty'; invalid+=req is None and status!='empty'
            response=env.step(req)
            # Clarification is presentation only; original evidence and judge remain unchanged.
            presented=deepcopy(response)
            if req and req['tool']=='retrieve_knowledge' and 'error' not in response:
                presented['data']['cutoff_semantics']=CLARIFICATION
            append(root,'actions.jsonl',dict(episode=ep['id'],turn=turn,message=msg,termination=str(term),sampled_tokens=tok,parse_status=status,request=req,response=response,presented_response=presented))
            if response.get('final'):final=response;break
            if empty>1 or invalid:break
            next_history(history,req,'parsed' if status=='recovered' else status,presented,env)
        result=dict(episode=ep['id'],expected=ep['expected'],calls=env.calls,first_status=first,empty=empty,other_invalid=invalid,duplicates=env.duplicates,**(final or dict(correct=False,grounded=False,accepted=False)))
        results.append(result);append(root,'results.jsonl',result);print(json.dumps(result),flush=True)
    report=dict(episodes=len(results),calls=calls,statuses=dict(counts),first_turn_success=sum(r['first_status'] in ('parsed','recovered') for r in results),correct_grounded=sum(r['correct'] and r['grounded'] for r in results),candidate_correct=sum(bool(r['expected']) and r['correct'] and r['grounded'] for r in results),no_candidate_correct=sum(not r['expected'] and r['correct'] and r['grounded'] for r in results),false_candidates=sum(r.get('verdict')=='candidate' and not r['correct'] for r in results),duplicates=sum(r['duplicates'] for r in results),empty=sum(r['empty'] for r in results),other_invalid=sum(r['other_invalid'] for r in results),scope='exposed historical development regression, not methodology certification',estimated_inference_usd=0,invoice_verified=False)
    report['strict_pass']=len(results)==report['correct_grounded']==12 and report['empty']==report['other_invalid']==report['duplicates']==report['false_candidates']==0
    report['pass_gate']=report['strict_pass']
    (root/'report.json').write_text(json.dumps(report,indent=2));print(json.dumps(report,indent=2))


def main():
    sys.dont_write_bytecode=True
    ap=argparse.ArgumentParser();ap.add_argument('--run-free',action='store_true');ap.add_argument('--source',type=Path,default=Path.home()/'TradingLab-Training'/'experiments'/SOURCE_NAME);ap.add_argument('--run-dir',type=Path)
    args=ap.parse_args();source=args.source.expanduser().resolve();learning=Path(__file__).resolve().parent
    require(source.name==SOURCE_NAME,'Unexpected source directory')
    require(source.is_dir(),'Original experiment directory inaccessible: '+str(source))
    require(not args.run_free or args.run_dir is not None,'Complete offline preflight first and supply --run-dir')
    state=frozen_state(learning,source)
    from tl_l004a2 import Controller
    from tl_l004a3 import decode,visible
    from tl_l004a4 import PROMPT,START,next_history,offline_tests
    import tl_l004b
    offline_tests();episodes=load_fixtures(source);tl_l004b.verify(episodes)
    gateway_selftest(episodes[0],Controller,decode,visible)
    phase_a=replay(source,episodes,Controller,decode,visible)
    protocol=dict(model=MODEL,max_tokens=MAX_TOKENS,max_requests=MAX_REQUESTS,temperature=0.,clarification=CLARIFICATION,prompt=PROMPT+START+'\n'+CLARIFICATION,source=str(source),frozen_state=state,phase_a=phase_a,runner_hashes={n:digest(learning/n) for n in ('tl_l004b_g1.py','g1_recovery.py')},scope='historical development regression; bundled gateway and prompt clarification')
    require(frozen_state(learning,source)==state,'Frozen artifacts changed during offline checks')
    if not args.run_free:
        require(args.run_dir is None,'Offline preparation creates a fresh run directory')
        root=source.parent/datetime.now(timezone.utc).strftime('TL-L004B-G1-%Y%m%dT%H%M%S%f');root.mkdir(exist_ok=False)
        (root/'fixtures.json').write_bytes((source/'fixtures.json').read_bytes());(root/'protocol.json').write_text(json.dumps(protocol,indent=2))
        (root/'phase_a_replay_report.json').write_text(json.dumps(phase_a,indent=2))
        print('OFFLINE GATE PASSED; zero inference. Output:',root);return
    root=args.run_dir.expanduser().resolve()
    require(root.parent==source.parent and root.name.startswith('TL-L004B-G1-'),'Invalid run directory')
    require(read(root/'protocol.json')==protocol and (root/'fixtures.json').read_bytes()==(source/'fixtures.json').read_bytes(),'Offline preflight mismatch')
    key=os.environ.get('TINKER_API_KEY','').strip()
    require(bool(key) and not any(c.isspace() for c in key),'TINKER_API_KEY missing or malformed (local format check only)')
    require(not any((root/n).exists() for n in ('started.lock','attempts.jsonl','actions.jsonl','results.jsonl','report.json')),'Run already started; do not resume')
    with (root/'started.lock').open('x') as f:f.write('Single execution only\n');f.flush();os.fsync(f.fileno())
    try:asyncio.run(execute(root,episodes,Controller,decode,visible,PROMPT,START,next_history))
    finally:require(frozen_state(learning,source)==state,'Frozen artifacts changed during execution')


if __name__=='__main__':main()
