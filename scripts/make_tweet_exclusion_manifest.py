#!/usr/bin/env python3
"""Write ~/TradingLab_Data/manifests/tweet_exclusions_v1.json (salted sha256 of exam/benchmark-exposed tweet ids).
Input: a text or JSON file with the exposed tweet ids, supplied by the owner or an authorised step. The ids themselves are
not stored in the manifest. Usage: make_tweet_exclusion_manifest.py exposed_ids.txt"""
import hashlib, json, re, secrets, sys
from pathlib import Path

src = Path(sys.argv[1]).read_text()
ids = sorted(set(re.findall(r"\d{10,}", src)))
if not ids:
    sys.exit("no tweet ids found")
salt = secrets.token_hex(16)
out = Path.home() / "TradingLab_Data/manifests/tweet_exclusions_v1.json"
out.write_text(json.dumps({"schema": "tweet_exclusions_v1", "salt": salt, "count": len(ids),
                           "excluded_tweet_id_hashes": [hashlib.sha256(f"{salt}:{i}".encode()).hexdigest() for i in ids]}))
print("wrote", out, "ids:", len(ids))
