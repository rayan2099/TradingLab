"""Execute exactly the prepared B.2 historical development fixture.
Offline by default. Explicit free-model opt-in; never a blind certification.
"""
import argparse
import asyncio
import hashlib
import json
from pathlib import Path
from tl_l004b2 import select
from tl_l004b import read_csv,verify
from tl_l004a4 import offline_tests,PROMPT,START
from tl_l004a_final import examine
from tl_l003 import FREE_MODEL

def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def validate(root):
    p=json.loads((root/"protocol.json").read_text())
    assert p["scope"]=="development only; independence and source timestamp convention unverified"
    assert p["seed"]==640059
    assert p["timestamp_assumption"]=="original t is bar start; add five minutes"
    source=Path.home()/"TradingLab_Data/alpaca_sip"
    assert Path(p["source"]).resolve()==source.resolve()
    actual={str(f.relative_to(source)):sha(f) for f in sorted(source.glob("*/5m.json"))}
    assert len(actual)==22 and actual==p["source_sha256"],"Original source mismatch"
    names=("tl_l004b2.py","tl_l004b.py","tl_l004a.py","tl_l004a2.py","tl_l004a3.py","tl_l004a4.py","tl_l004a_final.py","tl_l003.py","tl_l001.py")
    assert {n:sha(Path(__file__).parent/n) for n in names}==p["code_sha256"],"Frozen code mismatch"
    data=root/"full_session.csv"
    assert sha(data)==p["input_sha256"],"Normalized data mismatch"
    cases,mapping,counts=select(read_csv(data))
    assert counts==p["selection"]
    assert json.dumps(cases,indent=2)==(root/"fixtures.json").read_text(),"Fixture mismatch"
    assert json.dumps(mapping,indent=2)==(root/"source_mapping.json").read_text(),"Mapping mismatch"
    assert len({s["date"] for s in mapping})==12
    verify(cases)
    assert FREE_MODEL=="thinkingmachines/Inkling-2-Mini:peft:65536:free"
    offline_tests()
    print("B.2 source, frozen code, selection and evidence checks passed.",flush=True)
    return cases

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--run-dir",required=True,type=Path)
    ap.add_argument("--run-free",action="store_true")
    a=ap.parse_args()
    root=a.run_dir.expanduser().resolve()
    assert root.parent==(Path.home()/"TradingLab-Training/experiments").resolve()
    assert root.name.startswith("TL-L004B2-")
    cases=validate(root)
    if not a.run_free:
        print("Offline only; no inference.");return
    # Never resume or overwrite a partially executed examination.
    for name in ("started.lock","actions.jsonl","attempts.jsonl","results.jsonl","report.json","execution_protocol.json"):
        assert not (root/name).exists(),"Already started; do not rerun"
    with (root/"started.lock").open("x") as f:f.write("Single historical development examination.\n")
    protocol=dict(scope="historical development transfer, not blind certification or course mastery",
        model=FREE_MODEL,prompt=PROMPT+START,max_requests=120,max_requests_per_episode=10,
        max_tokens=4096,temperature=0,max_empty_recoveries_per_episode=1,
        preparation_sha256=sha(root/"protocol.json"),fixtures_sha256=sha(root/"fixtures.json"),
        runner_sha256=sha(Path(__file__)),strict_required=12,recovery_required=12)
    (root/"execution_protocol.json").write_text(json.dumps(protocol,indent=2))
    print("HISTORICAL DEVELOPMENT ONLY; timestamp provenance unverified. No trading.",flush=True)
    asyncio.run(examine(root,cases))
    report=json.loads((root/"report.json").read_text())
    report["scope"]=protocol["scope"]
    report["provenance_verified"]=False
    report["methodology_certified"]=False
    report["development_pass"]=bool(report["recovery_pass"] and report["false_candidates"]==0 and report["calls"]<=120)
    (root/"report.json").write_text(json.dumps(report,indent=2))
    print("FINAL HISTORICAL DEVELOPMENT REPORT",flush=True)
    print(json.dumps(report,indent=2),flush=True)

if __name__=="__main__":main()
