"""Rule-linked research checks; geometry is not expert adjudication."""
from agent import pivots, digest
from adaptive import candle, same_session
from methodology_v12 import engulf, mother_sequence
from qualification_v3 import investigate


def evaluate(p,c):
    if not c:return {'status':'no_candidate','gates':{},'decision':'ABSTAIN'}
    if c['known_at']>p.cutoff:raise ValueError('future candidate')
    bars=p.read_frame(c['frame']); seq=[b for b in bars if c['previous_t']<=b['t']<=c['t']]
    if not seq or seq[0]['t']!=c['previous_t'] or seq[-1]['t']!=c['t'] or seq[-1]['end']!=c['known_at']:raise ValueError('missing candidate evidence')
    contiguous=all(a['end']==b['t'] and same_session(a,b) for a,b in zip(seq,seq[1:])) and not any(b['short_session_bar'] for b in seq)
    match=False
    if contiguous:
        if c['pattern'] in ('engulf_bull','engulf_bear') and len(seq)==2:
            x=engulf(*map(candle,seq));match=bool(x and x['pattern']==c['pattern'] and x['reference']==c['reference'])
        elif c['pattern'] in ('inside','fakey'):
            x=mother_sequence(list(map(candle,seq)));match=x.get('state')=='complete' and x.get('pattern')==c['pattern'] and x.get('index')==len(seq)-1 and x.get('reference')==c['reference']
    side='sell' if c['pattern']=='engulf_bear' else 'buy'
    contacts=[]; obstacles=[]
    signal=seq[-1]; ref=c['reference']
    for f in (5,15,60,1440,10080):
        history=[b for b in p.read_frame(f) if b['end']<=signal['t']]
        for pivot in pivots(history):
            price=pivot['price']; kind=pivot['kind']; ev=dict(pivot,frame=f)
            if signal['l']<=price<=signal['h'] and kind==('low' if side=='buy' else 'high'):
                contacts.append(dict(ev,rule_id='zone.prior_low' if side=='buy' else 'zone.prior_high'))
            if (side=='buy' and kind=='high' and price>ref) or (side=='sell' and kind=='low' and price<ref):
                obstacles.append(ev)
    evidence=investigate(p,c)
    # Evidence collected at the decision cutoff; no claim of exhaustive obstruction coverage.
    gates={'pattern_geometry':{'state':'SUPPORTED' if match else 'REJECTED','rule_ids':[c['course_rule']],'candles':seq},'zone':{'state':'UNKNOWN','rule_ids':['zone.buyer' if side=='buy' else 'zone.seller'],'contacts':contacts},'obstruction':{'state':'UNKNOWN','references':obstacles,'reason':'pivot references alone do not establish clearance'},'volume':{'state':'UNKNOWN','rule_ids':['volume.definition'],'observations':evidence['volume'],'reason':'no expert-calibrated visual labels; IEX only'},'entry':{'state':'UNKNOWN','rule_ids':['method.entry'],'reason':'zone and semantic confirmation not established'}}
    return {'status':'investigated','candidate_id':digest(c),'side':side,'gates':gates,'decision':'ABSTAIN','approved_for_trading':False,'hypothetical_orders':0}
