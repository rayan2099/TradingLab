"""TL-ISSUE-001: on-demand knowledge requests for the model, in an isolated wrapper (the frozen V1 prompt, schema and
provider are untouched).

`KnowledgeLoopTransport` wraps any InferenceTransport. The model may answer a round with
  {"knowledge_requests": [{"op": "search", "query": "..."}, {"op": "fetch", "unit_id": "...", "before": 1, "after": 1},
                           {"op": "provenance", "unit_id": "..."}]}
instead of a decision. The wrapper runs the tools against the library, appends the exact results, and asks again, up to
`max_rounds` extra rounds. The final answer must be the unchanged V1 decision JSON. Every extra round is a paid call, so extra
rounds are refused unless `before_round` (a budget hook) is supplied; offline replay transports need no hook only when
`allow_unmetered_rounds=True` (tests). Nothing here enables spend by itself."""
from __future__ import annotations

import copy
import json
import re
from typing import Any, Callable, Dict, List, Optional

from core.knowledge_library import AA_ORIGINAL, AUTHORITY_ORDER, DEFAULT_AUTHORITIES

PROTOCOL = (
    "\n\nKNOWLEDGE_TOOLS: you may ask for more of Abu Abdullah's methodology before deciding. To do so, reply with ONLY this JSON "
    '{"knowledge_requests":[{"op":"search","query":"..."},{"op":"fetch","unit_id":"...","before":1,"after":1},{"op":"provenance","unit_id":"..."}]} '
    "(at most {maxreq} requests, Arabic or English; add \"all_authorities\":true to a search to include other labelled sources such as an owner-supplied compiled lessons file, Mod, engineering notes). Results are exact passages with authority labels. When you have enough, reply with the "
    "normal decision JSON described above. unit_ids are not rule_ids or evidence_ids."
)


