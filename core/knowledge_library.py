"""Knowledge library: every available source of Abu Abdullah's methodology as addressable, verbatim units.

TL-ISSUE-001. The V1 decision prompt used to carry only a fixed bundle of 11 of the 47 registry rules. This module
adds an indexed library over ALL linked sources, a search and fetch interface, and a prompt-ready context builder.
It is additive: nothing here changes a frozen V1 output unless a caller passes a library in.

Design rules (owner order TL-ISSUE-001):
- Text is never rewritten. A unit's `text` is an exact slice of its source (`source_text[start:end] == text`), checked by
  `verify_integrity`. Long passages are split at sentence ends; neighbours are linked so a caller can fetch the context,
  conditions and exceptions around any unit. Nothing is truncated inside a unit: a prompt budget omits whole units.
- Authority is a field on every unit and the prompt groups by it. Abu Abdullah's own words (lesson transcript, his group
  messages) are separate from project compilations of them, from the registry paraphrase, from other teachers, from
  "Mod" statements (never mandatory teacher rules, D-121) and from engineering or owner interpretations.
- Sources that cannot be linked are reported, not hidden (`inventory`).
No model call, no network, no training.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
from collections import Counter, defaultdict
from pathlib import Path

# ---- authority classes (ordered: earlier = closer to Abu Abdullah's own words)
AA_ORIGINAL = "AA_ORIGINAL"          # his spoken lesson text or his own group message, verbatim
AA_DERIVED = "AA_DERIVED"            # project compilation, summary or paraphrase of his material (not verbatim)
OTHER_TEACHER = "OTHER_TEACHER"      # another teacher (course B, Abu Madeleine)
MOD = "MOD"                          # group moderator statements; never mandatory teacher rules (D-121)
OWNER = "OWNER_INTERPRETATION"       # owner rulings and adjudication questions
ENGINEERING = "ENGINEERING"          # project hypotheses, specs and engineering parameters
AA_OCR = "AA_OCR"                    # machine-read (OCR) text of his chart annotations: his content, but not verbatim and may contain OCR errors
EXTERNAL = "EXTERNAL_COMPILED"       # third-party or AI-compiled knowledge supplied by the owner (e.g. extra lessons file); never merged into AA
UNCLASSIFIED = "UNCLASSIFIED"        # attribution not established; shown only when asked for
AUTHORITY_ORDER = (AA_ORIGINAL, AA_DERIVED, AA_OCR, OTHER_TEACHER, MOD, OWNER, EXTERNAL, ENGINEERING, UNCLASSIFIED)
DEFAULT_AUTHORITIES = (AA_ORIGINAL, AA_DERIVED)

MAX_UNIT_CHARS = 900
CONTRAST_OPENERS = ("لكن", "ولكن", "إلا", "الا", "إلّا", "بس ", "but", "however", "unless", "except", "أما", "اما")
EXCEPTION_CUES = ("لكن", "إلا", "الا ", "استثناء", "ماعدا", "ما عدا", "except", "unless", "but ", "however", "not ", "لا ", "ليس", "بدون")

# ---------------------------------------------------------------- text handling
_DIACRITICS = re.compile(r"[ً-ٰٟـ]")
_NONWORD = re.compile(r"[^0-9a-zء-ي]+")
_PREFIXES = ("وال", "بال", "كال", "فال", "لل", "ال", "و", "ب", "ل", "ف")


def normalize(text):
    t = _DIACRITICS.sub("", (text or "").lower())
    t = t.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا").replace("ى", "ي").replace("ة", "ه").replace("ؤ", "و").replace("ئ", "ي")
    return _NONWORD.sub(" ", t).strip()


def tokens(text):
    out = []
    for w in normalize(text).split():
        out.append(w)
        for p in _PREFIXES:
            if w.startswith(p) and len(w) - len(p) >= 3:
                out.append(w[len(p):])
                break
    return out


def split_sentences(text, limit=MAX_UNIT_CHARS):
    """Exact, contiguous slices covering `text`, each <= limit where a sentence end allows (never drops a character)."""
    spans, start, n = [], 0, len(text)
    while start < n:
        end = min(n, start + limit)
        if end < n:
            cut = max((text.rfind(m, start, end) for m in (". ", ".\n", "؟ ", "? ", "! ", "\n", "، ", ", ")), default=-1)
            if cut <= start + limit // 3:
                cut = text.rfind(" ", start, end)
            if cut > start:
                end = cut + 1 if text[cut] in ".؟?!،," else cut + 1
        spans.append((start, end))
        start = end
    return spans


def _hash(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _unit(uid, source, authority, kind, heading, text, start, end, **extra):
    u = {"id": uid, "source": source, "authority": authority, "kind": kind, "heading": heading,
         "text": text, "start": start, "end": end, "prev": None, "next": None,
         "has_exception_cue": any(c in text for c in EXCEPTION_CUES)}
    u.update(extra)
    return u


def _link(units):
    for a, b in zip(units, units[1:]):
        if a["source"] == b["source"] and a.get("group") == b.get("group"):
            a["next"], b["prev"] = b["id"], a["id"]
    return units


# ---------------------------------------------------------------- source adapters
LESSON_HEADINGS = {"الدرس الثاني:": "L2", "مناقشات الدرس الثاني:": "L2D", "الدرس الثالث:": "L3", "مناقشات الدرس الثالث:": "L3D",
                   "الدرس الرابع:": "L4", "الدرس الخامس:": "L5"}


def units_from_transcript(path, source="aa_lessons_1_5_raw", limit=MAX_UNIT_CHARS):
    """Abu Abdullah's spoken lessons. Lines are paragraphs; heading lines switch the lesson tag. Line 1 is the owner's note."""
    raw = Path(path).read_text(encoding="utf-8")
    units, lesson, offset, para = [], "L1", 0, 0
    for li, line in enumerate(raw.split("\n")):
        start = offset
        offset += len(line) + 1
        s = line.strip()
        if not s:
            continue
        if li == 0 and s.lower().startswith("i dont like"):
            units.append(_unit(f"{source}:note", source, UNCLASSIFIED, "owner_note", "owner note (not teacher text)", line, start, start + len(line), group="note"))
            continue
        head = next((v for k, v in LESSON_HEADINGS.items() if s.startswith(k.split(":")[0]) and len(s) < 70), None)
        if head and len(s) < 70:
            lesson = head
            units.append(_unit(f"AAL.{head}.head", source, UNCLASSIFIED, "heading", f"lesson heading {head}", line, start, start + len(line), group="heading"))
            continue
        para += 1
        for k, (a, b) in enumerate(split_sentences(line, limit)):
            piece = line[a:b]
            if piece.strip():
                units.append(_unit(f"AAL.{lesson}.{para:03d}.{k:02d}", source, AA_ORIGINAL, "verbatim_spoken", f"lesson {lesson}",
                                   piece, start + a, start + b, lesson=lesson, group=lesson))
    return _link(units), raw


def units_from_registry(path, source="course_rule_registry_v08"):
    reg = json.loads(Path(path).read_text(encoding="utf-8"))["rules"]
    units = []
    for r in reg:
        text = " | ".join(f"{k}: {r[k]}" for k in ("term", "condition", "qualification") if r.get(k))
        units.append(_unit(f"REG.{r['id']}", source, AA_DERIVED, "paraphrase_registry", f"rule {r['id']} ({r['kind']})", text, 0, len(text),
                           rule_ids=[r["id"]], registry_status=r.get("status"), source_ref=r.get("source"), group=r["id"]))
    return units


def classify_cvr(heading_path, in_code=False):
    """Authority of a CANDLES_VOLUME_RULES.md section from its heading text (conservative)."""
    h = heading_path.lower()
    if "course b" in h or "abu madeleine" in h or "مادلين" in h:
        return OTHER_TEACHER
    m = re.match(r"\s*(\d+)(?:\.(\d+))?", heading_path.lstrip("# ").strip())
    sec, sub = (int(m.group(1)), m.group(2)) if m else (None, None)
    if sec in (6, 7):
        return ENGINEERING
    if sec == 8:
        return AA_DERIVED if sub == "1" else MOD if sub in ("2", "3") else UNCLASSIFIED
    if sec in (1, 2, 3, 4, 5):
        return AA_DERIVED
    return UNCLASSIFIED


def units_from_markdown(path, source, classify, default_authority=UNCLASSIFIED, kind="compilation", limit=MAX_UNIT_CHARS):
    """Split a Markdown document into heading sections, then sentence-bounded exact slices. Records 1-based line numbers."""
    import bisect
    text = Path(path).read_text(encoding="utf-8")
    newlines = [i for i, ch in enumerate(text) if ch == "\n"]
    line_of = lambda off: bisect.bisect_left(newlines, off) + 1
    starts = [0] + [m.start() for m in re.finditer(r"^#{1,6} .*$", text, flags=re.M) if m.start() > 0]
    units = []
    for si, st in enumerate(starts):
        en = starts[si + 1] if si + 1 < len(starts) else len(text)
        buf = text[st:en]
        first = buf.split("\n", 1)[0]
        heading = first if first.startswith("#") else ""
        auth = classify(heading) if classify else default_authority
        for a, b in split_sentences(buf, limit):
            piece = buf[a:b]
            if piece.strip():
                u = _unit(f"{source}:L{line_of(st + a)}", source, auth, kind, heading.strip("# ").strip() or "(preamble)", piece, st + a, st + b,
                          line=line_of(st + a), line_end=line_of(max(st + a, st + b - 1)), group=heading or "(preamble)")
                units.append(u)
    return _link(units), text


def units_from_rules_master(path, source="trading_rules_master"):
    d = json.loads(Path(path).read_text(encoding="utf-8"))
    units = []
    for r in d["rules"]:
        author = str(r.get("source_author", ""))
        auth = AA_DERIVED if "abu abdulla" in author.lower() or "أبو عبد" in author else MOD if "mod" in author.lower() else ENGINEERING
        text = json.dumps(r, ensure_ascii=False)
        units.append(_unit(f"MASTER.{r['rule_id']}", source, auth, "structured_rule", r.get("rule_name", r["rule_id"]), text, 0, len(text), group=r["rule_id"]))
    return units


def units_from_messages(rows, source, authority):
    """Telegram group messages (verbatim). `rows` must already be filtered by the holdout guard and the reserved-split list."""
    units = []
    for r in rows:
        t = r.get("text") or ""
        if len(t.strip()) < 15:
            continue
        units.append(_unit(f"MSG.{r['id']}", source, authority, "verbatim_group_message", f"group message {r['id']} ({r.get('date', '')[:10]})",
                           t, 0, len(t), msg_id=r["id"], reply_to=r.get("reply_to"), parent_text=r.get("parent_text"), group=f"m{r['id']}"))
    return units


def units_from_tweets(tweets, salt, excluded_hashes, source="x_aa"):
    """Original (non-retweet) tweets, verbatim. Fail closed: `excluded_hashes` (salted sha256 of exam/benchmark-exposed tweet ids)
    must be supplied; a tweet whose id hash is in it is never indexed."""
    if not salt or not excluded_hashes:
        raise ValueError("tweet exclusion manifest required (fail closed)")
    units, dropped = [], Counter()
    for t in tweets:
        tid = str(t.get("id"))
        if hashlib.sha256(f"{salt}:{tid}".encode()).hexdigest() in excluded_hashes:
            dropped["exam_exposed"] += 1
            continue
        if t.get("retweeted_status"):
            dropped["retweet"] += 1
            continue
        text = (t.get("full_text") or "")
        if len(text.strip()) < 15:
            dropped["under_15_chars"] += 1
            continue
        units.append(_unit(f"TW.{tid}", source, AA_ORIGINAL, "verbatim_tweet", f"tweet {tid}", text, 0, len(text), tweet_id=tid, group=f"t{tid}"))
    return units, dict(dropped)


def units_from_text_files(paths, source, authority, kind):
    """Whole-file verbatim units (e.g. a transcript of one voice message); sentences are exact slices."""
    units, raws = [], {}
    for p in sorted(paths):
        raw = Path(p).read_text(encoding="utf-8")
        raws[f"{source}:{Path(p).name}"] = raw
        for i, (a, b) in enumerate(split_sentences(raw)):
            units.append(_unit(f"{source}.{Path(p).stem}.{i:03d}", f"{source}:{Path(p).name}", authority, kind, Path(p).name, raw[a:b], a, b, group=f"{source}.{Path(p).stem}"))
    _link(units)
    return units, raws


# ---------------------------------------------------------------- the library
class Library:
    """Inverted index with BM25 over normalized tokens; `expansions` maps concept ids to bilingual terms."""

    def __init__(self, units, source_texts=None, expansions=None):
        self.units = {u["id"]: u for u in units}
        if len(self.units) != len(units):
            raise ValueError("duplicate unit ids")
        self.source_texts = source_texts or {}
        self.expansions = expansions or {}
        self._index()
        self._provenance()

    def _index(self):
        self.tf, self.df, self.length = {}, Counter(), {}
        self.postings = defaultdict(list)
        for uid, u in self.units.items():
            toks = tokens(u["heading"] + " " + u["text"])
            tf = Counter(toks)
            self.tf[uid], self.length[uid] = tf, len(toks)
            for t in tf:
                self.df[t] += 1
                self.postings[t].append(uid)
        self.n = len(self.units)
        self.avg = (sum(self.length.values()) / self.n) if self.n else 1.0

    _REF = re.compile(r"g#\s*([0-9][0-9,\s\u2013\-]*)")

    def _provenance(self):
        """Derived units that cite group messages (`g#id`) get a link to the original indexed message units."""
        by_msg = {u["msg_id"]: uid for uid, u in self.units.items() if u.get("kind") == "verbatim_group_message"}
        self.cites = {}
        for uid, u in self.units.items():
            if u.get("kind") == "verbatim_group_message":
                continue
            ids = set()
            for m in self._REF.finditer(u["text"]):
                for part in re.split(r"[,\s]+", m.group(1).strip(" ,")):
                    r = re.fullmatch(r"(\d+)[\u2013\-](\d+)", part)
                    if r and 0 < int(r.group(2)) - int(r.group(1)) <= 30:
                        ids |= set(range(int(r.group(1)), int(r.group(2)) + 1))
                    elif part.isdigit():
                        ids.add(int(part))
            if ids:
                self.cites[uid] = {"indexed": [by_msg[i] for i in sorted(ids) if i in by_msg], "not_indexed_ids": [i for i in sorted(ids) if i not in by_msg]}

    def provenance(self, uid):
        """Original message units cited by a derived unit, plus cited ids that are not indexed (held out, reserved, short)."""
        c = self.cites.get(uid, {"indexed": [], "not_indexed_ids": []})
        return [self.units[i] for i in c["indexed"]], list(c["not_indexed_ids"])

    # -- scoring
    def _score(self, qtoks, allowed):
        scores = defaultdict(float)
        for t in set(qtoks):
            df = self.df.get(t)
            if not df:
                continue
            idf = math.log(1 + (self.n - df + 0.5) / (df + 0.5))
            for uid in self.postings[t]:
                if allowed and self.units[uid]["authority"] not in allowed:
                    continue
                f, ln = self.tf[uid][t], self.length[uid]
                scores[uid] += idf * f * 2.2 / (f + 1.2 * (0.25 + 0.75 * ln / self.avg))
        return scores

    def expand(self, query, concept_ids=()):
        extra = []
        for cid in concept_ids:
            extra += self.expansions.get(cid, [])
        return (query or "") + " " + " ".join(extra)

    def search(self, query, k=8, authorities=DEFAULT_AUTHORITIES, concept_ids=(), per_source_cap=None, per_group_cap=2):
        """Top-k units. Diversity: at most `per_group_cap` per group (lesson paragraph, heading, rule) and `per_source_cap` per source."""
        allowed = set(authorities) if authorities else None
        qtoks = tokens(self.expand(query, concept_ids))
        scores = self._score(qtoks, allowed)
        for uid, u in self.units.items():                       # a linked rule id is a strong, explicit signal
            if concept_ids and set(u.get("rule_ids", ())) & set(concept_ids) and (not allowed or u["authority"] in allowed):
                scores[uid] += 6.0
        # phrase evidence: among the strongest candidates, reward the longest run of the query's own consecutive words
        raw = tokens(query)
        if len(raw) >= 2:
            for uid in [u for u, _ in sorted(scores.items(), key=lambda x: (-x[1], x[0]))[:80]]:
                ut = tokens(self.units[uid]["heading"] + " " + self.units[uid]["text"])
                best = 0
                for i in range(len(raw)):
                    for j in range(len(ut)):
                        if ut[j] == raw[i]:
                            n = 1
                            while i + n < len(raw) and j + n < len(ut) and ut[j + n] == raw[i + n]:
                                n += 1
                            best = max(best, n)
                if best >= 2:
                    scores[uid] += 2.5 * (best - 1)
        ranked, per_src, per_grp = [], Counter(), Counter()
        for uid, s in sorted(scores.items(), key=lambda x: (-x[1], x[0])):
            u = self.units[uid]
            if per_source_cap and per_src[u["source"]] >= per_source_cap:
                continue
            if per_grp[(u["source"], u.get("group"))] >= per_group_cap:
                continue
            per_src[u["source"]] += 1
            per_grp[(u["source"], u.get("group"))] += 1
            ranked.append((uid, round(s, 4)))
            if len(ranked) >= k:
                break
        return ranked

    def fetch(self, uid, before=0, after=0):
        """The unit plus up to `before`/`after` neighbouring units, in order. Original text, untouched."""
        if uid not in self.units:
            raise KeyError(uid)
        chain = [uid]
        cur = uid
        for _ in range(before):
            cur = self.units[cur]["prev"]
            if cur is None:
                break
            chain.insert(0, cur)
        cur = uid
        for _ in range(after):
            cur = self.units[cur]["next"]
            if cur is None:
                break
            chain.append(cur)
        return [self.units[c] for c in chain]

    def catalog(self):
        c = Counter((u["source"], u["authority"], u["kind"]) for u in self.units.values())
        return [{"source": s, "authority": a, "kind": k, "units": n} for (s, a, k), n in sorted(c.items())]

    # -- integrity
    def verify_integrity(self):
        """Every unit's text equals the exact slice of its source text (where a source text is held)."""
        bad = []
        for uid, u in self.units.items():
            src = self.source_texts.get(u["source"])
            if src is not None and src[u["start"]:u["end"]] != u["text"]:
                bad.append(uid)
        return bad


