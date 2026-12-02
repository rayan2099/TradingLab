"""Operational evidence, not a substitute for expert semantic adjudication."""
import statistics
from agent import pivots

def investigate(platform,candidate):
    if not candidate:return {'status':'no_candidate'}
    f=candidate['frame'];bars=platform.read_frame(f);t=candidate['t'];ref=candidate['reference']; known=candidate['known_at']
    if known>platform.cutoff:raise ValueError('future candidate')
    match=[b for b in bars if b['t']==t and b['end']==known]
    if len(match)!=1:raise ValueError('candidate candle missing')
    b=match[0];prior=[x for x in bars if x['end']<=b['t']];ps=[p for p in pivots(prior) if p['known_at']<=b['t']]
    lows=[p for p in ps if p['kind']=='low']; highs=[p for p in ps if p['kind']=='high'];later=[x for x in bars if x['t']>t]
    touches=[p for p in lows if b['l']<=p['price']<=b['h']]
    obstacles=[dict(p,subsequent_close_above=any(x['c']>p['price'] for x in later)) for p in highs if p['price']>ref]
    # Relative volume is descriptive only; registry expressly disallows fixed numerical cutoffs.
    vols=[x['v'] for x in prior[-20:]]; med=statistics.median(vols) if vols else None
    return {'status':'investigated_unvalidated','zone':{'rule_ids':['zone.prior_low','zone.buyer'],'prior_low_contacts':touches,'eligible':None},'obstructions':{'prior_high_candidates':obstacles,'clearance':None,'scope':'same-frame pivot references only; not expert obstruction adjudication'},'volume':{'rule_ids':['volume.definition'],'current':b['v'],'prior_count':len(vols),'median':med,'ratio':b['v']/med if med else None,'rank_above_count':sum(x<b['v'] for x in vols),'expert_classification':None},'confirmation':{'rule_ids':[candidate['course_rule'],'method.entry'],'later_close_above_reference':any(x['c']>ref for x in later),'later_close_below_reference':any(x['c']<ref for x in later),'entry_validated':None}}