class KnowledgeTools:
    """`original_first` (off by default, so every existing caller is unchanged): a search answers with up to `k_original` units of Abu Abdullah's own
    verbatim words (AA_ORIGINAL) FIRST, then up to `k` project compilations, each labelled. Reason (TL-KA-001, step 6): in ATIE-001-LIVE-001 all three
    knowledge searches returned only AA_DERIVED compilation text; English queries never matched his Arabic words. The same switch accepts `rule_ids`
    (concept ids from the rule registry) in a search request, which adds the library's own bilingual expansion terms for those rules, and applies a
    conservative automatic expansion when the query itself names a rule's English tokens."""

    def __init__(self, library, k: int = 5, max_requests_per_round: int = 3, max_chars_per_result: int = 2400, authorities=DEFAULT_AUTHORITIES,
                 original_first: bool = False, k_original: int = 3, k_named: int = 2):
        self.lib, self.k, self.max_req, self.max_chars, self.authorities = library, k, max_requests_per_round, max_chars_per_result, authorities
        self.original_first, self.k_original, self.k_named = original_first, k_original, k_named

    def auto_concepts(self, query: str) -> List[str]:
        """Concept ids whose English name tokens ALL occur in the query ("zone" + "buyer"; "fakey"). Generic single words alone ("zone", "high") never trigger."""
        q = set(re.findall(r"[a-z]+", (query or "").lower()))
        out = []
        for cid in getattr(self.lib, "expansions", {}):
            parts = [x for x in re.split(r"[._]", cid.lower()) if x]
            tail = parts[1:] if len(parts) > 1 else parts
            generic = {"zone", "volume", "candle", "pattern", "method", "high", "low", "above", "below", "current", "range", "definition", "cause"}
            if tail and all(t in q for t in tail) and (set(tail) - generic):
                out.append(cid)
        return out

    @staticmethod
    def _arabic_terms(expansions: List[str]) -> List[str]:
        return [t for t in dict.fromkeys(expansions) if re.search(r"[\u0600-\u06FF]", t)]

    def _search_original_first(self, query: str, rule_ids) -> List[Dict[str, Any]]:
        """Each EXPLICITLY NAMED rule id gets its own search (the library's terms for that rule only) and its own slot of up to `k_named` verbatim units, so a named rule is never
        crowded out by generic query words; the query's own auto-detected concepts then add the remaining verbatim slots. Then project compilations, labelled."""
        exp = getattr(self.lib, "expansions", {})
        known = [c for c in dict.fromkeys(rule_ids or []) if c in exp]
        unknown = [c for c in dict.fromkeys(rule_ids or []) if c not in exp]
        auto = [c for c in self.auto_concepts(query) if c not in known]
        seen, res, floor = set(), [], {}
        for rid in known:
            hits = self.lib.search(query, k=self.k_named, authorities=(AA_ORIGINAL,), concept_ids=[rid])
            terms = self._arabic_terms(exp[rid])
            got = []
            for i, sc in hits:
                if i not in seen:
                    seen.add(i)
                    res.append({**self._view(self.lib.units[i], sc), "answer_role": "teacher_verbatim", "for_rule_id": rid})
                got.append(i)
            floor[rid] = {"verbatim_units_for_rule": got,
                          "units_containing_one_of_the_rule_arabic_terms": [i for i in got if any(t in self.lib.units[i]["text"] for t in terms)],
                          "meaning": "lexical floor only: a unit contains one of the library's own Arabic terms for this rule; this does not show it supports the rule"}
        concepts = list(dict.fromkeys(known + auto))
        for i, sc in self.lib.search(query, k=self.k_original, authorities=(AA_ORIGINAL,), concept_ids=auto):
            if i not in seen:
                seen.add(i)
                res.append({**self._view(self.lib.units[i], sc), "answer_role": "teacher_verbatim"})
        for i, sc in self.lib.search(query, k=self.k, authorities=self.authorities, concept_ids=concepts):
            if i not in seen and self.lib.units[i]["authority"] != AA_ORIGINAL:
                seen.add(i)
                res.append({**self._view(self.lib.units[i], sc), "answer_role": "project_compilation_not_his_words"})
        if concepts or unknown:
            res.append({"search_note": {"expanded_with_rule_ids": concepts, "named_rule_ids": known, "unknown_rule_ids": unknown, "lexical_floor_per_named_rule": floor,
                                        "how": "each named rule has its own verbatim slot; the library's bilingual terms were added to the query; Arabic wording in the units is his"}})
        return res

    def _view(self, u: Dict[str, Any], score: Optional[float] = None) -> Dict[str, Any]:
        v = {"unit_id": u["id"], "authority": u["authority"], "kind": u["kind"], "source": u["source"], "heading": u["heading"], "text": u["text"]}
        if score is not None:
            v["score"] = round(score, 3)
        return v

    def execute(self, requests: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        out = []
        for r in list(requests)[: self.max_req]:
            op = str(r.get("op", ""))
            try:
                if op == "search":
                    auth = self.authorities if not r.get("all_authorities") else None
                    if self.original_first and not r.get("all_authorities"):
                        res = self._search_original_first(str(r.get("query", "")), r.get("rule_ids"))
                    else:
                        hits = self.lib.search(str(r.get("query", "")), k=self.k, authorities=auth)
                        res = [self._view(self.lib.units[i], sc) for i, sc in hits]
                elif op == "fetch":
                    res = [self._view(u) for u in self.lib.fetch(str(r["unit_id"]), before=min(2, int(r.get("before", 0))), after=min(2, int(r.get("after", 0))))]
                elif op == "provenance":
                    orig, missing = self.lib.provenance(str(r["unit_id"]))
                    res = [self._view(u) for u in orig[: self.k]] + ([{"not_indexed_cited_message_ids": missing}] if missing else [])
                else:
                    res = [{"error": f"unknown op {op!r}"}]
            except KeyError as e:
                res = [{"error": f"unknown unit_id {e}"}]
            out.append({"request": r, "results": res})
        return out


class KnowledgeLoopTransport:
    def __init__(self, inner, library, max_rounds: int = 2, tools: Optional[KnowledgeTools] = None,
                 before_round: Optional[Callable[[int, int], None]] = None, allow_unmetered_rounds: bool = False):
        self.inner, self.max_rounds = inner, int(max_rounds)
        self.tools = tools or KnowledgeTools(library)
        self.before_round, self.allow_unmetered = before_round, allow_unmetered_rounds
        self.rounds_log: List[Dict[str, Any]] = []
        self.retrieved_units: Dict[str, Dict[str, Any]] = {}   # TL-ISSUE-003: units the model was shown through tool results (for citation validation)
        self.market = None   # TL-ISSUE-002: a core.market_tools.MarketView, bound per decision by the provider

    def bind_market(self, view) -> None:
        self.retrieved_units = {}
        self.market = view

    def overhead_tokens(self, token_fn) -> int:
        """Tokens the loop itself appends to the first prompt (its tool protocol), so the provider can count them against the input bound."""
        text = PROTOCOL.replace("{maxreq}", str(self.tools.max_req))
        if self.market is not None:
            from core.market_tools import protocol_text
            text += protocol_text(self.tools.max_req)
        return int(token_fn(text))

    def _execute(self, asked):
        """Knowledge ops go to the library, market ops to the bound MarketView; order is preserved and the per-round cap is shared."""
        from core.market_tools import OPS as MARKET_OPS
        asked = list(asked)[: self.tools.max_req]
        out: List[Any] = [None] * len(asked)
        k_idx = [i for i, a in enumerate(asked) if str(a.get("op", "")) not in MARKET_OPS or self.market is None]
        m_idx = [i for i in range(len(asked)) if i not in k_idx]
        for i, r in zip(k_idx, self.tools.execute([asked[i] for i in k_idx]) if k_idx else []):
            out[i] = r
        for i, r in zip(m_idx, self.market.execute([asked[i] for i in m_idx]) if m_idx else []):
            out[i] = r
        for r in out:
            for res in (r or {}).get("results", []) if isinstance(r, dict) else []:
                if isinstance(res, dict) and "unit_id" in res and "text" in res:
                    self.retrieved_units[res["unit_id"]] = {"authority": res.get("authority"), "text": res["text"]}
        return out

    @staticmethod
    def _content(raw: str) -> str:
        try:
            return json.loads(raw)["choices"][0]["message"]["content"]
        except Exception:
            return ""

    @staticmethod
    def _requests(content: str):
        try:
            obj = json.loads(content)
        except Exception:
            return None
        if isinstance(obj, dict) and isinstance(obj.get("knowledge_requests"), list) and "decision" not in obj:
            return [x for x in obj["knowledge_requests"] if isinstance(x, dict)]
        return None

    def complete(self, request_payload: Dict[str, Any]) -> str:
        req = copy.deepcopy(request_payload)
        msgs = req["messages"]
        msgs[0]["content"] = msgs[0]["content"] + PROTOCOL.replace("{maxreq}", str(self.tools.max_req))
        if self.market is not None:
            from core.market_tools import protocol_text
            msgs[0]["content"] += protocol_text(self.tools.max_req)
        log = {"case_key": req.get("case_key"), "rounds": []}
        self.rounds_log.append(log)
        for rnd in range(self.max_rounds + 1):
            if rnd > 0:
                est = sum(len(m["content"]) for m in msgs) // 2
                if self.before_round is not None:
                    self.before_round(rnd, est)
                elif not self.allow_unmetered:
                    from core.ai_decision_provider import InferenceAuthorizationError
                    raise InferenceAuthorizationError("Extra knowledge round refused: no budget hook (each round is a paid call).")
            raw = self.inner.complete(req)
            asked = self._requests(self._content(raw))
            if asked is None or rnd == self.max_rounds:
                if asked is not None:   # still asking at the last round: force a decision, no further tools
                    log["rounds"].append({"round": rnd, "requests": len(asked), "forced_final": True})
                    msgs.append({"role": "assistant", "content": self._content(raw)})
                    msgs.append({"role": "user", "content": "No more knowledge requests are available. Reply now with the decision JSON only."})
                    if self.before_round is not None:
                        self.before_round(rnd + 1, sum(len(m["content"]) for m in msgs) // 2)
                    elif not self.allow_unmetered:
                        from core.ai_decision_provider import InferenceAuthorizationError
                        raise InferenceAuthorizationError("Extra knowledge round refused: no budget hook.")
                    return self.inner.complete(req)
                return raw
            results = self._execute(asked)
            log["rounds"].append({"round": rnd, "requests": [a.get("op") for a in asked], "result_unit_ids": [r.get("unit_id") for x in results for r in x["results"] if isinstance(r, dict) and r.get("unit_id")]})
            msgs.append({"role": "assistant", "content": self._content(raw)})
            msgs.append({"role": "user", "content": "KNOWLEDGE_RESULTS_JSON:\n" + json.dumps(results, ensure_ascii=False)})
        return raw
