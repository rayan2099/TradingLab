"""V5.2 pilot runner. Same replay scope as run_v51.py; new controller.

Paid calls require --execute-model AND explicit ceilings. Never run by tests or CI.
The deterministic engine still selects candidates; ABSTAIN / risk veto unchanged.
"""
import argparse, json
from pathlib import Path
from agent import digest
from alpaca_v4 import WeeklyPlatform
from run_v5 import ResearchV5
from semantic_v52 import DeepSeekV52, investigate


class InvestigatorV52(ResearchV5):
    def __init__(self, *args, ask, case_limit=2, **kwargs):
        super().__init__(*args, **kwargs); self.ask = ask; self.case_limit = case_limit; self.proposals = []; self.seen = set()

    def decide(self):
        c = self.candidates[0] if self.candidates else None
        if c and digest(c) not in self.seen and len(self.proposals) < self.case_limit:
            self.seen.add(digest(c)); result = investigate(self.p, c, self.ask)
            result['case_id'] = digest({'symbol': self.p.symbol, 'candidate': c, 'cutoff': self.p.cutoff})
            self.proposals.append(result)
            self.emit('MODEL_INVESTIGATION', 'Unvalidated model proposal; never order authority.',
                      {k: result.get(k) for k in ('case_id', 'status', 'error', 'side', 'proposal', 'warnings', 'diagnostics', 'metrics', 'approved_for_trading')})
        return super().decide()


def verify_chain(out):
    prev = None
    for i, line in enumerate((out / 'events.jsonl').read_text().splitlines(), 1):
        e = json.loads(line); h = e.pop('sha256')
        if e['seq'] != i or e['prev_sha256'] != prev or digest(e) != h:
            raise ValueError('event integrity failure')
        prev = h
    if json.loads((out / 'report.json').read_text())['event_chain_head'] != prev:
        raise ValueError('report integrity failure')


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--v5-dir', type=Path, required=True); p.add_argument('--out', type=Path, required=True)
    p.add_argument('--symbols', nargs='+', default=['AAPL', 'MSFT', 'NVDA']); p.add_argument('--cases-per-symbol', type=int, choices=[1, 2], default=2)
    p.add_argument('--execute-model', action='store_true')
    p.add_argument('--max-calls', type=int, required=True, help='hard ceiling on paid calls for the whole run (<= 4 per case)')
    p.add_argument('--max-request-bytes', type=int, default=60000); p.add_argument('--max-total-request-bytes', type=int, required=True)
    a = p.parse_args()
    if not a.execute_model:
        p.error('explicit --execute-model required; paid API calls')
    cases = len(a.symbols) * a.cases_per_symbol
    if a.max_calls > 4 * cases:
        p.error('max-calls exceeds 4 per case')
    for s in a.symbols:
        if not (a.v5_dir / s / 'dataset.json').is_file():
            p.error('missing V5 dataset for ' + s)
    ask = DeepSeekV52(max_calls=a.max_calls, max_request_bytes=a.max_request_bytes, max_total_request_bytes=a.max_total_request_bytes)
    a.out.mkdir(parents=True, exist_ok=False); summary = []
    for s in a.symbols:
        d = json.loads((a.v5_dir / s / 'dataset.json').read_text())
        if d['symbol'] != s:
            raise ValueError('dataset symbol mismatch')
        agent = InvestigatorV52(WeeklyPlatform(d, len(d['rows']) - 50), a.out / s, (), 50, ask=ask, case_limit=a.cases_per_symbol)
        while not agent.done:
            agent.step()
        (a.out / s / 'proposals.json').write_text(json.dumps(agent.proposals, ensure_ascii=False, indent=2)); verify_chain(agent.out)
        summary.append({'symbol': s, 'integrity_check': 'passed', 'cases': len(agent.proposals),
                        'valid_proposals': sum(x['status'] == 'proposal' for x in agent.proposals),
                        'failure_codes': [x['error']['code'] for x in agent.proposals if x['status'] != 'proposal'],
                        'repairs': sum(x.get('metrics', {}).get('repairs', 0) for x in agent.proposals), 'replay_advances': agent.advanced})
    result = {'protocol': 'tradinglab-v52', 'symbols': summary, 'calls': ask.calls, 'request_bytes': ask.sent_bytes, 'usage': ask.usage,
              'semantic_accuracy': None, 'independent_labels': 0, 'paper_orders': 0, 'approved_for_trading': False}
    (a.out / 'summary.json').write_text(json.dumps(result, indent=2)); print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
