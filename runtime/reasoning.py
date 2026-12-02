"""Source-linked, deterministic methodological evidence. Not expert adjudication.
All inputs are closed provider bars; callers isolate the replay cutoff. Price-range
and ranking heuristics are explicitly provisional, not additional course rules.
"""
import statistics
from agent import candle,pivots,same_session,digest
from methodology_v12 import engulf,mother_sequence
from terms_v53 import THRESHOLD

BULL={'engulf_bull','inside','fakey','failed_bear','above_sell','broken_buy'}

def discover(frame,bars):
    """Search a bounded closed-bar window; retain full evidence sequence."""
    bars=bars[-36:];out=[]
    def add(i,j,pattern,reference,rule,quality,ref_index):
        out.append(dict(frame=frame,previous_t=bars[i]['t'],t=bars[j]['t'],known_at=bars[j]['end'],pattern=pattern,reference=reference,course_rule=rule,quality=quality,reference_t=bars[ref_index]['t'],sequence_t=[b['t'] for b in bars[i:j+1]]))
    for i,(a,b) in enumerate(zip(bars,bars[1:])):
        if not same_session(a,b) or a['short_session_bar'] or b['short_session_bar']:continue
        e=engulf(candle(a),candle(b))
        if e:
            add(i,i+1,e['pattern'],e['reference'],e['course_rule'],e['quality'],i+1)
            if e['pattern']=='engulf_bear':
                for j in range(i+2,len(bars)):
                    z=bars[j]
                    if not same_session(bars[j-1],z) or z['short_session_bar']:break
                    if z['c']>e['reference']:
                        add(i,j,'failed_bear',e['reference'],'pattern.failed_bear',e['quality'],i+1);break
    for i,a in enumerate(bars[:-2]):
        seq=[a]
        for b in bars[i+1:i+9]:
            if not same_session(seq[-1],b) or b['short_session_bar'] or seq[-1]['short_session_bar']:break
            seq.append(b)
        m=mother_sequence([candle(b) for b in seq])
        if m['state']=='complete':add(i,i+m['index'],m['pattern'],m['reference'],m['course_rule'],'sequence',i)
    return list({digest(c):c for c in out}.values())

def detect_candle_patterns(bars, frame):
    """Detect above_sell / below_buy / broken_buy completions in a closed-bar window.

    Sourced to docs/CANDLES_VOLUME_RULES.md (L166/L112/L173). Returns candidate dicts
    matching the discover() schema. Kept as a separate detector so wiring it into the
    scan pipeline is an explicit, opt-in change (the default candidate-selection order
    stays reproducible for the V5.1/V5.2 replay comparison).
    """
    thr = THRESHOLD.get(frame)
    if not thr:
        return []
    found = []
    for i in range(1, len(bars) - 1):
        prev, cur = bars[i - 1], bars[i]
        if prev.get('short_session_bar') or cur.get('short_session_bar') or not same_session(prev, cur) or not prev.get('c'):
            continue
        chg = (cur['c'] - prev['c']) / prev['c'] * 100.0

        def _in_session(j):
            return not bars[j].get('short_session_bar') and same_session(bars[j - 1], bars[j])

        if chg <= -thr:  # selling candle -> a later close above its high (above_sell)
            for j in range(i + 1, len(bars)):
                if not _in_session(j):
                    break
                if bars[j]['c'] > cur['h']:
                    found.append(dict(frame=frame, previous_t=cur['t'], t=bars[j]['t'], known_at=bars[j]['end'],
                                      pattern='above_sell', reference=cur['h'], course_rule='pattern.above_sell', quality='sequence'))
                    break
        if chg >= thr:   # buying candle -> close below low (below_buy) or break-then-close-above (broken_buy)
            for j in range(i + 1, len(bars)):
                if not _in_session(j):
                    break
                if bars[j]['c'] < cur['l']:
                    found.append(dict(frame=frame, previous_t=cur['t'], t=bars[j]['t'], known_at=bars[j]['end'],
                                      pattern='below_buy', reference=cur['l'], course_rule='pattern.below_buy', quality='sequence'))
                    break
            broken = None
            for j in range(i + 1, len(bars)):
                if not _in_session(j):
                    break
                if broken is None and bars[j]['l'] < cur['l']:
                    broken = j
                if broken is not None and bars[j]['c'] > cur['h']:
                    found.append(dict(frame=frame, previous_t=cur['t'], t=bars[j]['t'], known_at=bars[j]['end'],
                                      pattern='broken_buy', reference=cur['h'], course_rule='pattern.broken_buy', quality='sequence'))
                    break
    return found

