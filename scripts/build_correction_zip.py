"""Consolidated correction ZIP for the TL-INT-48 ticket (base f405b41): corrected source and regression tests exactly as committed (read with `git show <rev>:<path>`), before/after reproducer evidence,
the diff, the source-to-commit attestation, configuration hashes and the release report. Synthetic evidence only. It extracts the ZIP and runs the tests and both reproducers from the extracted copy."""
import hashlib, json, os, shutil, subprocess, sys, tempfile, zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = "f405b4105058bc2e619b367d9a43b1030ae9cfdb"
TICKET = Path.home() / "TradingLab_Data" / "exports" / "ticket_v1"
OUT = Path.home() / "TradingLab_Data" / "exports" / "TL_INT_48_CORRECTION_BUNDLE.zip"
git = lambda *a, **k: subprocess.run(["git", *a], cwd=ROOT, capture_output=True, **k)
sh = lambda b: hashlib.sha256(b).hexdigest()
CODE = ["atie/__init__.py", "atie/config.py", "atie/contract.py", "atie/models.py", "atie/exam_wire.py", "atie/exam_wire_stub.py", "atie/exam_wire_run.py", "atie/exam_view_verify.py", "atie/exam_authz.py",
        "atie/exam_run.py", "atie/exam_adapter.py", "atie/tests/__init__.py", "atie/tests/fixtures.py", "atie/tests/test_exam_wire.py", "atie/tests/test_exam_integration.py", "atie/tests/test_exam_correction.py",
        "atie/model_config_deepseek_flash.json", "runtime/COURSE_RULE_REGISTRY_V08.json", "runtime/ptdp_protocols.json", "runtime/ptdp_schema.json", "docs/atie/TL_INT_48_CORRECTION_RELEASE_REPORT.md",
        "docs/atie/TL_INT_48_ADMINISTRATION_PROCEDURE.md"]


