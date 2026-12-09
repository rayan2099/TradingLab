# Session note: TL-ISSUE-002 final remediation (2026-12-09T22:00Z)
Branch tl-issue-002/perception-wiring. No model call, no spend, no push. Frozen V1, B003, eval_set_v1 and 2022/2023 data untouched.
Done (IMPLEMENTED, TESTED): default-on perception, shapes, swings, volume measurements, structure reference cases, path guard, gate T9 and T10, capability register, 20-case stratified pilot design (dry-run).
UNVERIFIED: model use of perception, live billing rate. BLOCKED: DeepSeek verification, owner authorization for spend, owner confirmation of 31,000 (28,000 applied).
Commands: PYTHONDONTWRITEBYTECODE=1 .venv/bin/python scripts/perception_acceptance.py ; python -m unittest discover -s core -p "test_*.py" -t . ; python scripts/perception_pilot.py --dry-run
Next: relay the brief to DeepSeek; owner confirms the bound.
