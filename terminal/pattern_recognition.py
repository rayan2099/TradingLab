"""Experimental structural recognition; no location, golden rule or entry certification.
Registry v08 rules are source interpretations, not empirically validated.
Engineering choices: contiguous bars, opposite bodies, bounded 20-bar reference
window, immediate-neighbour low/high references. No assertion of course equivalence.
"""
def recognize(bars,cutoff,frame=5,lookback=20):
    if any(b["end"]>cutoff for b in bars):raise ValueError("future recognition evidence")
    if frame not in (5,15,60,1440) or not 2<=lookback<=100:raise ValueError("invalid recognition configuration")
    if len(bars)<2 or bars[-1]["end"]!=cutoff:return []
    rows=bars[-(lookback+2):]
    if any(b["end"]<=a["end"] for a,b in zip(rows,rows[1:])):raise ValueError("unordered recognition evidence")
    # Do not manufacture an intraday sequence across a gap.
    contiguous=[rows[-1]]
    for b in reversed(rows[:-1]):
        if contiguous[0].get("t")!=b["end"]:break
        contiguous.insert(0,b)
    rows=contiguous
    if len(rows)<2:return []
    prev,cur=rows[-2:];out=[]
    def emit(rule,ref,kind,**extra):
        out.append(dict(rule_id=rule,frame=frame,cutoff=cutoff,kind=kind,
            evidence_ends=[b["end"] for b in ref],reference_ohlc=[{k:b[k] for k in "ohlc"} for b in ref],
            methodology_verified=False,trade_signal=False,**extra))
    def engulf(a,b,bull):
        direction=a["c"]<a["o"] and b["c"]>b["o"] if bull else a["c"]>a["o"] and b["c"]<b["o"]
        body=min(b["o"],b["c"])<=min(a["o"],a["c"]) and max(b["o"],b["c"])>=max(a["o"],a["c"])
        whole=b["l"]<=a["l"] and b["h"]>=a["h"]
        return ("full_range" if whole else "body") if direction and (body or whole) else None
    for bull,rule in ((True,"pattern.engulf_bull"),(False,"pattern.engulf_bear")):
        kind=engulf(prev,cur,bull)
        if kind:emit(rule,[prev,cur],kind,decision_boundary=cur["c"],extreme=cur["l"] if bull else cur["h"])
    # Reference must be a prior bearish engulf; confirmation must occur for first time now.
    for i in range(1,len(rows)-1):
        ref=rows[i]
        if engulf(rows[i-1],ref,False) and cur["c"]>ref["h"] and all(b["c"]<=ref["h"] for b in rows[i+1:-1]):
            emit("pattern.failed_bear",[rows[i-1],ref,cur],"high_reference_proxy",reference_price=ref["h"],stop_reference=min(b["l"] for b in rows[i:]))
        # A lower low / higher high is only an adjacent-bar proxy for the prior swing.
        if ref["l"]<rows[i-1]["l"] and cur["c"]>ref["h"] and all(b["c"]<=ref["h"] and b["l"]>=ref["l"] for b in rows[i+1:-1]) and cur["l"]>=ref["l"]:
            emit("pattern.false_break",[rows[i-1],ref,cur],"adjacent_low_proxy",reference_price=ref["h"],stop_reference=min(b["l"] for b in rows[i:]))
        if ref["h"]>rows[i-1]["h"] and cur["c"]<ref["l"] and all(b["c"]>=ref["l"] and b["h"]<=ref["h"] for b in rows[i+1:-1]) and cur["h"]<=ref["h"]:
            emit("pattern.false_breakout",[rows[i-1],ref,cur],"adjacent_high_proxy",reference_price=ref["l"])
    for i in range(len(rows)-3,-1,-1):
        mother=rows[i];children=rows[i+1:-1]
        if not children or not (children[0]["h"]<=mother["h"] and children[0]["l"]>=mother["l"]):continue
        if cur["c"]<=mother["h"]:continue
        if all(b["h"]<=mother["h"] and b["l"]>=mother["l"] for b in children) and cur["l"]>=mother["l"]:
            emit("pattern.inside",[mother,children[0],cur],"contained_children",reference_price=mother["h"])
        elif any(b["l"]<mother["l"] for b in children[1:]) and all(b["h"]<=mother["h"] for b in children):
            emit("pattern.fakey",[mother,children[0],next(b for b in children[1:] if b["l"]<mother["l"]),cur],"inside_then_lower_break",reference_price=mother["h"],stop_reference=min(b["l"] for b in rows[i:]))
    return out
