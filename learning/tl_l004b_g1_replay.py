"""TL-L004B-G1 Phase A: Zero-cost offline gateway replay.
Replays all 73 recorded turns from TL-L004B without modifying frozen sources
or making any inference requests.
"""
import json
import re
import sys
from collections import Counter
from pathlib import Path

LEARNING_DIR = (Path.home() / "TradingLab-Training/research-code/learning")
if str(LEARNING_DIR) not in sys.path:
    sys.path.insert(0, str(LEARNING_DIR))

from tl_l003 import unique_object
from tl_l004a3 import decode as base_decode

RUN_DIR = (Path.home() / "TradingLab-Training/experiments/TL-L004B-20261206T071459445137")
OUT_DIR = (Path.home() / "TradingLab-Training/experiments/TL-L004B-G1-PhaseA-Replay")

MAX_TOKENS = 4096
TERMINAL_TOKEN_IDS = [200010, 200006]  # <|end_message|><|content_model_end_sampling|>
TERMINAL_SUFFIX = "<|end_message|><|content_model_end_sampling|>"


def decode_g1(msg, term, sampled_tokens, symbols=None):
    """Strict terminal-envelope recovery layered over frozen tl_l004a3.decode."""
    # Preserve existing correctly parsed responses untouched.
    req, status = base_decode(msg, term, symbols)
    if status == "parsed":
        return req, status, "preserved_parsed"

    # Guardrail 1: Only recover when original renderer reported malformed termination.
    norm_term = str(getattr(term, "value", term)).lower().split(".")[-1]
    if norm_term != "malformed" or status != "termination":
        return None, status, f"ineligible_status:{status}:{norm_term}"

    # Guardrail 2: Reject turns that exhausted the 4,096-token allowance.
    if not isinstance(sampled_tokens, list) or len(sampled_tokens) >= MAX_TOKENS:
        return None, "termination", "rejected_token_limit_exhausted"

    # Guardrail 3: Raw token stream AND decoded string must end with exact terminal envelope.
    if sampled_tokens[-2:] != TERMINAL_TOKEN_IDS:
        return None, "termination", "rejected_missing_terminal_token_ids"

    raw_text = msg.get("content") if isinstance(msg, dict) else None
    if not isinstance(raw_text, str) or not raw_text.rstrip().endswith(TERMINAL_SUFFIX):
        return None, "termination", "rejected_missing_terminal_suffix"

    # Guardrail 4: Strip thinking blocks and extract the final terminal model payload
    # without crossing intermediate <|message_model|> or <|end_message|> tags.
    without_thinking = re.sub(
        r"<\|content_thinking\|>.*?<\|end_message\|>",
        "",
        raw_text,
        flags=re.DOTALL,
    )
    match = re.search(
        r"<\|message_model\|>((?:(?!<\|message_model\|>|<\|end_message\|>).)*)<\|end_message\|><\|content_model_end_sampling\|>\s*$",
        without_thinking,
        flags=re.DOTALL,
    )
    if not match:
        return None, "termination", "rejected_missing_terminal_model_block"

    payload_text = match.group(1).strip()

    # Guardrail 5: Exactly one valid JSON object, zero JSON repair.
    try:
        decoder = json.JSONDecoder(object_pairs_hook=unique_object)
        obj, end_idx = decoder.raw_decode(payload_text)
        if payload_text[end_idx:].strip() != "":
            return None, "termination", "rejected_trailing_content"
        if not isinstance(obj, dict):
            return None, "termination", "rejected_non_object_json"
    except (ValueError, TypeError):
        return None, "termination", "rejected_invalid_json"

    # Guardrail 6: Must pass exact frozen tl_l004a3.decode tool schema & controller validation.
    recovered_req, recovered_status = base_decode({"content": payload_text}, "stop_sequence", symbols)
    if recovered_req is None or recovered_status != "parsed":
        return None, "termination", f"rejected_schema:{recovered_status}"

    return recovered_req, "parsed", "recovered_terminal_envelope"


def main():
    fixtures = {ep["id"]: set(ep["market"].keys()) for ep in json.loads((RUN_DIR / "fixtures.json").read_text())}
    actions = [json.loads(line) for line in (RUN_DIR / "actions.jsonl").read_text().splitlines() if line.strip()]
    assert len(actions) == 73, f"Expected 73 actions, got {len(actions)}"

    counts = Counter()
    details = []
    preserved_parsed = 0
    recovered_renderer = 0
    rejected_truncated = 0
    rejected_recovery_attempts = 0
    false_acceptances = 0
    regressed_parsed = 0

    for row in actions:
        ep = row["episode"]
        turn = row["turn"]
        old_status = row["parse_status"]
        old_req = row["request"]
        symbols = fixtures[ep]
        token_count = len(row["sampled_tokens"])

        new_req, new_status, reason = decode_g1(
            msg=row["message"],
            term=row["termination"],
            sampled_tokens=row["sampled_tokens"],
            symbols=symbols,
        )
        counts[reason] += 1

        if old_status == "parsed":
            if new_status == "parsed" and new_req == old_req:
                preserved_parsed += 1
            else:
                regressed_parsed += 1
        else:
            if new_status == "parsed":
                if token_count >= MAX_TOKENS or new_req is None:
                    false_acceptances += 1
                else:
                    recovered_renderer += 1
            elif reason == "rejected_token_limit_exhausted":
                rejected_truncated += 1
            else:
                rejected_recovery_attempts += 1

        details.append({
            "episode": ep,
            "turn": turn,
            "old_status": old_status,
            "new_status": new_status,
            "tokens": token_count,
            "reason": reason,
            "recovered_request": new_req if old_status != "parsed" else None,
        })

    acceptance_passed = (
        len(actions) == 73
        and preserved_parsed == 68
        and regressed_parsed == 0
        and recovered_renderer == 3
        and rejected_truncated == 2
        and rejected_recovery_attempts == 0
        and false_acceptances == 0
    )

    report = {
        "experiment": "TL-L004B-G1-PhaseA",
        "source_run": str(RUN_DIR),
        "total_turns_replayed": len(actions),
        "existing_parsed_preserved": f"{preserved_parsed}/68",
        "existing_parsed_regressed": regressed_parsed,
        "recoverable_renderer_failures": f"{recovered_renderer}/3",
        "truncated_responses_rejected": f"{rejected_truncated}/2",
        "rejected_recovery_attempts": rejected_recovery_attempts,
        "new_false_acceptances": false_acceptances,
        "total_valid_parsed_after_replay": f"{preserved_parsed + recovered_renderer}/73",
        "inference_requests": 0,
        "expenditure_usd": 0.0,
        "acceptance_passed": acceptance_passed,
        "reason_counts": dict(counts),
        "non_parsed_turn_audit": [d for d in details if d["old_status"] != "parsed"],
    }

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out_file = OUT_DIR / "phase_a_replay_report.json"
    out_file.write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))
    assert acceptance_passed, "Phase A acceptance criteria failed!"


if __name__ == "__main__":
    main()
