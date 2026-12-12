"""Builds the SANITIZED adapter source and offline tests for independent examiner verification: only the import closure of atie.exam_wire_run and of the two wire test modules, the kit and the handoff verbatim,
the procedure and the report. No market data, knowledge library, transcripts of real runs, credentials, examination material or policy documents. It then extracts the bundle into a scratch folder and RUNS
the tests there to prove it is self-sufficient. Output: ~/TradingLab_Data/exports/TL_INT_48_ADAPTER_SOURCE_AND_TESTS.zip"""
import json, os, shutil, subprocess, sys, tempfile, zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = Path.home() / "TradingLab_Data" / "exports" / "TL_INT_48_ADAPTER_SOURCE_AND_TESTS.zip"
CODE = ("atie/__init__.py", "atie/config.py", "atie/contract.py", "atie/models.py", "atie/exam_wire.py", "atie/exam_wire_stub.py", "atie/exam_wire_run.py", "atie/exam_view_verify.py",
        "atie/tests/__init__.py", "atie/tests/fixtures.py", "atie/tests/test_exam_wire.py", "atie/tests/test_exam_integration.py", "atie/model_config_deepseek_flash.json", "runtime/COURSE_RULE_REGISTRY_V08.json", "runtime/ptdp_protocols.json", "runtime/ptdp_schema.json")
DIRS = ("atie/exam_kit", "atie/exam_handoff")
DOCS = ("docs/atie/TL_INT_48_ADMINISTRATION_PROCEDURE.md", "docs/atie/TL_INT_48_RELEASE_REPORT.md", "docs/atie/TL_INT_48_READINESS_REPORT.md", "artifacts/tl_int_48_synthetic/SYNTHETIC_TRANSCRIPTS.json")


def closure() -> list:
    code = ("import sys; sys.path.insert(0, %r); sys.path.insert(0, %r); import atie.exam_wire_run, atie.exam_view_verify, atie.exam_wire_stub; "
            "import json; print(json.dumps(sorted({getattr(m, '__file__', '') for n, m in sys.modules.items() if getattr(m, '__file__', None) and %r in (getattr(m, '__file__', '') or '')})))") % (str(ROOT), str(ROOT / "runtime"), str(ROOT))
    r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, cwd=ROOT)
    return [str(Path(p).relative_to(ROOT)) for p in json.loads(r.stdout) if p.endswith(".py")]


def main():
    files = sorted(set(closure()) | set(CODE))
    # tests import fixtures, which may pull more modules
    r = subprocess.run([sys.executable, "-c", "import sys,json; sys.path.insert(0,%r); sys.path.insert(0,%r); import atie.tests.test_exam_wire, atie.tests.test_exam_integration; print(json.dumps(sorted({m.__file__ for m in sys.modules.values() if getattr(m,'__file__',None) and %r in m.__file__})))" % (str(ROOT), str(ROOT / "runtime"), str(ROOT))],
                       capture_output=True, text=True, cwd=ROOT)
    files = sorted(set(files) | {str(Path(p).relative_to(ROOT)) for p in json.loads(r.stdout) if p.endswith(".py")})
    banned = ("exam_data", "alpaca", "benchmarks", ".env", "secrets")
    stage = Path(tempfile.mkdtemp()) / "TL_INT_48_ADAPTER_SOURCE_AND_TESTS"
    for f in files + [d for d in DOCS]:
        if any(b in f for b in banned) or not (ROOT / f).exists():
            continue
        (stage / f).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / f, stage / f)
    for d in DIRS:
        shutil.copytree(ROOT / d, stage / d, ignore=shutil.ignore_patterns("__pycache__"))
    adapter_files = [f for f in files if f in CODE or "exam_" in f]
    (stage / "MANIFEST_ADAPTER_VS_PRODUCTION.json").write_text(json.dumps({"new_for_tl_int_48": sorted(adapter_files), "production_modules_in_the_import_closure_unmodified": sorted(f for f in files if f not in adapter_files),
                                                                       "note": "the adapter reaches the production ledger, knowledge tools, contract and rule-role modules by import; those modules are included unmodified so that the tests run; they are not used to build the model prompts"}, indent=1))
    (stage / "README.md").write_text("# TL-INT-48 adapter source and offline tests (sanitized)\n\nRun from this folder (Python 3.10+, jsonschema 4.25.1):\n\n    PYTHONPATH=.:runtime python -m unittest atie.tests.test_exam_wire atie.tests.test_exam_integration\n    (cd atie/exam_kit/TL48-Adapter && python verify.py)\n    (cd atie/exam_handoff && python verify.py)\n\nContains only the import closure of the adapter modules. No market data, knowledge library, credentials, policy documents, examination material or reference answers. Some imported modules (for example core/ai_decision_provider.py) belong to the production agent and contain its prompts: they are part of the import closure, not used by the adapter's model prompts.\n")
    sums = []
    for p in sorted(stage.rglob("*")):
        if p.is_file() and p.name != "SHA256SUMS.bundle":
            import hashlib
            sums.append(f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.relative_to(stage)}")
    (stage / "SHA256SUMS.bundle").write_text("\n".join(sums) + "\n")
    # prove the bundle is self-sufficient: run the tests from the extracted copy only
    env = dict(os.environ, PYTHONPATH=f"{stage}:{stage / 'runtime'}", PYTHONDONTWRITEBYTECODE="1")
    t = subprocess.run([sys.executable, "-m", "unittest", "atie.tests.test_exam_wire", "atie.tests.test_exam_integration"], cwd=stage, env=env, capture_output=True, text=True)
    last = [l for l in t.stderr.strip().splitlines() if l.strip()][-3:]
    v1 = subprocess.run([sys.executable, "verify.py"], cwd=stage / "atie/exam_kit/TL48-Adapter", capture_output=True, text=True).returncode
    v2 = subprocess.run([sys.executable, "verify.py"], cwd=stage / "atie/exam_handoff", capture_output=True, text=True).returncode
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED) as z:
        for p in sorted(stage.rglob("*")):
            if p.is_file() and "__pycache__" not in p.parts:
                z.write(p, p.relative_to(stage.parent))
    print(json.dumps({"zip": str(OUT), "bytes": OUT.stat().st_size, "files": len(sums), "tests_in_extracted_copy": {"returncode": t.returncode, "tail": last}, "verify_kit": v1, "verify_handoff": v2}, indent=1))


main()
