"""Dynamic Investigation Engine.

The root-cause experiments showed the fixed "describe everything / fixed checklist" approach
fails (investigation 17 %). This engine instead runs a dynamic loop over observations:

  observe structure -> generate hypotheses -> prioritize regions -> retrieve knowledge
  -> reject unsupported interpretations -> (revisit on new evidence) -> conclude

It is evidence-driven and methodological-relevance-driven, not a fixed order. The vision pass
supplies observations; this engine decides what to examine next and what to conclude.
"""
from __future__ import annotations

import retrieval
import learning


class Investigator:
    def __init__(self):
        self.hypotheses = []      # [{concept, score, evidence, status}]
        self.rejected = []        # [{concept, reason}]
        self.trace = []

    def observe(self, features, observations='', context=None):
        """Feed one observation round (features + free text + context)."""
        self.trace.append({'op': 'observe', 'features': sorted(features), 'context': context})
        # generate hypotheses from everything that could match
        ranked = retrieval.retrieve(observations, features=features, context=context)
        for cid, score, reasons in ranked:
            hyp = next((h for h in self.hypotheses if h['concept'] == cid), None)
            if hyp is None:
                hyp = {'concept': cid, 'score': 0.0, 'evidence': set(), 'status': 'open'}
                self.hypotheses.append(hyp)
            hyp['score'] += score
            hyp['evidence'] |= set(reasons)
        return self._rank()

    def prioritize(self):
        """Return the open hypotheses ordered by evidence strength."""
        self.trace.append({'op': 'prioritize'})
        return sorted((h for h in self.hypotheses if h['status'] == 'open'),
                      key=lambda h: -h['score'])

    def reject_unsupported(self, min_score=1.0):
        """Reject hypotheses with no real evidence, with a reason."""
        for h in self.hypotheses:
            if h['status'] == 'open' and h['score'] < min_score:
                h['status'] = 'rejected'
                self.rejected.append({'concept': h['concept'], 'reason': 'insufficient evidence'})
        self.trace.append({'op': 'reject', 'rejected': [r['concept'] for r in self.rejected]})
        return self._rank()

    def _rank(self):
        return sorted((h for h in self.hypotheses if h['status'] == 'open'),
                      key=lambda h: -h['score'])

    def conclude(self, top_n=3):
        """Return the ranked conclusion with evidence, plus the rejected interpretations."""
        ranked = self._rank()
        self.trace.append({'op': 'conclude', 'top': [h['concept'] for h in ranked[:top_n]]})
        return {
            'conclusion': [{'concept': h['concept'], 'score': h['score'],
                            'evidence': sorted(h['evidence'])} for h in ranked[:top_n]],
            'rejected': self.rejected,
            'trace': self.trace,
        }


def run(features, observations='', context=None, min_score=1.0, top_n=3):
    inv = Investigator()
    inv.observe(features, observations, context)
    inv.prioritize()
    inv.reject_unsupported(min_score)
    return inv.conclude(top_n)


if __name__ == '__main__':
    import json
    r = run(['gap', 'volume candle'], observations='شمعة ذات فجوة علوية وهبوط من الافتتاح للإغلاق',
            context={'side': 'sell'})
    print(json.dumps(r, ensure_ascii=False, indent=2))
