# TL-ISSUE-003 handover for DeepSeek independent verification

Branch `tl-issue-003/role-aware-contract` (local, not pushed), base 32bf1d0. Development stopped. Read `TL_ISSUE_003_ROOT_CAUSE_REMEDIATION.md`, `..._ROLE_AWARE_CONTRACT.md`, the registry JSON and replay results first.

Reproduce (all offline):
```
cd ~/TradingLab-Training/wt_tl_issue_003
PYTHONDONTWRITEBYTECODE=1 ~/TradingLab-Training/.venv/bin/python -m unittest core.test_role_aware_contract
PYTHONDONTWRITEBYTECODE=1 ~/TradingLab-Training/.venv/bin/python -m unittest discover -s core -p "test_*.py" -t .
PYTHONDONTWRITEBYTECODE=1 ~/TradingLab-Training/.venv/bin/python scripts/tl_issue_003_offline_replay.py
```
(`runtime/exam_data` in the worktree is an ignored symlink to the main checkout, needed by the runtime suite, never committed.)

Please check independently:
1. Role assignments in the registry against the source, especially `method.stop` (ENGINEERING_READING_OPEN_POINT), `zone.prior_high`, `volume.below`, and that `volume.definition` is truly non-mandatory.
2. The owner restrictions `zone.downtrend` and `zone.seller` are labelled OWNER_ENGINEERING_RESTRICTION, not teacher rules.
3. The host-verified absence rule: an unlisted disqualifier counts as absent only when a host fact says "clear". Is that acceptable, or should it be listed explicitly?
4. The E03 flip in replay A2 (MET on a DISQUALIFIER is invalid). Confirm it is a vocabulary artefact and that strictness is the right call.
5. Uncertainty ordering (confirmed disqualifier, then unresolved gives ABSTAIN, then NOT_MET gives NO_TRADE), especially the pilot A02-A05 shape (pattern NOT_MET with undetermined HTF now ABSTAIN).
6. Semantic support of citations, which the gate does not check.
7. Try to bypass the gate: the 20-mutation battery and `core/test_role_aware_contract.py` are the starting point.

Known limits: no live evidence; the ten buyer-zone false positives are not claimed fixed; the frozen 9,000 bound cannot hold the role-aware prompt (fails closed); a model-level validation needs a separate owner authorization. TL-ISSUE-003 stays open until you accept the engineering fix.