def detect_false_breaks(bars, frame):
    """Detect false_break (prior low broken then close above breakout high) and
    false_breakout (prior top broken then close below breakout low) completions.

    Sourced to docs/CANDLES_VOLUME_RULES.md L165/L240. A breakout is the first
    candle AFTER a confirmed pivot that trades beyond it; the pivot's confirmation
    candle can never itself break the pivot, so lookahead is impossible. The
    candidate carries ``prior_level`` for the geometry check in qualification_v52.
    """
    found = []
    for p in pivots(bars):
        for bi, b in enumerate(bars):
            if b['t'] <= p['t']:
                continue
            if p['kind'] == 'low' and b['l'] < p['price']:
                for j in range(bi + 1, len(bars)):
                    if not same_session(bars[j - 1], bars[j]) or bars[j]['short_session_bar']:
                        break
                    if bars[j]['c'] > b['h']:
                        found.append(dict(frame=frame, previous_t=b['t'], t=bars[j]['t'], known_at=bars[j]['end'],
                                          pattern='false_break', reference=b['h'], course_rule='pattern.false_break',
                                          quality='sequence', prior_level=p['price']))
                        break
                break
            if p['kind'] == 'high' and b['h'] > p['price']:
                for j in range(bi + 1, len(bars)):
                    if not same_session(bars[j - 1], bars[j]) or bars[j]['short_session_bar']:
                        break
                    if bars[j]['c'] < b['l']:
                        found.append(dict(frame=frame, previous_t=b['t'], t=bars[j]['t'], known_at=bars[j]['end'],
                                          pattern='false_breakout', reference=b['l'], course_rule='pattern.false_breakout',
                                          quality='sequence', prior_level=p['price']))
                        break
                break
    return found

def volume_evidence(bars,b):
    prior=[x for x in bars if x['end']<=b['t']][-20:]
    vals=[x['v'] for x in prior]; med=statistics.median(vals) if vals else None
    return dict(t=b['t'],known_at=b['end'],volume=b['v'],preceding_count=len(vals),preceding_t=[x['t'] for x in prior],preceding_volumes=vals,median=med,ratio=b['v']/med if med else None,prior_bars_below=sum(v<b['v'] for v in vals),high_volume=None,rule_id='volume.definition',expert_message_ids=[678],status='comparative_observation_only')

def crossings(bars,c):
    later=[b for b in bars if b['t']>c['t']]
    first=lambda cond:next((dict(t=b['t'],known_at=b['end'],close=b['c']) for b in later if cond(b)),None)
    return dict(later_closed_bars=len(later),first_close_above=first(lambda b:b['c']>c['reference']),first_close_below=first(lambda b:b['c']<c['reference']),latest_close=later[-1]['c'] if later else None)

