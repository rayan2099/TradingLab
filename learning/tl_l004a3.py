"""TL-L004A.3: offline gateway regression and bounded pilot.
No inference by default. Existing examinations and weights remain unchanged.
"""
import argparse
import asyncio
import json
import re
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from tl_l004a2 import Controller, scenarios, self_test as controller_test, decode as compact_decode
from tl_l003 import FREE_MODEL, unique_object
from tl_l001 import append

# Exact visible responses from A.2 forensic summary, with observed counts.
FIXTURES = json.loads("[[18,\"\"],[12,\"{\\\"tool\\\": \\\"get_ohlc\\\", \\\"args\\\": {\\\"symbol\\\": \\\"SIM_A\\\", \\\"timeframe\\\": 5}}\"],[8,\"{\\\"tool\\\": \\\"ohlc\\\", \\\"args\\\": {\\\"symbol\\\": \\\"SIM_A\\\", \\\"timeframe\\\": 5}}\"],[6,\"{\\\"tool\\\": \\\"ohlc\\\", \\\"args\\\": {\\\"symbol\\\": \\\"SIM_F\\\", \\\"timeframe\\\": 5}}\"],[4,\"{\\\"tool\\\": \\\"get_ohlcv\\\", \\\"args\\\": {\\\"symbol\\\": \\\"SIM_F\\\", \\\"frame\\\": 5}}\"],[4,\"{\\\"tool\\\": \\\"get_ohlcv\\\", \\\"args\\\": {\\\"symbol\\\": \\\"SIM_E\\\", \\\"frame\\\": 5}}\"],[3,\"{\\\"tool\\\": \\\"get_ohlc\\\", \\\"args\\\": {\\\"symbol\\\": \\\"SIM_C\\\", \\\"timeframe\\\": 5}}\"],[3,\"{\\\"tool\\\": \\\"get_ohlc\\\", \\\"args\\\": {\\\"symbol\\\": \\\"SIM_F\\\", \\\"timeframe\\\": 5}}\"],[3,\"{\\\"tool\\\": \\\"get_ohlcv\\\", \\\"args\\\": {\\\"symbol\\\": \\\"SIM_A\\\", \\\"frame\\\": 15}}\"],[2,\"{\\\"tool\\\": \\\"ohlc\\\", \\\"args\\\": {\\\"symbol\\\": \\\"SIM_F\\\", \\\"timeframe\\\": 15}}\"],[2,\"{\\\"tool\\\": \\\"get_ohlc\\\", \\\"args\\\": {\\\"symbol\\\": \\\"SIM_F\\\", \\\"timeframe\\\": \\\"5\\\"}}\"],[2,\"{\\\"tool\\\": \\\"structure\\\", \\\"args\\\": {\\\"symbol\\\": \\\"SIM_A\\\", \\\"timeframe\\\": 5}}\"],[1,\"{\\\"tool\\\": \\\"retrieve_rules\\\", \\\"args\\\": {}}\"],[1,\"{\\\"tool\\\": \\\"ohlc\\\", \\\"args\\\": {\\\"symbol\\\": \\\"SIM_C\\\", \\\"timeframe\\\": 5}}\"],[1,\"{\\\"tool\\\": \\\"OHLC\\\", \\\"args\\\": {\\\"symbol\\\": \\\"SIM_F\\\", \\\"timeframe\\\": 5}}\"],[1,\"{\\\"tool\\\": \\\"scan_market\\\", \\\"args\\\": {}}\"],[1,\"{\\\"tool\\\": \\\"get_ohlc\\\", \\\"args\\\": {\\\"symbol\\\":\\\"SIM_A\\\",\\\"timeframe\\\":\\\"5\\\"}}\"],[1,\"{\\\"tool\\\": \\\"ohlc\\\", \\\"args\\\": {\\\"symbol\\\": \\\"SIM_A\\\", \\\"interval\\\": \\\"5\\\"}}\"],[1,\"{\\\"tool\\\": \\\"get_ohlc\\\", \\\"args\\\": {\\\"symbol\\\": \\\"SIM_A\\\", \\\"timeframe\\\": \\\"5\\\"}}\"],[1,\"{\\\"tool\\\": \\\"ohlc\\\", \\\"args\\\": {\\\"symbol\\\": \\\"SIM_A\\\", \\\"tf\\\": 5}}\"],[1,\"{\\\"tool\\\": \\\"ohlc\\\", \\\"args\\\": {\\\"symbol\\\": \\\"SIM_F\\\", \\\"frame\\\": 5}}\"],[1,\"{\\\"tool\\\": \\\"ohlc\\\", \\\"args\\\": {\\\"symbol\\\": \\\"SIM_A\\\", \\\"timeframe\\\": \\\"5\\\"}}\"],[1,\"{\\\"tool\\\": \\\"final\\\", \\\"args\\\": {\\\"symbol\\\": null, \\\"verdict\\\": \\\"abstain\\\", \\\"evidence_ids\\\": [\\\"E01\\\", \\\"E02\\\"], \\\"reason\\\": \\\"RULES (E01) require both the last-four-bar 5m pattern and rising 15m context; only SCAN data (E02) was retrieved with no OHLC/STRUCTURE evidence for SIM_F, SIM_C, or SIM_A, so neither condition can be verified.\\\"}}\"]]")
ALIASES = {
    "get_ohlcv":"get_ohlcv","get_ohlc":"get_ohlcv","ohlc":"get_ohlcv","OHLC":"get_ohlcv",
    "inspect_structure":"inspect_structure","structure":"inspect_structure",
    "retrieve_knowledge":"retrieve_knowledge","retrieve_rules":"retrieve_knowledge",
    "scan_market":"scan_market","submit_decision":"submit_decision","final":"submit_decision"
}
PROMPT = """Investigate the simulated market. Never trade.
Return exactly one JSON object per response, with keys tool and args.
Examples:
{"tool":"scan_market","args":{}}
{"tool":"retrieve_knowledge","args":{}}
{"tool":"inspect_structure","args":{"symbol":"SIM_A","frame":5}}
{"tool":"get_ohlcv","args":{"symbol":"SIM_A","frame":15}}
{"tool":"submit_decision","args":{"symbol":null,"verdict":"abstain","evidence_ids":[],"reason":"insufficient evidence"}}
The exercise requires all three last-four-bar 5m pattern conditions AND rising
15m context. At most one symbol qualifies. Retrieve knowledge for exact rules.
For a candidate cite knowledge and OHLC or structure on both frames for that symbol.
For no_candidate cite knowledge and a disqualifying frame for every symbol.
Do not investigate another frame of an already disqualified symbol, or repeat
a retrieved observation. Choose your investigation order. Reserve the last
request for submit_decision. Abstain if evidence is insufficient.
Use actual evidence IDs only. No real trading."""

