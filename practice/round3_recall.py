"""Round 3 reporting only (added after the Eval run, changes no rule): the teacher's own test (g#21784)
on Eval, and how the day's #1 gainer at 10:00 ET moved to the close.

    TRADINGLAB_SIP=... python -m practice.round3_recall --sim DIR/sim.json --out FILE

Prints and writes aggregates only (no symbols)."""
import argparse, json, statistics
from datetime import date, time

from . import round3 as R3
from . import simulate as SIM
from . import strategy as S


def run(sim_path, out):
    g = json.load(open(sim_path))['gainers']
    mk = R3.load()
    res = {}
    fwd = []
    for v in ('v2', 'v3'):
        p = SIM.params_for(v)
        n = noon = anysig = 0
        for day, top in g.items():
            if not top:
                continue
            d = date.fromisoformat(day); m = mk[top[0]]; n += 1
            ctx = S.session_context(m, d, p); idx = m.session_indices(d)
            sig = [k for k in idx if SIM.signal(m, ctx, k, p, None)]
            anysig += bool(sig)
            noon += any(m.m15[k]['et'].time() < time(12, 0) for k in sig)
            if v == 'v2':
                cut = [k for k in idx if m.m15[k]['end'].time() <= R3.SCREEN_END]
                fwd.append(m.m15[idx[-1]]['c'] / m.m15[cut[-1]]['c'] - 1)
        res[v] = {'days': n, 'signal_before_noon': noon, 'any_signal': anysig}
    res['top1_10am_to_close'] = {'n': len(fwd), 'mean': round(statistics.mean(fwd), 4),
                                 'median': round(statistics.median(fwd), 4),
                                 'share_up': round(sum(x > 0 for x in fwd) / len(fwd), 3)}
    json.dump(res, open(out, 'w'), indent=1)
    print(json.dumps(res, indent=1))


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('--sim', required=True); ap.add_argument('--out', required=True)
    a = ap.parse_args(); run(a.sim, a.out)
