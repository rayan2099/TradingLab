"""V5.3 pilot runner: chart tools + teacher's terms. Same replay scope as run_v52.py.

Paid calls require --execute-model AND explicit ceilings. Never run by tests or CI.
The deterministic engine still selects candidates; ABSTAIN / risk veto unchanged.
Chart renders (SVG) are written next to the proposals so the owner can see what the agent looked at.
"""
import argparse, json
from pathlib import Path
from agent import digest
from alpaca_v4 import WeeklyPlatform
from run_v5 import ResearchV5
from run_v52 import verify_chain
from semantic_v53 import DeepSeekV53, investigate, load_style_guide, system_prompt, MAX_ROUNDS, MAX_REPAIRS


class InvestigatorV53(ResearchV5):
    def __init__(self, *args, ask, case_limit=2, **kwargs):
        super().__init__(*args, **kwargs); self.ask = ask; self.case_limit = case_limit; self.proposals = []; self.seen = set()

    def decide(self):
        c = self.candidates[0] if self.candidates else None
        if c and digest(c) not in self.seen and len(self.proposals) < self.case_limit:
            self.seen.add(digest(c)); result = investigate(self.p, c, self.ask, system=getattr(self.ask, 'system', None))
            result['case_id'] = digest({'symbol': self.p.symbol, 'candidate': c, 'cutoff': self.p.cutoff})
            self.proposals.append(result)
            self.emit('MODEL_INVESTIGATION', 'Unvalidated model proposal; never order authority.',
                      {k: result.get(k) for k in ('case_id', 'status', 'error', 'side', 'proposal', 'warnings', 'diagnostics', 'metrics', 'approved_for_trading')})
        return super().decide()


def write_case_files(out, proposals):
    """proposals.json without the SVG bodies; each render as its own file."""
    slim = []
    for i, x in enumerate(proposals):
        renders = x.get('renders') or {}
        for rid, svg in renders.items():
            (out / f'case{i + 1}_{rid}.svg').write_text(svg)
        slim.append(dict(x, renders=sorted(renders)))
    (out / 'proposals.json').write_text(json.dumps(slim, ensure_ascii=False, indent=2))


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--v5-dir', type=Path, required=True); p.add_argument('--out', type=Path, required=True)
    p.add_argument('--symbols', nargs='+', default=['AAPL', 'MSFT', 'NVDA']); p.add_argument('--cases-per-symbol', type=int, choices=[1, 2], default=2)
    p.add_argument('--execute-model', action='store_true')
    p.add_argument('--max-calls', type=int, required=True, help=f'hard ceiling on paid calls for the whole run (<= {MAX_ROUNDS + MAX_REPAIRS} per case)')
    p.add_argument('--max-request-bytes', type=int, default=60000); p.add_argument('--max-total-request-bytes', type=int, required=True)
    a = p.parse_args()
    if not a.execute_model:
        p.error('explicit --execute-model required; paid API calls')
    cases = len(a.symbols) * a.cases_per_symbol
    if a.max_calls > (MAX_ROUNDS + MAX_REPAIRS) * cases:
        p.error('max-calls exceeds the per-case maximum')
    for s in a.symbols:
        if not (a.v5_dir / s / 'dataset.json').is_file():
            p.error('missing V5 dataset for ' + s)
    style = load_style_guide()  # optional private file (TRADINGLAB_STYLE_GUIDE); never committed
    ask = DeepSeekV53(max_calls=a.max_calls, max_request_bytes=a.max_request_bytes, max_total_request_bytes=a.max_total_request_bytes, system=system_prompt(style))
    a.out.mkdir(parents=True, exist_ok=False); summary = []
    for s in a.symbols:
        d = json.loads((a.v5_dir / s / 'dataset.json').read_text())
        if d['symbol'] != s:
            raise ValueError('dataset symbol mismatch')
        agent = InvestigatorV53(WeeklyPlatform(d, len(d['rows']) - 50), a.out / s, (), 50, ask=ask, case_limit=a.cases_per_symbol)
        while not agent.done:
            agent.step()
        write_case_files(agent.out, agent.proposals); verify_chain(agent.out)
        summary.append({'symbol': s, 'integrity_check': 'passed', 'cases': len(agent.proposals),
                        'valid_proposals': sum(x['status'] == 'proposal' for x in agent.proposals),
                        'failure_codes': [x['error']['code'] for x in agent.proposals if x['status'] != 'proposal'],
                        'repairs': sum(x.get('metrics', {}).get('repairs', 0) for x in agent.proposals), 'replay_advances': agent.advanced})
    result = {'protocol': 'tradinglab-v53', 'style_guide': bool(style), 'symbols': summary, 'calls': ask.calls, 'request_bytes': ask.sent_bytes, 'usage': ask.usage,
              'semantic_accuracy': None, 'independent_labels': 0, 'paper_orders': 0, 'approved_for_trading': False}
    (a.out / 'summary.json').write_text(json.dumps(result, indent=2)); print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