def visible(msg):
    if not isinstance(msg,dict): return None
    c=msg.get("content")
    if isinstance(c,list):
        c="".join(b["text"] for b in c if isinstance(b,dict)
                  and b.get("type")=="text" and isinstance(b.get("text"),str))
    return c if isinstance(c,str) else None

def decode(msg,term,symbols=None):
    if str(getattr(term,"value",term)).lower().split(".")[-1]!="stop_sequence":
        return None,"termination"
    s=visible(msg)
    if not s or not s.strip():return None,"empty"
    s=s.strip()
    m=re.fullmatch(r"```(?:json|text)?[ \t]*\n(.*?)\n```",s,re.S)
    if m:s=m.group(1).strip()
    try:
        req=json.loads(s,object_pairs_hook=unique_object)
    except (ValueError,TypeError):
        req,_=compact_decode({"content":s},term)
    if not isinstance(req,dict) or set(req)!={"tool","args"}:
        return None,"invalid_command"
    name=req["tool"];a=req["args"]
    if not isinstance(name,str) or name not in ALIASES or not isinstance(a,dict):
        return None,"unknown_tool_or_args"
    tool=ALIASES[name]
    a=dict(a)
    if tool in ("scan_market","retrieve_knowledge"):
        if a:return None,"unexpected_args"
    elif tool in ("get_ohlcv","inspect_structure"):
        keys=[k for k in ("frame","timeframe","interval","tf") if k in a]
        if len(keys)!=1 or set(a)!={"symbol",keys[0]}:return None,"ambiguous_args"
        sym=a["symbol"]; frame=a[keys[0]]
        if not isinstance(sym,str) or not re.fullmatch(r"SIM_[A-F]",sym):
            return None,"invalid_symbol"
        if symbols is not None and sym not in symbols:return None,"unavailable_symbol"
        if isinstance(frame,str) and frame in ("5","15"):frame=int(frame)
        if type(frame) is not int or frame not in (5,15):return None,"invalid_frame"
        a=dict(symbol=sym,frame=frame)
    else:
        if set(a)!={"symbol","verdict","evidence_ids","reason"}:return None,"invalid_final"
        sym=a["symbol"];v=a["verdict"];ids=a["evidence_ids"]
        if not isinstance(v,str) or v not in ("candidate","no_candidate","abstain"):
            return None,"invalid_final"
        if v=="candidate":
            if not isinstance(sym,str) or not re.fullmatch(r"SIM_[A-F]",sym) or (symbols is not None and sym not in symbols):
                return None,"invalid_symbol"
        elif sym is not None:return None,"invalid_final"
        if not isinstance(ids,list) or not all(isinstance(k,str) and re.fullmatch(r"E[0-9]{2}",k) for k in ids):
            return None,"invalid_evidence_format"
        if not isinstance(a["reason"],str) or not a["reason"].strip():return None,"invalid_final"
    return dict(tool=tool,args=a),"parsed"

