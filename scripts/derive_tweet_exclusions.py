#!/usr/bin/env python3
"""TL-ISSUE-001: derive the exam-exposure exclusion list for Abu Abdullah's tweets from LOCAL records, fail closed.
Writes ~/TradingLab_Data/manifests/tweet_exclusions_v1.json (salted sha256 of tweet ids only) and a counts-only report.

Exposure rules (a tweet is excluded if ANY holds):
 1. one of its chart images is in the X split manifest (TradingLab_X_split_v71.json) with split exam_candidate, sealed_candidate or development
 2. it shares a conversation group with such an image
 3. it replies to or quotes an excluded tweet, or is replied to / quoted by one
 4. its id or an id of its group appears in a local non-sealed registry/benchmark record (regex scan of ids; text never printed)
 5. its media filename appears in an excluded split record
Only tweets whose chart images are all `learning` split, or tweets without images, can be indexed. Nothing sealed is opened: paths
containing sealed, B003, private, eval_set or answer are skipped by name."""
from __future__ import annotations

import hashlib
import json
import re
import secrets
from collections import Counter, defaultdict
from pathlib import Path

HOME = Path.home()
ROOT = Path(__file__).resolve().parents[1]
DATA = HOME / "TradingLab_Data"
SPLIT = DATA / "manifests/TradingLab_X_split_v71.json"
TWEETS = next(iter(sorted((HOME / "Downloads").glob("twitter-UserTweets-*.json"))))
EXCLUDED_SPLITS = {"exam_candidate", "sealed_candidate", "development"}
SKIP = re.compile(r"sealed|b003|private|eval_set|answer", re.I)
ID = re.compile(r"(?<!\d)1\d{17,18}(?!\d)")


def main():
    tweets = json.loads(TWEETS.read_text())
    split = json.loads(SPLIT.read_text())["records"]
    by_id = {str(t["id"]): t for t in tweets}
    bad_files, bad_groups, bad_tids = set(), set(), set()
    for r in split:
        if r.get("split") in EXCLUDED_SPLITS:
            bad_files.add(Path(r.get("filename") or "").stem)
            bad_groups.add(str(r.get("group")))
            bad_tids |= {str(x) for x in r.get("tweet_ids", [])}
    r1 = set(bad_tids)
    # media filenames per tweet
    def files_of(t):
        out = set()
        for m in (t.get("media") or []):
            u = m if isinstance(m, str) else (m.get("url") or m.get("media_url_https") or json.dumps(m))
            out |= set(re.findall(r"/media/([\w\-]+)", str(m if isinstance(m, str) else json.dumps(m))))
        return out
    r5 = {tid for tid, t in by_id.items() if files_of(t) & bad_files}
    r2 = {tid for tid in by_id if tid in bad_groups}
    all_split_stems = {Path(r.get("filename") or "").stem for r in split}
    r6 = {tid for tid, t in by_id.items() if t.get("media") and not (files_of(t) & all_split_stems)}   # image tweets of unknown split: uncertain, excluded
    # conversation links
    def refs(t):
        out = set()
        for k in ("in_reply_to", "retweeted_status", "quoted_status"):
            v = t.get(k)
            if isinstance(v, dict):
                out |= {str(v.get("id"))}
            elif v:
                out |= {str(v)}
        return out
    seed = r1 | r2 | r5 | r6
    r3 = {tid for tid, t in by_id.items() if refs(t) & seed} | {tid for tid in seed for x in [by_id.get(tid)] if x for tid in refs(x) if tid in by_id}
    # 4 local registries and non-sealed benchmark records (ids only, never printed)
    scanned, found4 = 0, set()
    pats = [(ROOT / "registries", "*.json"), (ROOT / "research", "**/*.json"), (DATA / "benchmarks", "**/*.json"), (DATA / "experiments", "**/*.json")]
    for base, pat in pats:
        for p in base.glob(pat):
            if SKIP.search(str(p)) or p.stat().st_size > 60_000_000:
                continue
            scanned += 1
            try:
                for m in ID.findall(p.read_text(errors="ignore")):
                    if m in by_id or m in bad_groups:
                        found4.add(m)
            except OSError:
                pass
    r4 = found4
    excluded = seed | r3 | r4
    # the manifest hashes tweet ids; salt is fresh
    salt = secrets.token_hex(16)
    (DATA / "manifests/tweet_exclusions_v1.json").write_text(json.dumps({
        "schema": "tweet_exclusions_v1", "salt": salt, "count": len(excluded),
        "excluded_tweet_id_hashes": [hashlib.sha256(f"{salt}:{i}".encode()).hexdigest() for i in sorted(excluded)],
        "rules": "see scripts/derive_tweet_exclusions.py"}))
    has_img = {tid for tid, t in by_id.items() if t.get("media")}
    in_split = {tid for r in split for tid in map(str, r.get("tweet_ids", []))}
    rep = {"tweets_total": len(tweets), "tweets_with_media": len(has_img), "split_records": len(split), "split_counts": dict(Counter(r["split"] for r in split)),
           "excluded_by_rule": {"1_image_in_excluded_split": len(r1 & set(by_id)), "2_group_of_excluded_image": len(r2), "3_conversation_link": len(r3), "4_named_in_local_non_sealed_record": len(r4), "5_media_filename_in_excluded_split": len(r5), "6_image_tweet_not_in_split_manifest_uncertain": len(r6)},
           "excluded_total": len(excluded & set(by_id)), "eligible_to_index_before_length_and_retweet_filters": len(tweets) - len(excluded & set(by_id)),
           "tweets_with_media_not_found_in_split_manifest_by_tweet_id": len(has_img - in_split),
           "local_record_files_scanned_for_ids": scanned, "skipped_by_name": "sealed|B003|private|eval_set|answer"}
    (ROOT / "registries/tweet_exclusion_derivation.json").write_text(json.dumps(rep, indent=1))
    print(json.dumps(rep, indent=1))


if __name__ == "__main__":
    main()
