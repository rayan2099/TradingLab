"""How many unused development symbols can feed each selection bin of the proposed fresh set (D-123).

  python scripts/fresh_set_availability.py
Counts symbols only. Selects no case, prints no symbol, computes no outcome. Pools overlap.
"""
from __future__ import annotations

import bisect
import hashlib
import json
import sys
import tempfile
from collections import defaultdict
from datetime import datetime
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
for p in (REPO, REPO / "scripts", REPO / "runtime", REPO / "practice", REPO / "terminal"):
    sys.path.insert(0, str(p))

import historical_dataset as hd  # noqa: E402
from core.deterministic_engine import evaluate_v1_setup, scan_bullish_fakey_at  # noqa: E402
from core.historical_investigation import decorate  # noqa: E402
from core.perception import mother_sequences, rows_of  # noqa: E402
from core.role_b_file_exchange import ET, Lab  # noqa: E402
from core.structural_trend import classify_structure  # noqa: E402

# HTF_NEGATIVITY_PRESENT covers "entry inside a seller zone" (and the legacy down reading, ERR-030)
SELLER = {"HTF_NEGATIVITY_PRESENT", "CONFLICTING_SELLER_INSIDE_BUYER_ZONE", "OPPOSING_SELLER_LT_2R_POLICY"}

_,exposed=hd.exposure_ledger(); _,dev=hd.partitions()
run=hd.OUT/'dev_run_01'
used={c['symbol'] for c in json.loads((run/'review_mapping.json').read_text()).values()}
for f in ('plan.json','plan_smr.json'):
    d=json.loads((run/f).read_text())
    found=set()
    def walk(x):
        if isinstance(x,dict):
            if 'symbols' in x: found.update(x['symbols'])
            if 'focal' in x: found.add(x['focal'])
            if 'symbol' in x: found.add(x['symbol'])
            for v in x.values(): walk(v)
        elif isinstance(x,list):
            for v in x: walk(v)
    walk(d); used|={s.split(':')[-1] for s in found}
sc=Path(tempfile.mkdtemp())
have=defaultdict(set); usable=[]
for sym in dev:
    path=hd.OUT/'dev'/'slices'/f'{sym}.json'
    if sym in used or not path.is_file() or json.loads(path.read_text())['discontinuities']: continue
    usable.append(sym)
    lab=Lab([{'market':'US','symbol':sym,'path':str(path),'sha256':hashlib.sha256(path.read_bytes()).hexdigest()}],hd._ms(hd.DEV_LAST,16,0),sc/f'{sym}.jsonl',discovery_mode=True)
    lab.chart(f'US:{sym}',5,1)
    full={f:[decorate(b) for b in lab.feeds[f'US:{sym}'].read_frame(f)] for f in (15,60,1440)}
    ends={f:[b['end'] for b in v] for f,v in full.items()}
    for b in full[15]:
        cut=b['end']; d=datetime.fromtimestamp(cut/1000,ET).date()
        if not hd.DEV_FIRST<=d<=hd.DEV_LAST or d in exposed: continue
        n=bisect.bisect_right(ends[15],cut)
        window=full[15][max(0,n-80):n]
        done=[r for r in rows_of(mother_sequences(window,15)['sequences']) if r['state']=='complete' and r['shape']=='swept_low' and r['completed_candles_before_cutoff']==0]
        if not done: have['no_completed_pattern'].add(sym); continue
        if all(r['line_risk_pct']>3 for r in done): have['pattern_all_over_3pct'].add(sym)
        if min(r['line_risk_pct'] for r in done)<=3<max(r['line_risk_pct'] for r in done): have['mothers_straddle_3pct'].add(sym)
        if all(r['crosses_session'] for r in done): have['only_cross_session'].add(sym)
        frames={f:v[max(0,bisect.bisect_right(ends[f],cut)-500):bisect.bisect_right(ends[f],cut)] for f,v in full.items()}
        if not scan_bullish_fakey_at(frames,15,cut): continue
        dq=set(evaluate_v1_setup(f'US:{sym}',frames,cut,ltf_frame=15).disqualifiers)
        if any(classify_structure(frames[f],cut)['state']=='ESTABLISHED_DOWN' for f in (60,1440)): continue
        if dq & {'STOP_GT_3.0PCT','NO_RETESTED_BROKEN_HIGH_BUYER_ZONE','CONFIRM_CLOSE_BELOW_BUYER_ZONE'}: continue
        if dq & SELLER: have['ambiguous_seller_obstacle'].add(sym)
        elif 'EXECUTION_STOP_RISK_GT_3.0PCT' in dq: have['ambiguous_fill_risk_over_3pct'].add(sym)
        else: have['likely_positive'].add(sym)
print('fresh usable symbols',len(usable),'excluded as used',len(used))
for k,v in sorted(have.items()): print(k,len(v))