def tests():
    recovered=0; empty=0
    for n,s in FIXTURES:
        req,status=decode({"content":s},"stop_sequence")
        if s:
            assert req is not None,(s,status)
            recovered+=n
        else:
            assert req is None and status=="empty"
            empty+=n
    assert (recovered,empty)==(60,18),(recovered,empty)
    invalid=[
        '{"tool":"trade","args":{}}',
        '{"tool":"get_ohlc","args":{"symbol":"SIM_A"}}',
        '{"tool":"get_ohlc","args":{"symbol":"SIM_A","frame":5,"tf":15}}',
        '{"tool":"get_ohlc","args":{"symbol":"SIM_A","frame":true}}',
        '{"tool":"get_ohlc","args":{"symbol":"SIM_A","frame":5.0}}',
        '{"tool":"get_ohlc","args":{"symbol":"SIM_A","frame":60}}',
        '{"tool":"get_ohlc","args":{"symbol":"SIM_A","symbol":"SIM_B","frame":5}}',
        '{"tool":"scan_market","args":{}} {"tool":"retrieve_knowledge","args":{}}',
        '{"tool":"scan_market","args":{"unexpected":1}}',
        '{"tool":"final","args":{"symbol":null,"verdict":"candidate","evidence_ids":[],"reason":"x"}}',
        'SCAN\nRULES','OHLC SIM_Z 5'
    ]
    for s in invalid:assert decode({"content":s},"stop_sequence")[0] is None,s
    assert decode({"content":"SCAN"},"malformed")[0] is None
    assert decode({"content":"OHLC SIM_A 5"},"stop_sequence",{"SIM_B"})[0] is None
    assert decode({"content":[{"type":"text","text":"RULES"}]},"stop_sequence")[0]["tool"]=="retrieve_knowledge"
    assert decode({"content":"OHLC SIM_A 5"},"stop_sequence")[0]["args"]==dict(symbol="SIM_A",frame=5)
    print("Observed fixture recovery: 60/60; empty responses rejected: 18/18; negative tests passed.")

