#!/usr/bin/env python3
"""Integrity checks and manifest for the D-132 acquisition. Counts and hashes only: no return, no outcome.

Per-file hashes (which name universe tickers) stay private beside the data. The committed manifest holds
aggregates and one combined hash per partition.
"""
from __future__ import annotations

import hashlib
import json
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import acquire_volume_study as A  # noqa: E402

MANIFEST = Path(__file__).resolve().parents[1] / "registries" / "volume_study_data_manifest.json"


def combined(entries):
    return hashlib.sha256("".join(f"{k} {v}\n" for k, v in sorted(entries.items())).encode()).hexdigest()


def day_of(t):
    return datetime.fromtimestamp(t, A.ET).date().isoformat()


def verify(out=A.OUT):
    import pyarrow.parquet as pq
    out = Path(out)
    checkpoint = A.load_checkpoint(out)
    universe = json.loads((out / "universe.json").read_text())
    assets, actions, later = A.load_reference(out)
    calendar = {d["date"]: d for d in A.read_gz(out / "reference" / "calendar.json.gz")}
    close_at = {d: int(c["close"][:2]) * 60 + int(c["close"][-2:]) for d, c in calendar.items()}
    expected = {d: (m - 570) // 5 for d, m in close_at.items()}              # regular-session 5-minute bars
    planned = {f"daily/{u[0]}/{u[1]}.parquet" for u in A.daily_units(A.candidates(assets, actions, later))}
    planned |= {f"intraday/{u[0]}/{u[1]}.parquet" for u in A.intraday_units(universe)}

    wanted = {u[2][0] for u in A.intraday_units(universe)}      # keeps memory small: daily facts for these only

    parts, problems = {}, {"missing_files": sorted(planned - set(checkpoint)), "hash_mismatch": [],
                           "unreadable": [], "unplanned_files": []}
    daily_volume, intraday, last_close, closing = {}, {}, {}, {"bars_at_close_time": 0, "bars_after_it": 0}
    peak, first_bar, at_close = {}, {}, {}
    on_disk = {p.relative_to(out).as_posix() for p in out.glob("*/*/*.parquet")}
    problems["unplanned_files"] = sorted(on_disk - planned)
    for key in sorted(planned & set(checkpoint)):
        kind, period, _ = key.split("/")
        path = out / key
        if not path.exists() or A.sha(path) != checkpoint[key]["sha256"]:
            problems["hash_mismatch"].append(key)
            continue
        p = parts.setdefault(f"{kind}/{period}", {"files": 0, "rows": 0, "bytes": 0, "hashes": {}, "symbols": set(),
                                                  "first": "9999", "last": "0000", "outside_partition": 0,
                                                  "non_session_rows": 0, "invalid_bars": 0, "duplicate_rows": 0})
        d = pq.read_table(path).to_pydict()
        p["files"] += 1
        p["rows"] += len(d["t"])
        p["bytes"] += path.stat().st_size
        p["hashes"][key] = checkpoint[key]["sha256"]
        if len(d["t"]) != checkpoint[key]["rows"]:
            problems["unreadable"].append(key)
        lo, hi = (A.DAILY if kind == "daily" else A.INTRADAY)[period]
        seen = set()
        for s, t, o, h, l, c, v in zip(d["symbol"], d["t"], d["o"], d["h"], d["l"], d["c"], d["v"]):
            day = day_of(t)
            p["symbols"].add(s)
            p["first"], p["last"] = min(p["first"], day), max(p["last"], day)
            p["outside_partition"] += not lo <= day <= hi
            p["non_session_rows"] += day not in calendar
            p["invalid_bars"] += not (0 < l <= min(o, c) and max(o, c) <= h and v >= 0)
            p["duplicate_rows"] += (s, t) in seen
            seen.add((s, t))
            if kind == "daily":
                if s in wanted:
                    daily_volume[(s, day)] = v
                    last_close[(s, day)] = (o, c)
            elif day in calendar:
                local = datetime.fromtimestamp(t, A.ET)
                minute = local.hour * 60 + local.minute
                if minute == 570:
                    first_bar[(s, day)] = v
                if minute == close_at[day]:
                    at_close[(s, day)] = v
                if minute < close_at[day]:
                    if minute != 570:
                        peak[(s, day)] = max(peak.get((s, day), 0), v)
                    n, total = intraday.get((s, day), (0, 0))
                    intraday[(s, day)] = (n + 1, total + v)
                else:
                    closing["bars_at_close_time" if minute == close_at[day] else "bars_after_it"] += 1

    # completeness: every session of every quarter in which a symbol is in the universe, and daily data exists
    complete = {}
    for name, first, last, _, _ in A.quarters():
        sessions = [d for d in calendar if first <= d <= last]
        members = universe[name]["picked"] + ["SPY"]
        c = {"member_sessions_expected": 0, "with_daily_bar": 0, "no_intraday_despite_daily": 0, "full": 0,
             "short_1_to_3_bars": 0, "short_more": 0, "over_full": 0, "members_with_no_daily_bar_all_quarter": 0}
        for s in members:
            traded = [d for d in sessions if (s, d) in daily_volume]
            c["member_sessions_expected"] += len(sessions)
            c["with_daily_bar"] += len(traded)
            c["members_with_no_daily_bar_all_quarter"] += not traded
            for d in traded:
                n = intraday.get((s, d), (0, 0))[0]
                if not n:
                    c["no_intraday_despite_daily"] += 1
                elif n == expected[d]:
                    c["full"] += 1
                elif n > expected[d]:
                    c["over_full"] += 1
                elif expected[d] - n <= 3:
                    c["short_1_to_3_bars"] += 1
                else:
                    c["short_more"] += 1
        complete[name] = c

    def share_above(marked):
        keys = [k for k in marked if peak.get(k)]
        return round(sum(marked[k] > peak[k] for k in keys) / len(keys), 4) if keys else None

    closing["share_of_stock_days_close_bar_exceeds_every_other_regular_bar"] = share_above(at_close)
    closing["share_of_stock_days_0930_bar_exceeds_every_other_regular_bar"] = share_above(first_bar)

    ratios = sorted(total / daily_volume[k] for k, (_, total) in intraday.items() if daily_volume.get(k))
    volume = {"stock_days": len(ratios), "no_daily_bar": sum(1 for k in intraday if k not in daily_volume),
              "regular_to_daily_ratio_p01_p50_p99": [round(ratios[int(q * (len(ratios) - 1))], 3) for q in (.01, .5, .99)],
              "above_1_01": sum(r > 1.01 for r in ratios)}

    members = {s for q in universe.values() for s in q["picked"]}
    splits = {"checked": 0, "visible_in_unadjusted_prices": 0, "not_visible": 0}
    days = sorted(calendar)
    for kind in ("forward_splits", "reverse_splits"):
        for a in actions.get(kind, []):
            s, ex = a.get("symbol"), a.get("ex_date")
            if s not in members or (s, ex) not in last_close or ex not in calendar or days.index(ex) == 0:
                continue
            before = last_close.get((s, days[days.index(ex) - 1]))
            rate = float(a["new_rate"]) / float(a["old_rate"])
            if not before or 0.8 < rate < 1.25:
                continue
            observed = before[1] / last_close[(s, ex)][0]
            splits["checked"] += 1
            splits["visible_in_unadjusted_prices" if abs(observed / rate - 1) < 0.25 else "not_visible"] += 1

    fingerprints = {}
    for s in members:
        key = tuple((d, daily_volume[(s, d)]) for d in days if (s, d) in daily_volume)
        fingerprints.setdefault(key, []).append(s)

    delisted = {a.get(k) for kind, k in (("cash_mergers", "acquiree_symbol"), ("stock_mergers", "acquiree_symbol"),
                                         ("stock_and_cash_mergers", "acquiree_symbol"), ("worthless_removals", "symbol"))
                for a in actions.get(kind, [])}
    survivorship = {
        "distinct_universe_symbols": len(members),
        "not_in_provider_asset_lists": len(members - set(assets)),
        "inactive_in_asset_lists": sum(assets.get(s, {}).get("status") == "inactive" for s in members),
        "with_merger_or_removal_record_in_period": len(members & delisted),
        "with_no_daily_bar_after_2023_09": sum(not any((s, d) in daily_volume for d in days if d >= "2023-10-01")
                                               for s in members),
        "known_delisted_probe_in_candidates": {s: s in set(A.candidates(assets, actions, later))
                                               for s in ("TWTR", "SIVB", "ATVI")},
        "known_delisted_probe_has_daily_data": {s: any(s in p["symbols"] for n, p in parts.items() if n.startswith("daily"))
                                                for s in ("TWTR", "SIVB", "ATVI")},
        "limit": "A company missing from both asset lists and every corporate-action record cannot be found.",
    }

    private = {f"{k}": h for p in parts.values() for k, h in p["hashes"].items()}
    private.update({p.relative_to(out).as_posix(): A.sha(p) for p in (out / "reference").glob("*.json.gz")})
    private["universe.json"] = A.sha(out / "universe.json")
    (out / "file_hashes.json").write_text(json.dumps(private, indent=1, sort_keys=True))

    manifest = {
        "decision": "D-132",
        "generated_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "source": "Alpaca market data, feed=sip, adjustment=raw, asof=- (ticker as traded); free Basic plan",
        "roles": {"warmup2020": "warm-up", "2021": "development", "2022": "validation", "2023": "historical reserve"},
        "universe_rule": (A.screen.__doc__ or "").strip() + f" Top {A.N_PICK} by median absolute daily change; "
                         f"median close >= {A.MIN_PX}, median traded value >= {A.MIN_DV:.0f}, >= {A.MIN_BARS} bars.",
        "partitions": {name: {**{k: v for k, v in p.items() if k not in ("hashes", "symbols")},
                              "symbols": len(p["symbols"]), "combined_sha256": combined(p["hashes"])}
                       for name, p in sorted(parts.items())},
        "universe": {q: {"picked": len(v["picked"]), "passing_filters": v["passing"],
                         "not_in_asset_lists": len(v["not_in_asset_lists"])} for q, v in sorted(universe.items())},
        "corporate_action_records_2020_06_to_2023": {k: len(v) for k, v in sorted(actions.items())},
        "tickers_named_after_2023": len(later),
        "completeness_by_quarter": complete,
        "intraday_vs_daily_volume": volume,
        "splits": splits,
        "closing_bars": closing,
        "identical_daily_series_groups": sum(len(v) > 1 for v in fingerprints.values()),
        "survivorship": survivorship,
        "file_problems": {k: len(v) for k, v in problems.items()},
        "private_file_hash_list_sha256": A.sha(out / "file_hashes.json"),
        "total_bytes": sum(f.stat().st_size for f in out.rglob("*") if f.is_file()),
        "free_disk_gb_after": round(shutil.disk_usage(out).free / 1e9, 2),
    }
    (out / "problems.json").write_text(json.dumps(problems, indent=1))
    return manifest


if __name__ == "__main__":
    result = verify()
    MANIFEST.write_text(json.dumps(result, indent=1) + "\n")
    print(json.dumps({k: result[k] for k in ("file_problems", "splits", "intraday_vs_daily_volume", "survivorship",
                                              "identical_daily_series_groups", "total_bytes", "free_disk_gb_after")}, indent=1))
