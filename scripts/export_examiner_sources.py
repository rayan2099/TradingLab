"""Examiner source export (evidence only: no policy change, no inference, no transcription). Builds a PRIVATE staging folder and zip under ~/TradingLab_Data/exports (never inside git) and the
content-light SOURCE_COMPLETENESS_REGISTER.md under docs/export. Reuses the existing knowledge library, the Telegram export on disk and the repository. Excludes credentials, sealed and protected data."""
import hashlib, json, re, shutil, subprocess, sys, zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "runtime"))
DATA = Path.home() / "TradingLab_Data"
LIB = DATA / "knowledge_library"
TG = DATA / "telegram" / "ChatExport_2026-11-28"
OUT = DATA / "exports" / "examiner_export_2026-12-12"
REG_IN = Path.home() / ".claude/uploads/743f55e1-9f35-40f9-9ccf-745862ac37b0/7fa3b7ca-TL_INT_48_CONFIDENTIAL_SOURCE_REGISTER.md"
LIVE = ROOT / "artifacts/atie_002a_live/ATIE-002A-LIVE-001"
PUBLIC_COMMIT = "47a413680bad6d146704ac73b763297c3d43332e"
AA, MOD = "user661343880", "user5812938037"
REG_HASHES = {"learning/seed_development.jsonl": "24daf6ab5440c0ad2777873ff44f68531c4f11afc75c6b2d7df8f76e619b4a2d", "runtime/COURSE_RULE_REGISTRY_V08.json": "e53ebb656310808a4e8c4a373ee893e1a3adc068eb35d60623800a0909bf6ee4",
              "docs/CANDLES_VOLUME_RULES.md": "ff6519f189d0526f30573b4053f0288685723e69e7d8ae4b73815bf555e6b160", "docs/practice/METHOD_TAXONOMY.md": "46a9a7ad738bed8295a55ff91c244e784a70970b38cfb682f596dbdc6c8b39dc",
              "docs/forward/FORWARD_METHOD_V1.md": "81dc0b088ccdae05b4de03bf6d8bbca2128d837d2ba6a14d5f6a9a0c0d85979c", "practice/forward.py": "4c653baac963a4c2377f9975ec4616c49e0ca755491d7005ece62098e22397fc",
              "practice/simulate.py": "754688032a966815bebf811a2597c20e0a395f674f3e7cfafcca58524cec23c3"}


def sha(b):
    return hashlib.sha256(b).hexdigest()


def shf(p):
    return sha(Path(p).read_bytes())


def git(*a):
    return subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True).stdout


def w(rel, text):
    p = OUT / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")
    return p


def cp(src, rel):
    p = OUT / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, p)
    return p


def txt(m):
    t = m.get("text")
    return "".join(x if isinstance(x, str) else x.get("text", "") for x in t) if isinstance(t, list) else (t or "")


def role(m):
    if m is None:
        return "ABSENT from the export"
    if m.get("type") == "service":
        return "service stub (content not exported)"
    f = m.get("from_id")
    return "Abu Abdullah (teacher, AA_ORIGINAL)" if f == AA else "Mod (group moderator; NOT Abu Abdullah)" if f == MOD else f"group member '{m.get('from')}' (NOT the teacher)"