# ---------------------------------------------------------------- prompt context
def queries_from_payload(payload):
    """Deterministic retrieval queries from a V1 blinded payload (English ids and facts only)."""
    q = []
    pat = payload.get("completed_pattern") or {}
    q.append(("pattern", "fakey false break mother candle inside close confirmation " + json.dumps(pat, ensure_ascii=False)[:400], ["pattern.fakey"]))
    q.append(("zones", "buyer zone broken high prior high seller zone opposite zone market maker", ["zone.buyer", "zone.broken_high", "zone.seller", "zone.opposite"]))
    q.append(("volume", "volume candle above close confirmation location", ["volume.definition", "volume.above"]))
    q.append(("entry_stop", "entry stop loss three percent target", ["method.entry", "method.stop"]))
    q.append(("trend", "uptrend downtrend higher timeframe context", ["zone.uptrend", "zone.downtrend"]))
    return q


def knowledge_context(library, payload, k_per_query=4, budget_chars=9000, authorities=DEFAULT_AUTHORITIES, queries=None, budget_tokens=None, token_fn=None):
    """Whole-unit, authority-grouped retrieved knowledge for the decision prompt. Units are never truncated: when the
    budget is reached, lower-ranked units are omitted and listed by id so a caller can fetch them. With `budget_tokens` and
    `token_fn` the budget is counted in estimated tokens (plus a fixed per-unit overhead) instead of characters."""
    chosen, seen, used, omitted = [], set(), 0, []
    cost = (lambda t: token_fn(t) + 60) if (budget_tokens is not None and token_fn) else len
    budget_chars = budget_tokens if (budget_tokens is not None and token_fn) else budget_chars
    for label, query, cids in (queries or queries_from_payload(payload)):
        for uid, score in library.search(query, k=k_per_query, authorities=authorities, concept_ids=cids, per_source_cap=None):
            if uid in seen:
                continue
            seen.add(uid)
            u = library.units[uid]
            if used + cost(u["text"]) > budget_chars:
                omitted.append(uid)
                continue
            used += cost(u["text"])
            chosen.append((label, score, u))
    # A passage that opens with a contrast or exception cue is incomplete without the sentence before it: include that neighbour.
    for label, score, u in list(chosen):
        head = u["text"].lstrip()[:12]
        if u["prev"] and u["prev"] not in seen and head.startswith(CONTRAST_OPENERS):
            prev = library.units[u["prev"]]
            if used + cost(prev["text"]) <= budget_chars:
                seen.add(prev["id"])
                used += cost(prev["text"])
                chosen.append(("context_of:" + u["id"], score, prev))
    chosen.sort(key=lambda x: (AUTHORITY_ORDER.index(x[2]["authority"]), -x[1], x[2]["id"]))
    return {
        "note": "Retrieved passages; text is exact. Authority labels: AA_ORIGINAL = Abu Abdullah's own words; AA_DERIVED = project "
                "compilation or paraphrase of his material, not verbatim. Fetch a unit's neighbours to see its conditions and exceptions.",
        "units": [{"unit_id": u["id"], "authority": u["authority"], "kind": u["kind"], "source": u["source"], "heading": u["heading"],
                   "retrieved_for": label, "has_exception_cue": u["has_exception_cue"], "prev": u["prev"], "next": u["next"], "text": u["text"]}
                  for label, score, u in chosen],
        "omitted_unit_ids": omitted,
    }


def inventory(linked, unlinked):
    """Available vs missing sources, for the report. `linked` is a list of dicts from the build; `unlinked` explicit reasons."""
    return {"linked": linked, "not_linked": unlinked}


def load_library(directory):
    """Load a library built by scripts/build_knowledge_library.py (units, source texts, expansions)."""
    d = Path(directory)
    units = [json.loads(l) for l in (d / "units.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    for u in units:                      # units merged from other builders lack the neighbour and cue fields; absent means "none", never a crash at delivery
        u.setdefault("has_exception_cue", False)
        u.setdefault("prev", None)
        u.setdefault("next", None)
    texts = json.loads((d / "source_texts.json").read_text(encoding="utf-8")) if (d / "source_texts.json").exists() else {}
    exp = json.loads((d / "expansions.json").read_text(encoding="utf-8")) if (d / "expansions.json").exists() else {}
    return Library(units, texts, exp)