def assess(c,frames,cutoff,sources):
    """Evaluate what was knowable at formation, separately from later monitoring."""
    if c['known_at']>cutoff:raise ValueError('future candidate')
    closed={f:[b for b in rows if b['end']<=cutoff] for f,rows in frames.items()}
    local=closed[c['frame']];lookup={b['t']:b for b in local}
    seq=[lookup[t] for t in c['sequence_t']]
    if not seq or seq[-1]['end']!=c['known_at'] or seq[-1]['t']!=c['t'] or any(b['end']>c['known_at'] for b in seq):raise ValueError('invalid candidate sequence')
    ref=lookup[c['reference_t']];confirm=seq[-1];bull=c['pattern'] in BULL
    if any(not same_session(a,b) for a,b in zip(seq,seq[1:])) or any(b['short_session_bar'] for b in seq):raise ValueError('sequence crosses an unsupported session boundary')
    pattern=c['pattern']
    if pattern in ('engulf_bull','engulf_bear'):
        e=engulf(candle(seq[0]),candle(seq[1])) if len(seq)==2 else None
        ok=e is not None and e['pattern']==pattern and e['reference']==c['reference'] and ref==confirm
    elif pattern=='failed_bear':
        e=engulf(candle(seq[0]),candle(seq[1])) if len(seq)>=3 else None
        ok=e is not None and e['pattern']=='engulf_bear' and ref==seq[1] and e['reference']==c['reference'] and confirm['c']>c['reference'] and all(b['c']<=c['reference'] for b in seq[2:-1])
    elif pattern in ('inside','fakey'):
        m=mother_sequence([candle(b) for b in seq]);ok=m['state']=='complete' and m['pattern']==pattern and m['index']==len(seq)-1 and m['reference']==c['reference'] and ref==seq[0]
    else:ok=False
    if not ok:raise ValueError('candidate geometry not corroborated')
    # Use formation start and closed higher timeframe bars, not later context.
    start=seq[0]['t'];formation_end=c['known_at'];zone_refs=[];overhead=[];volume_refs=[];context=[]
    for f in sorted(closed,reverse=True):
        if f<c['frame']:continue
        prior=[b for b in closed[f] if b['end']<=start]
        ps=pivots(prior);by_t={b['t']:b for b in prior};highs=[p for p in ps if p['kind']=='high'];lows=[p for p in ps if p['kind']=='low']
        trend='insufficient_pivots'
        if len(highs)>=2 and len(lows)>=2:
            trend='higher_highs_higher_lows' if highs[-1]['price']>highs[-2]['price'] and lows[-1]['price']>lows[-2]['price'] else 'lower_highs_lower_lows' if highs[-1]['price']<highs[-2]['price'] and lows[-1]['price']<lows[-2]['price'] else 'mixed'
        context.append(dict(frame=f,source=sources[f],closed_bars=len(prior),trend=trend,as_of=start,last_closed_end=prior[-1]['end'] if prior else None))
        # Candidate lower-frame range may intersect earlier higher-frame pivot candle.
        # The pivot candle range and close-above-range excursion are conservative proxies.
        for p in ps:
            b=by_t[p['t']];lo,hi=b['l'],b['h']
            after=[z for z in prior if z['t']>b['t'] and z['end']>=p['known_at']]
            if bull:
                excursion=next((z for z in after if z['c']>hi),None)
                touch=next((z for z in seq if excursion and z['t']>=excursion['end'] and z['l']<=hi and z['h']>=lo),None)
                if excursion and touch:
                    zone_refs.append(dict(frame=f,source=sources[f],rule_id='zone.prior_low' if p['kind']=='low' else 'zone.broken_high',pivot=p,lower=lo,upper=hi,excursion_t=excursion['t'],excursion_known_at=excursion['end'],excursion_close=excursion['c'],touch_t=touch['t'],touch_known_at=touch['end'],status='range_retest_hypothesis',expert_message_ids=[200,1975] if p['kind']=='low' else [],proxy='pivot candle full range; closed excursion above upper bound'))
            else:
                # Direction-specific seller hypotheses; no bullish qualification applied.
                excursion=next((z for z in after if z['c']<lo),None)
                touch=next((z for z in seq if excursion and z['t']>=excursion['end'] and z['l']<=hi and z['h']>=lo),None)
                if excursion and touch:
                    zone_refs.append(dict(frame=f,source=sources[f],rule_id='zone.prior_high' if p['kind']=='high' else 'zone.broken_low',pivot=p,lower=lo,upper=hi,excursion_t=excursion['t'],excursion_known_at=excursion['end'],excursion_close=excursion['c'],touch_t=touch['t'],touch_known_at=touch['end'],status='range_retest_hypothesis',expert_message_ids=[],proxy='pivot candle full range; closed excursion below lower bound'))
            if (bull and p['kind']=='high' and p['price']>confirm['c']) or (not bull and p['kind']=='low' and p['price']<confirm['c']):
                overhead.append(dict(frame=f,source=sources[f],pivot=p,price=p['price'],distance_pct=abs(p['price']-confirm['c'])/confirm['c']*100,status='potential_obstruction_not_adjudicated',rule_ids=['zone.uptrend' if bull else 'zone.downtrend','volume.cause']))
        # Explore relatively prominent past bars on each same/larger frame. No threshold.
        vv=[volume_evidence(prior,b) for b in prior[-20:]]
        vv=[v for v in vv if v['ratio'] is not None]
        if vv:
            v=max(vv,key=lambda x:(x['ratio'],x['t']));b=by_t[v['t']]
            volume_refs.append(dict(v,frame=f,source=sources[f],price_high=b['h'],price_low=b['l'],price_inside_range=b['l']<=confirm['c']<=b['h'],classification=None,rule_ids=['volume.definition','volume.range','volume.cause']))
    zone_refs.sort(key=lambda x:(abs(confirm['c']-(x['lower']+x['upper'])/2),-x['frame'],-x['pivot']['t']))
    overhead.sort(key=lambda x:(x['distance_pct'],-x['frame'],-x['pivot']['t']))
    # A matched pattern is not proof of a valid zone. The confirmed geometry and its
    # directional implication are kept separate from expert validation.
    pos=None;neg_removed=None;neg=None;lost_pos=None
    if c['pattern']=='engulf_bull':
        pos=True;lost_pos=any(b['l']<ref['l'] for b in local if b['t']>confirm['t'])
    elif c['pattern']=='failed_bear':neg_removed=True
    elif c['pattern']=='engulf_bear':neg=True
    risk=None
    if c['pattern']=='failed_bear':
        stop=min(b['l'] for b in seq if b['t']>=ref['t']);entry=confirm['c']
        risk=dict(hypothetical_entry_reference=entry,stop_reference=stop,distance_pct=(entry-stop)/entry*100,rule_id='pattern.failed_bear',status='geometry_only_not_order',threshold=None)
    return dict(candidate=c,formation_cutoff=formation_end,replay_cutoff=cutoff,direction='bullish' if bull else 'bearish',context_at_formation=context,zone_hypotheses=zone_refs[:6],zone_hypothesis_count=len(zone_refs),zone_qualified=None,obstruction_hypotheses=overhead[:6],obstruction_count=len(overhead),obstructions_cleared=None,volume_reference_hypotheses=volume_refs,reference_volume=volume_evidence([b for b in local if b['end']<=formation_end],ref),pattern=dict(state='geometry_supported',rule_id=c['course_rule'],reference=c['reference'],reference_candle=ref,confirmation_candle=confirm,sequence=seq,expert_qualified=None),directional_evidence=dict(positive_geometry=pos,negative_geometry=neg,negative_removed_geometry=neg_removed,positive_low_broken_after_formation=lost_pos,expert_adjudicated=None),monitoring=crossings(local,c),risk_geometry=risk,news_trap=dict(state='unresolved',positive_news=None,high_volume=None),remaining_questions=['هل المنطقة مستوفية للمنهج وليست مجرد تقاطع نطاق؟','هل المانع فعلي وهل انتفت آثاره؟','هل بار الكميات عالٍ بالنسبة لسياقه؟','هل النموذج مؤهل منهجياً وليس شكلياً فقط؟'],decision='ABSTAIN',approved_for_trading=False,methodology_credit=0)

def evidence_tasks(a):
    """Bounded investigation: full pattern plus representative conflicting context."""
    c=a['candidate']; tasks={}
    def add(f,t,role):tasks.setdefault((f,t),[]).append(role)
    for t in c['sequence_t']:add(c['frame'],t,'pattern_sequence')
    for z in a['zone_hypotheses'][:1]:
        add(z['frame'],z['pivot']['t'],'zone_origin');add(z['frame'],z['excursion_t'],'zone_excursion');add(c['frame'],z['touch_t'],'zone_retest')
    for z in a['obstruction_hypotheses'][:2]:add(z['frame'],z['pivot']['t'],'challenge_obstruction')
    for v in a['volume_reference_hypotheses'][:2]:add(v['frame'],v['t'],'volume_context')
    # Group by timeframe, put pattern frame first; ordering/budget is engineering policy.
    return [dict(frame=f,t=t,roles=roles) for (f,t),roles in sorted(tasks.items(),key=lambda x:(x[0][0]!=c['frame'],-x[0][0],x[0][1]))]