def main():
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True)
    tg = json.load(open(TG / "result.json", encoding="utf-8"))
    M = {int(m["id"]): m for m in tg["messages"]}
    order = [int(m["id"]) for m in tg["messages"]]
    pos = {i: k for k, i in enumerate(order)}
    units = [json.loads(l) for l in open(LIB / "units.jsonl", encoding="utf-8")]
    U = {}
    for u in units:
        if u.get("msg_id") and str(u["msg_id"]).isdigit():
            U.setdefault(int(u["msg_id"]), []).append(u)
    head = git("rev-parse", "HEAD").strip()
    register = []                                   # (item, source, status, where, note)
    copied = {}

    def photo_copy(m, tag):
        ph = m.get("photo")
        if ph and (TG / ph).exists():
            dst = f"{tag}/photos/{Path(ph).name}"
            cp(TG / ph, dst)
            return {"path_in_export": dst, "sha256": shf(TG / ph)}
        return {"missing": ph} if ph else None

    def msg_record(i, tag):
        m = M.get(i)
        r = {"g_id": i, "role": role(m), "present_in_telegram_export": m is not None}
        if m is None:
            return r
        r.update({"type": m.get("type"), "date": m.get("date"), "from": m.get("from"), "from_id": m.get("from_id"), "edited": m.get("edited"), "forwarded_from": m.get("forwarded_from"),
                  "reply_to_message_id": m.get("reply_to_message_id"), "text": txt(m), "text_sha256": sha(txt(m).encode()), "media_type": m.get("media_type"), "file_name": m.get("file_name"),
                  "photo": photo_copy(m, tag)})
        if m.get("type") == "service":
            r["service_fields"] = {k: v for k, v in m.items() if k not in ("id", "type", "date", "date_unixtime")}
        r["knowledge_library_units"] = [{"id": u["id"], "authority": u["authority"], "kind": u["kind"], "text_equals_export": u["text"].strip() == txt(m).strip()} for u in U.get(i, [])]
        ocr = LIB / "sources" / "ocr_aa" / f"{i}.txt"
        if ocr.exists():
            r["ocr_of_attached_image"] = {"path": str(ocr), "sha256": shf(ocr), "text": ocr.read_text(encoding="utf-8"), "note": "machine OCR of the image, not the teacher's words"}
        chain, cur = [], m
        for _ in range(4):
            rid = cur.get("reply_to_message_id")
            if not rid or int(rid) not in M:
                break
            cur = M[int(rid)]
            chain.append({"g_id": int(cur["id"]), "role": role(cur), "date": cur.get("date"), "text": txt(cur)})
        r["reply_chain_ancestors"] = chain
        r["direct_replies"] = [{"g_id": int(x["id"]), "role": role(x), "date": x.get("date"), "text": txt(x)} for x in tg["messages"] if str(x.get("reply_to_message_id")) == str(i)][:10]
        k = pos[i]
        r["neighbours_3_before_3_after"] = [{"g_id": order[j], "role": role(M[order[j]]), "date": M[order[j]].get("date"), "text": txt(M[order[j]])[:600]} for j in range(max(0, k - 3), min(len(order), k + 4)) if order[j] != i]
        return r

    def messages_item(tag, ids, label, extra_missing=(), stem=None):
        stem = stem or tag
        recs = [msg_record(i, tag) for i in ids]
        w(f"{tag}/{stem}_messages.json", json.dumps(recs, ensure_ascii=False, indent=1))
        md = [f"# {tag}: {label}\n", "Source: Telegram export `~/TradingLab_Data/telegram/ChatExport_2026-11-28/result.json` (sha256 `%s`), group 'احتراف المضاربات اللحظية ٩'. Text below is verbatim from the export.\n" % shf(TG / "result.json")]
        for r in recs:
            md.append(f"## g#{r['g_id']}: {r['role']}")
            if not r["present_in_telegram_export"]:
                md.append("NOT PRESENT in the export: no message with this id.\n")
                register.append((tag, f"g#{r['g_id']}", "MISSING", "not in result.json", "no message with this id in the export"))
                continue
            md.append(f"date {r['date']} | from '{r['from']}' ({r['from_id']}) | reply_to {r['reply_to_message_id']} | edited {r['edited']} | forwarded_from {r['forwarded_from']} | photo {bool(r['photo'])}")
            md.append("```text\n" + r["text"] + "\n```")
            if r["type"] == "service":
                md.append(f"SERVICE STUB: {r.get('service_fields')} (the lesson video, slides or document attached to this message is not in the export)\n")
                register.append((tag, f"msg {r['g_id']}", "INACCESSIBLE (service stub)", f"result.json id {r['g_id']} dated {r['date']}", "content not exported; not transcribed (no authorization)"))
                continue
            if r["ocr_of_attached_image"] if "ocr_of_attached_image" in r else False:
                md.append("OCR of attached image (machine OCR, not teacher words):\n```text\n" + r["ocr_of_attached_image"]["text"] + "\n```")
            if r["reply_chain_ancestors"]:
                md.append("Reply chain (ancestors, nearest first):\n" + "\n".join(f"- g#{a['g_id']} [{a['role']}] {a['text'][:500]}" for a in r["reply_chain_ancestors"]))
            if r["direct_replies"]:
                md.append("Direct replies:\n" + "\n".join(f"- g#{a['g_id']} [{a['role']}] {a['text'][:500]}" for a in r["direct_replies"]))
            md.append("")
            lib = "; ".join(f"{u['id']} ({u['authority']}, text equals export: {u['text_equals_export']})" for u in r["knowledge_library_units"]) or "not in the knowledge library"
            register.append((tag, f"g#{r['g_id']}", "RECOVERED verbatim" if r["knowledge_library_units"] or r["role"].startswith("group member") or r["role"].startswith("Mod") else "RECOVERED from export (not in library)",
                             f"result.json id {r['g_id']}; library: {lib}", r["role"] + ("; image attached" + (" and OCR present" if "ocr_of_attached_image" in r else "") if r["photo"] else "")))
        for e in extra_missing:
            md.append(f"## {e[0]}: NOT RECOVERABLE\n{e[1]}\n")
            register.append((tag, e[0], "MISSING / INACCESSIBLE", e[2], e[1]))
        w(f"{tag}/{stem}_recovered.md", "\n".join(md))
        return recs

    # ---------------- lessons transcripts (M1 to M5)
    lessons = {"abu_abdullah_lessons_1-5_raw.md": LIB / "sources" / "abu_abdullah_lessons_1-5_raw.md", "owner_message_lessons_1-5_2026-12-09.md": LIB / "sources" / "owner_message_lessons_1-5_2026-12-09.md"}
    for n, p in lessons.items():
        cp(p, f"M1/{n}")
    L = {n: p.read_text(encoding="utf-8").split("\n") for n, p in lessons.items()}
    seeds = {"S1": "فلا دخول إلا بنموذج لحظي داعم للصعود", "S1 (first clause)": "يعطينا إيجابية للمنطقة", "S2": "يمكن أن نجسدها على نفس الفاصل", "S3": "إما تحقق إيجابية أو انتفاء سلبية", "S4": "مدعاة لقوة النموذج",
             "U (quoted in register)": "أعلى شمعة كميات مقارنة بما قبلها", "R (quoted in register)": "نسبة الخسارة التي يشترط أساسياً ألا تزيد عن"}
    m1 = ["# M1: owner transcript 'Pasted markdown(20261128-221140).md' version 1\n",
          "**The named file is NOT on disk** (searched home, TradingLab_Data and the repository by name and by the string '221140'). It is therefore not exported and the registry's 'transcript lines' (9-13, 21, 45-49, 65-67) cannot be resolved to line text.\n",
          "Closest transcripts that ARE held (Abu Abdullah, lessons 1 to 5, owner-supplied 2026-12-09): the two files copied in this folder. Whether they are the same text as the 2026-11-28 paste is UNVERIFIED (different file names, sizes 203,628 and 205,185 bytes, different line structure).\n",
          "## Where the four seed excerpts (S1 to S4) and the two quoted phrases occur in those files (exact substring match)\n| excerpt | file | line numbers (1-based) |\n|---|---|---|"]
    for k, s in seeds.items():
        for n in L:
            hits = [i + 1 for i, l in enumerate(L[n]) if s in l]
            m1.append(f"| {k} | {n} | {hits or 'not found'} |")
            register.append(("M1", f"{k} in {n}", "FOUND (substring match)" if hits else "NOT FOUND", f"{n} lines {hits}" if hits else n, "exact Arabic substring from the register"))
    m1.append("\n## Surrounding paragraphs (verbatim) for S1 to S4, from `abu_abdullah_lessons_1-5_raw.md`")
    for ln in sorted({i + 1 for i, l in enumerate(L["abu_abdullah_lessons_1-5_raw.md"]) if any(seeds[k] in l for k in ("S1", "S3", "S4"))}):
        m1.append(f"### line {ln}\n```text\n{L['abu_abdullah_lessons_1-5_raw.md'][ln - 1]}\n```")
    seed_local = ROOT / "learning/seed_development.jsonl"
    m1.append("\n## Local repository seed file\n`learning/seed_development.jsonl` sha256 `%s` (register hash `%s`): %s" % (shf(seed_local), REG_HASHES["learning/seed_development.jsonl"], "MATCH" if shf(seed_local) == REG_HASHES["learning/seed_development.jsonl"] else "DIFFERENT (local file differs from the public artifact)"))
    cp(seed_local, "M1/seed_development.jsonl")
    reg = json.loads((ROOT / "runtime/COURSE_RULE_REGISTRY_V08.json").read_text(encoding="utf-8"))
    cp(ROOT / "runtime/COURSE_RULE_REGISTRY_V08.json", "M1/COURSE_RULE_REGISTRY_V08.json")
    rules = reg.get("rules") if isinstance(reg, dict) else reg
    want = {"zone.downtrend", "zone.prior_low", "pattern.fakey", "volume.definition", "method.stop5"}
    ent = [r for r in (rules if isinstance(rules, list) else rules.values() if isinstance(rules, dict) else []) if isinstance(r, dict) and r.get("id") in want]
    w("M1/registry_entries_cited_by_the_register.json", json.dumps(ent, ensure_ascii=False, indent=1))
    m1.append("\nRegistry entries D, L, F, V, W (local `runtime/COURSE_RULE_REGISTRY_V08.json`, with their `source_ref` fields) are in `registry_entries_cited_by_the_register.json`: found %d of 5. They are the project's paraphrase, NOT original wording." % len(ent))
    register.append(("M1", "quoted phrases U and R (register quotes of 'msg 67' and 'msg 43' notes)", "NOT FOUND in any held source", "searched: lessons 1-5 transcripts, all Telegram export message texts", "the quotes come from lesson videos not held (or paraphrase); not reconstructed"))
    register.append(("M1", "Pasted markdown(20261128-221140).md v1", "MISSING", "not on disk", "closest held: lessons 1-5 transcripts (identity with the paste unverified)"))
    w("M1/M1_recovered.md", "\n".join(m1))

    def kw_item(tag, label, kws, note):
        md = [f"# {tag}: {label}\n", note + "\n", "Keyword hits below are TEXT MATCHES in the lessons 1-5 transcript (`abu_abdullah_lessons_1-5_raw.md`), NOT timestamp-verified: the transcript has no timestamps or slide markers, and no lesson boundary markers were found. Treat them as candidate context only.\n"]
        for kwd in kws:
            hits = []
            for i, l in enumerate(L["abu_abdullah_lessons_1-5_raw.md"], 1):
                for mm in re.finditer(re.escape(kwd), l):
                    hits.append((i, mm.start()))
            md.append(f"## '{kwd}': {len(hits)} hits; first 6")
            for i, off in hits[:6]:
                l = L["abu_abdullah_lessons_1-5_raw.md"][i - 1]
                md.append(f"- line {i} offset {off}: …{l[max(0, off - 260):off + 260]}…")
            md.append("")
        w(f"{tag}/{tag}_recovered.md", "\n".join(md))

    note_lv = "The lesson video, audio, slides and PDF named in the register are Telegram messages that appear in the export only as service stubs (see below) or are absent. They were not transcribed (no authorization)."
    stub = lambda ids: [(f"msg {i}", "lesson video/PDF message", f"result.json id {i}") for i in ids]
    # M2..M5: lesson-video messages are service stubs; record their export objects
    def stubs(tag, ids):
        recs = [msg_record(i, tag) for i in ids]
        w(f"{tag}/{tag}_lesson_message_stubs.json", json.dumps(recs, ensure_ascii=False, indent=1))
        for r in recs:
            register.append((tag, f"msg {r['g_id']}", "INACCESSIBLE (service stub)" if r.get("type") == "service" else "ABSENT" if not r["present_in_telegram_export"] else "PRESENT as ordinary message",
                             f"result.json id {r['g_id']}" + (f" dated {r.get('date')}" if r.get("date") else ""), "lesson video/slides/PDF content is not in the export; not transcribed"))
        return recs
    stubs("M2", [26]); stubs("M3", [7, 9]); stubs("M4", [43, 44, 45]); stubs("M5", [67])
    kw_item("M2", "lesson 2 (msg 26): correction, pivot confirmation, cross-frame veto, zone.downtrend", ["قمم وقيعان أدنى", "تصحيح", "هابط", "الاتجاه"], note_lv + " No explicit teacher definition of 'correction', 'pivot confirmation' or a cross-frame veto was located by text match; absence of a match is not absence of teaching.")
    kw_item("M3", "lesson 1 (msg 7) and PDF (msg 9): previous top/bottom, retest, invalidation, gap", ["القاع السابق", "قمة سابقة", "إعادة", "اختبار", "فجوة"], note_lv)
    kw_item("M4", "lesson 3 (msgs 43, 44, PDF 45): Fakey, engulfing, stop line, entry timing", ["الشمعة الأم", "الفيكي", "ابتلاع", "الفتيل", "خط الوقف"], note_lv)
    kw_item("M5", "lesson 4 (msg 67): relative volume, auction, >5% rejection", ["كميات", "فوليوم", "٥٪", "5%", "٣٪"], note_lv)
    for tag in ("M2", "M3", "M4", "M5"):
        register.append((tag, "lessons 1-5 transcript text (candidate context)", "PARTIAL (keyword candidates, no timestamps)", f"{tag}/{tag}_recovered.md", "text match only; lesson boundaries and timestamps not present in the held transcript"))
    # ---------------- messages by id
    messages_item("M4", [2263, 2429, 2454, 4086], "teacher context messages for the Fakey excerpt K (g#2263, 2429, 2454, 4086, cited in section §8.7)", (), stem="M4_context")
    messages_item("M5", [25123, 449], "teacher g#25123 (volume area / buying-candle low) and g#449 with context", (), stem="M5_context")
    messages_item("M6", [2137, 2367, 2482, 2697, 4036, 4039, 4218, 25823, 25826], "stop reference, first close, false-break confirmation, protective execution", (("lesson 6 stop demonstration", "lesson 6 and later are not held (no raw transcript, video not transcribed)", "not on disk"),))
    messages_item("M7", [4221, 4222, 4353, 5666, 3686, 3980, 7690, 1206, 1573, 22441, 22442, 22443, 22444, 22445], "targets, seller hierarchy, buffer", ())
    messages_item("M8", [10561, 10751, 10822], "Mod and member statements (author attribution)", (("Course B msgs 96, 98, 100 (Abu Madeleine)", "ids 96, 98 and 100 are absent from the group export; Course B is a different source that was never indexed", "not in result.json"),))
    # attribution discrepancy for M8
    register.append(("M8", "g#10561 authorship", "DISCREPANCY", "result.json id 10561", f"the register lists it as Mod; the export shows from='{M[10561].get('from')}' ({M[10561].get('from_id')}), not Mod ({MOD})"))
    # media near lesson messages
    media = [{"id": int(m["id"]), "date": m.get("date"), "file": m.get("file") or m.get("photo"), "media_type": m.get("media_type"), "file_name": m.get("file_name")} for m in tg["messages"] if m.get("media_type") in ("video_file", "voice_message")]
    w("M2/video_and_voice_messages_index.json", json.dumps({"videos_and_voices_in_export": media, "video_files_on_disk": sorted(p.name for p in (TG / "video_files").glob("*.MP4")), "note": "listed only; none transcribed; no mapping from the IMG_xxxx.MP4 names to lesson message ids is available"}, ensure_ascii=False, indent=1))
    register.append(("M2-M5", "28 MP4 files and 32 voice files on disk", "PRESENT, NOT TRANSCRIBED", "telegram/ChatExport_2026-11-28/video_files, voice_messages", "no transcription authorized; no id mapping for video files"))

    # ---------------- public artifact hash drift
    drift = ["# Public artifact versions: register hash vs local file vs historical commit\n", f"Register commit `{PUBLIC_COMMIT}` present locally: {subprocess.run(['git', 'cat-file', '-e', PUBLIC_COMMIT], cwd=ROOT).returncode == 0}\n",
             "| path | register sha256 (16) | local HEAD sha256 (16) | at register commit (16) | local = register |\n|---|---|---|---|---|"]
    for p, hh in REG_HASHES.items():
        loc = shf(ROOT / p) if (ROOT / p).exists() else None
        at = subprocess.run(["git", "show", f"{PUBLIC_COMMIT}:{p}"], cwd=ROOT, capture_output=True)
        atc = sha(at.stdout) if at.returncode == 0 else None
        drift.append(f"| `{p}` | {hh[:16]} | {(loc or 'absent')[:16]} | {(atc or 'unavailable')[:16]} | {loc == hh} |")
        register.append(("public artifact", p, "HASH MATCH" if loc == hh else "HASH DIFFERS or absent", f"local sha256 {loc}; register {hh}", f"at register commit: {atc}"))
        if (ROOT / p).exists():
            cp(ROOT / p, f"public_artifacts_local/{p}")
        if atc == hh and loc != hh:
            d = subprocess.run(["git", "diff", PUBLIC_COMMIT[:7], "HEAD", "--", p], cwd=ROOT, capture_output=True, text=True).stdout
            w(f"public_artifacts_local/{Path(p).name}.DRIFT.diff", d)
            lastc = git("log", "-3", "--format=%h %s", "--", p).strip()
            drift.append(f"\n`{p}`: identical to the register's hash at commit {PUBLIC_COMMIT[:7]}, then modified locally ({len(d.splitlines())} diff lines, file `{Path(p).name}.DRIFT.diff`); latest commits touching it:\n```\n{lastc}\n```")
            register[-1] = register[-1][:2] + ("LOCAL DRIFT (register version = commit 47a4136; local HEAD differs)", register[-1][3], f"diff exported; latest commits: {lastc.splitlines()[0] if lastc else ''}")
    w("public_artifacts_local/HASH_COMPARISON.md", "\n".join(drift))

    # ---------------- I1 to I4
    freeze = json.loads((LIVE / "window_freeze.json").read_text())
    from atie.loop import SYSTEM
    from atie.tools import TOOL_MENU
    sys_sha, tool_sha = sha(SYSTEM.encode()), sha(json.dumps(TOOL_MENU, sort_keys=True, ensure_ascii=False).encode())
    i1 = ["# I1: run commit, configuration, prompt, tool schema, retrieved Arabic units\n", f"- export commit `{head}`; run (ATIE-002A-LIVE-001) frozen commit `{freeze['git']['head']}`; tracked-dirty files at freeze: {freeze['git']['dirty_tracked_files']}",
          f"- `git diff {freeze['git']['head'][:7]} HEAD --stat` (code files only, below). System prompt sha256 now `{sys_sha}`; frozen `{freeze.get('system_prompt_sha256')}`: {'MATCH' if sys_sha == freeze.get('system_prompt_sha256') else 'DIFFERENT (see note)'}",
          f"- tool menu sha256 now `{tool_sha}`; frozen `{freeze.get('tool_menu_sha256')}`: {'MATCH' if tool_sha == freeze.get('tool_menu_sha256') else 'DIFFERENT (hash method may differ; the menu text is exported)'}",
          "- effective configuration as run: `window_freeze.json` field `config` (copied) and `effective_config.json` (default plus monitor on). Precedence: code defaults in `atie/config.py`; `validate_config` refuses loosening; the runner sets the cap and call ceiling from the authorization table and the monitor on for ATIE-002A ids; no environment override exists.",
          "- enabled trigger list: `monitor.wake_kinds` and `log_only_kinds` in `effective_config.json`.\n", "```diff\n" + git("diff", f"{freeze['git']['head'][:7]}", "HEAD", "--stat", "--", "atie", "core", "runtime")[:3000] + "\n```"]
    w("I1/I1_recovered.md", "\n".join(i1))
    w("I1/system_prompt.txt", SYSTEM); w("I1/tool_menu.json", json.dumps(TOOL_MENU, ensure_ascii=False, indent=1))
    from atie.config import ATIEConfig
    c = ATIEConfig(); c.monitor.enabled = c.monitor.wake_enabled = True
    w("I1/effective_config.json", c.to_json()); cp(LIVE / "window_freeze.json", "I1/window_freeze.json")
    got = {}
    T = [json.loads(l) for l in open(LIVE / "transcripts.jsonl", encoding="utf-8")]
    for t in T:
        for mm in t["messages"]:
            if mm["role"] == "user" and mm["content"].startswith("RESULTS:"):
                for it in json.loads(mm["content"][8:]):
                    r = it.get("result")
                    if isinstance(r, dict):
                        for u in r.get("results", []) or []:
                            if isinstance(u, dict) and "unit_id" in u:
                                got.setdefault(u["unit_id"], {"first_call": t["call"], "tick": t["tick"], "unit": u, "query": it.get("request")})
    libu = {u["id"]: u for u in units}
    arabic = [g for g in got.values() if g["unit"].get("authority") == "AA_ORIGINAL" and re.search("[؀-ۿ]", g["unit"].get("text", ""))]
    rows = []
    for g in arabic:
        u, lu = g["unit"], libu.get(g["unit"]["unit_id"], {})
        rows.append({"unit_id": u["unit_id"], "authority": u["authority"], "kind": u.get("kind"), "source": u.get("source"), "heading": u.get("heading"), "source_span": {"start": lu.get("start"), "end": lu.get("end")},
                     "answer_role": u.get("answer_role"), "for_rule_id": u.get("for_rule_id"), "score": u.get("score"), "first_delivered_in_call": g["first_call"], "tick": g["tick"], "request": g["query"],
                     "text": u["text"], "text_sha256": sha(u["text"].encode()), "equals_library_text": lu.get("text") == u["text"]})
    w("I1/retrieved_arabic_units.json", json.dumps(rows, ensure_ascii=False, indent=1))
    w("I1/retrieved_arabic_units.md", f"# The {len(rows)} verbatim Arabic units (AA_ORIGINAL) that reached the model in ATIE-002A-LIVE-001\n\nRetrieval version: `core/knowledge_loop.py` sha256 `{shf(ROOT / 'core/knowledge_loop.py')}`, library `units.jsonl` sha256 `{shf(LIB / 'units.jsonl')}`, commit `{head}`.\n\n" +
      "\n\n".join(f"## {r['unit_id']} ({r['authority']}, {r['source']}, span {r['source_span']}, call {r['first_delivered_in_call']})\n```text\n{r['text']}\n```" for r in rows))
    register.append(("I1", "14 retrieved Arabic unit bodies", "RECOVERED" if len(rows) == 14 else f"RECOVERED {len(rows)} (expected 14)", "I1/retrieved_arabic_units.json", "verbatim bodies, ids, authority, spans, retrieval version; 23 distinct units reached the model in total (9 non-Arabic or compilation)"))
    register.append(("I1", "system prompt, tool schema, effective configuration, freeze", "RECOVERED", "I1/", f"frozen commit {freeze['git']['head']}, prompt hash {'matches' if sys_sha == freeze.get('system_prompt_sha256') else 'differs'}"))

    def grep(p, pat, n=8):
        out = []
        for i, l in enumerate((ROOT / p).read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            if re.search(pat, l):
                out.append(i)
        return out[:n]
    i2 = {"entry qualification (mandatory rules, evidence, trigger verification, PTDP report)": [("atie/loop.py", r"def try_entry|C.entry_blockers|verify_trigger"), ("atie/contract.py", r"MANDATORY_FOR_ENTER|def entry_blockers"), ("core/rule_roles.py", r"V1_ENTRY")],
          "economic target derivation and R (gross, net, seller arithmetic)": [("atie/loop.py", r"OWNER_ECONOMIC_POLICY"), ("atie/economics.py", r"def reward_to_risk|seller_clearance_r"), ("atie/target_evidence.py", r"def verify_target_evidence")],
          "seller selection and clearance (buffer, equality)": [("atie/economics.py", r"seller_lo|seller_clearance_r"), ("core/rule_roles.py", r"zone.seller"), ("atie/loop.py", r"seller_zone")],
          "initial stop and stop distance": [("atie/replay.py", r"max_stop_pct|class PortfolioGuard"), ("runtime/ptdp.py", r"max_stop_pct|stop distance"), ("atie/config.py", r"max_stop_pct")],
          "fill recheck at the actual open": [("atie/loop.py", r"fills_refused_min_gross_rr_at_open|def process_bar"), ("runtime/ptdp.py", r"def redeem|max_entry_deviation_r")],
          "protective orders and stop handling": [("runtime/paper.py", r"def on_bar|stop"), ("atie/loop.py", r"pending_exits|account.on_bar")],
          "close-based invalidation": [("atie/monitor.py", r"INVALIDATION_REF|def _lifecycle"), ("atie/loop.py", r"held_close_below_stated_reference|watch_refs")],
          "position sizing": [("runtime/paper.py", r"def size_qty"), ("runtime/ptdp.py", r"def size_for_risk")]}
    md = ["# I2: file paths and line numbers (HEAD `%s`)\n" % head, "Public comparators practice/forward.py, practice/simulate.py and runtime/ptdp.py are not substitutes; the ATIE paths below are the local implementation. Whole files are in `code/`.\n",
          "**Seller clearance in ATIE:** the host does NOT enforce a seller-clearance rule. `atie/economics.py` computes `seller_clearance_r = (seller_lo - entry) / (entry - stop)` only when `seller_lo > entry` (strict inequality, no buffer), as arithmetic on the agent's own stated seller zone; the clearance judgement (zone.seller) is the agent's. The only mechanical economic gate is gross R >= 2.0 (OWNER_ECONOMIC_POLICY).\n"]
    for k, lst in i2.items():
        md.append(f"## {k}")
        for p, pat in lst:
            md.append(f"- `{p}` `/{pat}/` lines {grep(p, pat) if (ROOT / p).exists() else 'file absent'}")
    w("I2/I2_recovered.md", "\n".join(md)); register.append(("I2", "entry, target, seller, stop, fill recheck, protective orders, invalidation, sizing", "RECOVERED (paths and line numbers; files in code/)", "I2/I2_recovered.md", "seller clearance is not mechanically enforced by the host (stated explicitly)"))
    i3 = {"zone.downtrend role and mapping": [("core/rule_roles.py", r"zone.downtrend"), ("core/ai_decision_provider.py", r"_fact_htf_downtrend|zone.downtrend"), ("core/structural_trend.py", r"ESTABLISHED_DOWN")],
          "D-116 structure states, pivot confirmation": [("core/structural_trend.py", r"def |CONFIRM|confirm"), ("core/market_tools.py", r"def structure_label|structure")],
          "daily and hourly aggregation, causal cutoffs": [("core/deterministic_engine.py", r"def normalize_daily_bars|def aggregate_rth_60m_causal"), ("atie/replay.py", r"SessionFilteredMarket|can_decide")],
          "buyer zone lifecycle (areas, first close above, retest)": [("core/perception.py", r"def candidate_areas|first_close_above"), ("atie/area_history.py", r"def area_history")],
          "volume and auction handling": [("core/perception.py", r"auction|short_session_bar"), ("core/market_tools.py", r"volume")],
          "Fakey state transitions": [("core/perception.py", r"def mother_sequences|swept_low|low_not_broken|state")],
          "adjustment rules": [("core/deterministic_engine.py", r"adjust|split")], "session calendar": [("atie/calendar.py", r"EARLY_CLOSE|def in_session|NYSE")]}
    md = ["# I3: implementation locations (HEAD `%s`)\n" % head]
    for k, lst in i3.items():
        md.append(f"## {k}")
        for p, pat in lst:
            md.append(f"- `{p}` `/{pat}/` lines {grep(p, pat) if (ROOT / p).exists() else 'file absent'}")
    md.append("\n## Tests\n" + "\n".join(f"- `{p.relative_to(ROOT)}`" for p in sorted((ROOT / 'atie/tests').glob('test_*.py'))) + "\n- `core/test_knowledge_original_first.py`")
    w("I3/I3_recovered.md", "\n".join(md)); register.append(("I3", "downtrend mapping, structure, aggregation, zones, volume, Fakey, adjustment, calendar, tests", "RECOVERED (paths and line numbers; files and tests in code/)", "I3/I3_recovered.md", "'adjustment rules': see the grep result; a missing match means no such implementation was found"))
    md = ["# I4: event queue, wake scheduler, evidence store, attribution validation, decision logging\n", "- event queue and delivery: `atie/monitor.py`; wake scheduler: `atie/loop.py` `maybe_wake`; evidence store and attribution: `atie/loop.py` `Episode` use (`ep.candle_ids`, `ep.units`) and `atie/contract.py`; journal: `atie/journal.py`.",
          "- Symbol and timeframe attribution validator: evidence ids are checked against the candle ids shown that tick (`evidence ids not shown to the model this tick`), trigger bars are verified by `atie/report.py` `verify_trigger`; there is no separate symbol-vs-timeframe validator beyond candle ids that embed the frame.",
          f"- Sanitized, unsealed development trace (ATIE-002A-LIVE-001, exposed data 2026-11-25 to 12-02): `trace/`. Contents: {len(T)} calls with cutoff, tool requests, the market observations as delivered, knowledge results, replies; the journal; the decision-by-decision audit; ledger; citations; event ledger summary.",
          "- Gate vector and rejection reasons: no entry was proposed, so the PTDP gate and the entry gates were never reached in this run: there is no gate vector. Malformed-reply rejections are in the journal (`malformed_reply`). The offline dress rehearsal (synthetic fake client, real window) contains one accepted entry with its PTDP review (`artifacts/atie_002a_readiness/dress_rehearsal_run`, exported under `trace_offline_rehearsal/`).",
          "- No exam dataset, sealed file or protected partition is part of this trace."]
    w("I4/I4_recovered.md", "\n".join(md))
    for f in ("transcripts.jsonl", "journal.jsonl", "ATIE_001_DECISION_BY_DECISION_AUDIT.json", "budget_ledger.json", "citations.json", "ATIE_001_RESULTS.json", "window_freeze.json", "SHA256SUMS.txt"):
        cp(LIVE / f, f"trace/{f}")
    rh = ROOT / "artifacts/atie_002a_readiness/dress_rehearsal_run"
    for f in ("journal.jsonl", "ptdp/ptdp_journal.jsonl"):
        if (rh / f).exists():
            cp(rh / f, f"trace_offline_rehearsal/{f}")
    for p in (ROOT / "artifacts/atie_002a_readiness").glob("*.json"):
        cp(p, f"trace_offline_rehearsal/{p.name}")
    register.append(("I4", "event queue, wake scheduler, evidence store, validator, decision logging files", "RECOVERED", "code/atie/*.py", "no separate symbol-timeframe validator: stated explicitly"))
    register.append(("I4", "sanitized development trace", "RECOVERED (private; contains vendor market observations as shown to the model)", "trace/", "no gate vector exists (no entry proposed); no exam datasets"))

    # ---------------- code, tests, docs, snapshot
    keep = ["atie", "core", "runtime/ptdp.py", "runtime/paper.py", "runtime/ptdp_protocols.json", "runtime/COURSE_RULE_REGISTRY_V08.json", "docs/atie", "docs/knowledge_assurance", "docs/governance", "docs/RISK_POLICY.md", "docs/PRE_TRADE_DECISION_PROTOCOL.md",
            "docs/BENCHMARK_PARTITION.md", "docs/EXPERIMENT_FREEZE.md", "AGENTS.md", "MASTER_MISSION.md", "METHODOLOGY_INTEGRITY_POLICY.md", "DECISION_LOG.md", "registries/knowledge_assurance/TRACEABILITY_SUMMARY.json", "registries/knowledge_assurance/NAMED_RULE_LEXICAL_FLOOR.json",
            "registries/knowledge_assurance/SOURCE_INVENTORY.json", "scripts/atie_002a_readiness.py", "scripts/atie_002a_dress_rehearsal.py", "scripts/ka_register.py", "docs/export"]
    for k in keep:
        s = ROOT / k
        if s.is_dir():
            for f in s.rglob("*"):
                if f.is_file() and "__pycache__" not in f.parts and not f.is_symlink() and f.suffix in (".py", ".md", ".json", ".txt", ".jsonl"):
                    if any(b in f.as_posix() for b in ("exam_data", "eval_set", "sealed")):
                        continue
                    cp(f, f"code/{f.relative_to(ROOT)}")
        elif s.exists():
            cp(s, f"code/{k}")
    cp(REG_IN, "source_register_input/TL_INT_48_CONFIDENTIAL_SOURCE_REGISTER.md")
    # secrets scan over everything staged
    bad = []
    for f in OUT.rglob("*"):
        if f.is_file() and f.suffix in (".py", ".md", ".json", ".jsonl", ".txt"):
            t = f.read_text(encoding="utf-8", errors="ignore")
            if re.search(r"sk-[A-Za-z0-9]{20,}|Bearer [A-Za-z0-9\-_\.]{20,}|DEEPSEEK_API_KEY\s*=\s*\S+|api[_-]?key\"?\s*[:=]\s*\"[A-Za-z0-9]{16,}", t):
                bad.append(str(f.relative_to(OUT)))
    if bad:
        raise SystemExit("credential-like strings found, export aborted: " + str(bad))
    # register
    rg = ["# Source completeness register (TL-INT-48 register M1 to M8, I1 to I4)\n", f"Export commit `{head}` (local, not pushed). Generated by `scripts/export_examiner_sources.py`. PRIVATE: for the independent examiner, not the examination candidate and not the public repository. This register holds ids, statuses, paths and hashes only; the recovered Arabic wording is in the per-item folders of the zip.\n",
          "Authorship labels: **Abu Abdullah** = Telegram sender `user661343880` or the owner-supplied lessons 1-5 transcript; **Mod** = `user5812938037` ('Mod .'); everything else is a group member; project registries, taxonomies and the 23-lesson collection are compilations, never his words.\n",
          "| item | source | status | where | note |\n|---|---|---|---|---|"]
    for it, s_, st, wh, nt in register:
        rg.append(f"| {it} | {s_} | {st} | {str(wh).replace('|', '/')} | {str(nt).replace('|', '/')} |")
    cnt = {}
    for _, _, st, _, _ in register:
        k = st.split(" (")[0]
        cnt[k] = cnt.get(k, 0) + 1
    rg.append("\n## Summary\n" + "\n".join(f"- {k}: {v}" for k, v in sorted(cnt.items())))
    rg.append("\n## Explicitly missing or inaccessible\n- Owner transcript `Pasted markdown(20261128-221140).md` v1 (M1): not on disk.\n- Lesson videos, slides and PDFs (msgs 7, 9, 26, 43, 44, 45, 67): service stubs in the export; 28 MP4 and 32 voice files on disk are not mapped to them and were not transcribed (no authorization).\n- Course B msgs 96, 98, 100 (M8) and lesson 6 stop demonstration (M6): absent / not held.\n- Teacher timestamps for M2 to M5: the held lessons 1-5 transcript has none.\n- Gate vector for ATIE-002A-LIVE-001: none exists (no entry proposed).\n- Independent reference answers and protected examinations: excluded by design.\n")
    rg.append("## Notes for the examiner\n- g#10561 is shown by the export as written by a group member, not Mod. g#4221 is a group member's question; g#4222 is the teacher's answer.\n- Registry paraphrases (D, L, F, V, W) are the project's wording, not the teacher's.\n- Public artifact hashes: see `public_artifacts_local/HASH_COMPARISON.md`.\n- Vendor market observations appear in `trace/` exactly as shown to the model; confirm the data licence before sharing outside the examiner.")
    reg_text = "\n".join(rg)
    w("SOURCE_COMPLETENESS_REGISTER.md", reg_text)
    snap = ROOT / "docs/export/CURRENT_POLICY_AND_IMPLEMENTATION_SNAPSHOT.md"
    cp(snap, "CURRENT_POLICY_AND_IMPLEMENTATION_SNAPSHOT.md"); cp(ROOT / "docs/export/snapshot_manifest.json", "snapshot_manifest.json")
    w("README_PRIVATE.md", "# TradingLab examiner source export (PRIVATE)\n\nFor the independent examiner of TL-INT-48 only. Contains: SOURCE_COMPLETENESS_REGISTER.md, CURRENT_POLICY_AND_IMPLEMENTATION_SNAPSHOT.md, per-item folders M1..M8 and I1..I4 (recovered Arabic wording with provenance), code/ (implementation, tests, policies), trace/ (sanitized development trace), public_artifacts_local/ (hash comparison). Excludes credentials, protected examinations, sealed data and reference answers. No policy was changed, no inference was paid for, nothing was transcribed.\n")
    (ROOT / "docs/export/SOURCE_COMPLETENESS_REGISTER.md").write_text(reg_text, encoding="utf-8")
    # manifest and zip
    files = sorted(f for f in OUT.rglob("*") if f.is_file())
    (OUT / "MANIFEST.sha256").write_text("\n".join(f"{shf(f)}  {f.relative_to(OUT)}" for f in files if f.name != "MANIFEST.sha256") + "\n")
    z = OUT.parent / "TRADINGLAB_EXAMINER_SOURCE_EXPORT.zip"
    with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED) as zf:
        for f in sorted(OUT.rglob("*")):
            if f.is_file():
                zf.write(f, "TRADINGLAB_EXAMINER_SOURCE_EXPORT/" + str(f.relative_to(OUT)))
    print(json.dumps({"zip": str(z), "bytes": z.stat().st_size, "files": len(files), "register_rows": len(register), "status_counts": cnt}, indent=1))


main()
