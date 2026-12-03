"""Opportunity memory v1: deterministic scheduling, not trade authorization."""
from local_monitor import inspect
from entry_timing import validate, advance as advance_timing
STEP=300000
MAX_AGE=12*STEP
def plan(symbol,observation,prior=None):
    cut=observation["cutoff"]
    levels=[x for x in observation.get("levels",[]) if x["kind"] in ("trigger","invalidation")]
    steps=validate(observation.get("timing_steps"),observation.get("levels",[]))
    return dict(timing_steps=steps,timing_index=0,timing_last=cut,timing_evidence=[],timing_completed=False,symbol=symbol,revision=1+(prior or {}).get("revision",0),cutoff=cut,
                decision=observation.get("decision"),condition_ar=observation.get("next_condition_ar",""),
                levels=levels,expires=cut+MAX_AGE,state="tracking" if levels or steps else "context_only",
                last_event=None,events=[])
def update(memory,bars,cutoff,frames=None):
    if any(b["end"]>cutoff for b in bars) or memory["cutoff"]>cutoff:raise ValueError("future evidence")
    m=dict(memory)
    if m["state"] in ("review_due","expired"):return m
    if not bars or bars[-1]["end"]!=cutoff or cutoff<=m["cutoff"]:return m
    if m.get("timing_steps"):
        m=advance_timing(m,frames or {5:bars},cutoff)
        if m["state"]=="review_due":return m
        # Expiry never asserts invalidation or a completed trading model.
        if cutoff>=m["expires"]:
            m.update(state="expired",last_event=cutoff)
        return m
    events=inspect(m["symbol"],bars,m["levels"],cutoff)
    relevant=[e for e in events if e["kind"] in ("close_cross_up","close_cross_down") and e.get("level_kind") in ("trigger","invalidation")]
    if relevant:
        m.update(state="review_due",last_event=cutoff,events=relevant)
    elif cutoff>=m["expires"]:
        m.update(state="expired",last_event=cutoff)
    return m
def prioritize(screen,memories,observations,cutoff,last_deep,limit=3):
    """Only new material events or periodic discovery; never claim methodology completeness."""
    due=[m for m in memories.values() if m["symbol"]!="US:SPY" and m["state"] in ("review_due","expired")]
    due.sort(key=lambda m:(not m.get("timing_completed",False),m["state"]!="review_due",m["last_event"],m["symbol"]))
    chosen=[dict(symbol=m["symbol"],priority=200 if m.get("timing_completed") else 100 if m["state"]=="review_due" else 50,
                 signals=m["events"],reason=m["state"]) for m in due[:limit]]
    # Discovery is bounded to one batch every 15 market minutes unless a tracked level changes.
    if last_deep is None or cutoff-last_deep>=3*STEP:
        for c in sorted(screen["candidates"],key=lambda c:(c["symbol"] in observations,-c["priority"],c["symbol"])):
            if len(chosen)>=limit:break
            if c["symbol"] not in memories and c["symbol"] not in {x["symbol"] for x in chosen}:
                chosen.append(dict(c,reason="discovery"))
    return chosen