def main():
    rev = git("rev-parse", "HEAD", text=True).stdout.strip()
    dirty = git("status", "--porcelain", "--untracked-files=no", text=True).stdout.strip()
    # import closure of the adapter, its tests and the correction tests (files as committed at rev)
    code = ("import sys,json; sys.path.insert(0,%r); sys.path.insert(0,%r); import atie.exam_wire_run, atie.exam_view_verify, atie.exam_wire_stub, atie.exam_authz, atie.exam_run, "
            "atie.tests.test_exam_wire, atie.tests.test_exam_integration, atie.tests.test_exam_correction; print(json.dumps(sorted({m.__file__ for m in sys.modules.values() if getattr(m,'__file__',None) and %r in m.__file__})))") % (str(ROOT), str(ROOT / "runtime"), str(ROOT))
    clos = [str(Path(p).relative_to(ROOT)) for p in json.loads(subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, cwd=ROOT).stdout) if p.endswith(".py")]
    files = sorted(set(CODE) | set(clos))
    stage = Path(tempfile.mkdtemp()) / "TL_INT_48_CORRECTION_BUNDLE"
    attest, hashes = [], {}
    for f in files:
        r = git("show", f"{rev}:{f}")
        if r.returncode != 0:
            continue
        p = stage / "source" / f
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(r.stdout)
        blob = git("rev-parse", f"{rev}:{f}", text=True).stdout.strip()
        attest.append({"path": f, "git_blob": blob, "sha256": sh(r.stdout), "matches_commit": git("hash-object", "--stdin", input=r.stdout).stdout.decode().strip() == blob})
    for d in ("atie/exam_kit", "atie/exam_handoff"):
        for f in git("ls-tree", "-r", "--name-only", rev, d, text=True).stdout.split():
            data = git("show", f"{rev}:{f}").stdout
            q = stage / "source" / f; q.parent.mkdir(parents=True, exist_ok=True); q.write_bytes(data)
    ev = stage / "evidence"; ev.mkdir(parents=True)
    for f in git("ls-tree", "-r", "--name-only", rev, "artifacts/tl_int_48_correction", text=True).stdout.split():
        if f.endswith(".json"):
            shutil.copy2(ROOT / f, ev / Path(f).name)
    (stage / "reproducers").mkdir()
    for f in ("probes.py", "probes.json", "limits.py", "limits.json"):
        shutil.copy2(TICKET / "tests" / f, stage / "reproducers" / f)
    (stage / "diff").mkdir()
    (stage / "diff" / "f405b41..revision.diff").write_bytes(git("diff", f"{BASE}", rev, "--", "atie", "core", "runtime").stdout)
    (stage / "diff" / "stat.txt").write_text(git("diff", "--stat", f"{BASE}", rev, "--", "atie", "core", "runtime", text=True).stdout)
    sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "runtime"))
    from atie import exam_authz as Z
    hashes = {"base": BASE, "revision": rev, "build_id": Z.build_id(), "files_sha256": {a["path"]: a["sha256"] for a in attest if a["path"].startswith(("atie/exam_", "atie/tests/test_exam", "core/knowledge"))},
              "prompt_digests": {}, "caps": {"max_calls": Z.RUN_MAX_CALLS, "usd_ceiling": Z.RUN_USD_CEILING}}
    from atie import exam_wire as W
    hashes["prompt_digests"] = {"SYSTEM_WIRE": sh(W.SYSTEM_WIRE.encode()), "SYSTEM_COMPARISON": sh(W.SYSTEM_COMPARISON.encode())}
    hashes["kit_SHA256SUMS"] = sh((ROOT / "atie/exam_kit/TL48-Adapter/SHA256SUMS").read_bytes()); hashes["handoff_SHA256SUMS"] = sh((ROOT / "atie/exam_handoff/SHA256SUMS").read_bytes())
    hashes["production_library_units_sha256"] = sh((Path.home() / "TradingLab_Data/knowledge_library/units.jsonl").read_bytes())
    (stage / "HASHES.json").write_text(json.dumps(hashes, indent=1))
    (stage / "ATTESTATION.json").write_text(json.dumps({"base": BASE, "revision": rev, "tracked_tree_clean_at_build": not dirty, "all_files_match_the_commit": all(a["matches_commit"] for a in attest), "files": attest}, indent=1))
    shutil.copy2(stage / "source/docs/atie/TL_INT_48_CORRECTION_RELEASE_REPORT.md", stage / "RELEASE_REPORT.md")
    (stage / "README.md").write_text(f"# TL-INT-48 correction bundle\n\nBase `{BASE}`; corrected revision `{rev}`. Synthetic fixtures only; no keys, corpus, examiner material or live grants.\n\nFrom this folder (Python 3.10+, jsonschema 4.25.1):\n\n    cd source && PYTHONPATH=.:runtime python -m unittest atie.tests.test_exam_wire atie.tests.test_exam_integration atie.tests.test_exam_correction\n    cd source && PYTHONPATH=.:runtime python ../reproducers/probes.py && PYTHONPATH=.:runtime python ../reproducers/limits.py\n\n`evidence/BEFORE_*` come from the base revision, `evidence/AFTER_*` from this revision. `ATTESTATION.json` maps every source file to its git blob at the revision.\n")
    # self-test from the extracted copy
    env = dict(os.environ, PYTHONPATH=f"{stage / 'source'}:{stage / 'source' / 'runtime'}", PYTHONDONTWRITEBYTECODE="1")
    t = subprocess.run([sys.executable, "-m", "unittest", "atie.tests.test_exam_wire", "atie.tests.test_exam_integration", "atie.tests.test_exam_correction"], cwd=stage / "source", env=env, capture_output=True, text=True)
    (stage / "evidence" / "extracted_copy_test_log.txt").write_text(t.stderr + t.stdout)
    after = {}
    for p in ("probes", "limits"):
        r = subprocess.run([sys.executable, str(stage / "reproducers" / f"{p}.py")], cwd=stage / "source", env=env, capture_output=True, text=True)
        after[p] = json.loads(r.stdout) if r.returncode == 0 else {"error": r.stderr[-300:]}
        (stage / "evidence" / f"EXTRACTED_AFTER_{p}.json").write_text(json.dumps(after[p], indent=1))
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED) as z:
        for p in sorted(stage.rglob("*")):
            if p.is_file() and "__pycache__" not in p.parts:
                z.write(p, p.relative_to(stage.parent))
    last = [l for l in t.stderr.strip().splitlines() if l.strip()][-3:]
    print(json.dumps({"zip": str(OUT), "bytes": OUT.stat().st_size, "revision": rev, "clean": not dirty, "files_in_attestation": len(attest), "all_match_commit": all(a["matches_commit"] for a in attest),
                      "extracted_tests": {"rc": t.returncode, "tail": last}, "extracted_after_probes": after["probes"], "extracted_after_limits_credited": [after["limits"].get("credited_rows"), after["limits"].get("credited_units"), after["limits"].get("audits")]}, indent=1))


main()