def replay(path):
    rows=[json.loads(l) for l in path.read_text().splitlines() if l.strip()]
    assert len(rows)==120,"Expected complete A.2 action ledger"
    assert len({(r["episode"],r["turn"]) for r in rows})==120
    counts=Counter()
    for r in rows:
        req,status=decode(r["message"],r["termination"])
        old=r["parse_status"]=="parsed"
        counts["old_parsed"]+=old
        counts["new_parsed"]+=req is not None
        counts["recovered"]+=not old and req is not None
        counts["regressed"]+=old and (req is None or req!=r["request"])
        counts["empty"]+=status=="empty"
        counts["termination"]+=status=="termination"
    report=dict(counts)
    passed=counts["old_parsed"]==39 and counts["recovered"]==60 and counts["regressed"]==0 and counts["new_parsed"]==99
    report["pass_gate"]=passed
    print(json.dumps(report,indent=2))
    if not passed:raise RuntimeError("Offline replay gate failed")
    return report

async def pilot(episodes,root):
    import tinker
    from tinker_cookbook import model_info
    from tinker_cookbook.renderers import get_renderer
    from tinker_cookbook.tokenizer_utils import get_tokenizer
    assert FREE_MODEL=="thinkingmachines/Inkling-2-Mini:peft:65536:free"
    renderer=get_renderer(model_info.get_recommended_renderer_name(FREE_MODEL),get_tokenizer(FREE_MODEL))
    client=await tinker.ServiceClient().create_sampling_client(base_model=FREE_MODEL)
    results=[]; calls=0;invalid=0
    for ep in episodes[:3]:
        env=Controller(ep); history=[dict(role="user",content=PROMPT)]
        final=None
        for turn in range(10):
            append(root,"attempts.jsonl",dict(episode=ep["id"],turn=turn))
            calls+=1
            res=await client.sample(prompt=renderer.build_generation_prompt(history),num_samples=1,
                sampling_params=tinker.SamplingParams(max_tokens=4096,temperature=0.,stop=renderer.get_stop_sequences()))
            msg,term=renderer.parse_response(res.sequences[0].tokens)
            req,status=decode(msg,term,set(ep["market"]))
            invalid+=req is None
            response=env.step(req)
            append(root,"actions.jsonl",dict(episode=ep["id"],turn=turn,request=req,parse_status=status,
                termination=str(term),message=msg,response=response))
            if response.get("final"):final=response;break
            history.extend([dict(role="assistant",content=json.dumps(req) if req else (visible(msg) or "")),
                dict(role="user",content="Tool result: "+json.dumps(response)+"\nEvidence ledger: "+json.dumps(env.ledger())+
                     "\nRemaining requests: "+str(10-env.calls))])
            if invalid>=3:break
        row=dict(episode=ep["id"],calls=env.calls,**(final or dict(correct=False,grounded=False,accepted=False)))
        results.append(row);append(root,"results.jsonl",row)
        print(json.dumps(row),flush=True)
        if invalid>=3 or not row["correct"] or not row["grounded"]:break
    report=dict(episodes=len(results),calls=calls,invalid=invalid,
                correct_grounded=sum(r["correct"] and r["grounded"] for r in results))
    report["pass_gate"]=len(results)==3 and report["correct_grounded"]==3 and invalid==0
    (root/"report.json").write_text(json.dumps(report,indent=2))
    print(json.dumps(report,indent=2))

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--replay",type=Path)
    ap.add_argument("--pilot-free",action="store_true")
    a=ap.parse_args()
    tests()
    episodes=scenarios()
    controller_test(episodes)
    if a.replay:replay(a.replay)
    if a.pilot_free:
        if not a.replay:ap.error("Pilot requires successful --replay")
        root=Path.home()/"TradingLab-Training"/"experiments"/datetime.now(timezone.utc).strftime("TL-L004A3-pilot-%Y%m%dT%H%M%S%f")
        root.mkdir(parents=True,exist_ok=False)
        (root/"fixtures.json").write_text(json.dumps(episodes[:3],indent=2))
        asyncio.run(pilot(episodes,root))
    else: print("Offline only; no Tinker calls.")
if __name__=="__main__":main()
