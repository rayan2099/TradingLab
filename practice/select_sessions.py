"""Pre-registered demo session selection: uses only data before each session, then a fixed seed."""
import hashlib, json, random, sys, os
from datetime import date
from . import strategy as S

SYMS = sorted(os.listdir(os.path.expanduser('~/TradingLab_Data/alpaca_sip')))
SYMS = [s for s in SYMS if s.isupper()]

def candidates(root, start, end):
    out = []
    for s in SYMS:
        m = S.Market(root, s)
        for d in m.sessions:
            if not (start <= d <= end):
                continue
            ctx = S.session_context(m, d)
            pc = ctx['prev_close']
            near = [z for z in ctx['buy'] if z['lo'] * 0.995 <= pc <= z['hi'] * 1.02]
            if near:
                out.append({'symbol': s, 'date': str(d), 'zones': len(near)})
    return out

if __name__ == '__main__':
    root, out_path, seed, k = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4])
    c = candidates(root, date(2026, 7, 1), date(2026, 9, 30))
    pick = random.Random(seed).sample(c, k)
    blob = {'rule': 'prev close within [zone.lo*0.995, zone.hi*1.02] of a daily/weekly buyer zone known before the open; Jul 1-Sep 30 2026; random.Random(seed).sample',
            'seed': seed, 'n_candidates': len(c), 'picked': pick}
    s = json.dumps(blob, indent=1)
    blob['sha256'] = hashlib.sha256(s.encode()).hexdigest()
    json.dump(blob, open(out_path, 'w'), indent=1)
    print(json.dumps(blob, indent=1))
