"""TL-INT-48 final native integration: executes the five SYNTHETIC exchanges through the actual CandidateFactory (the handoff's candidate_port binder, an inference-disabled BudgetedModel substitute, a transport
proxy for the market service, the private audit channel and evidence synchronization) and writes the transcripts. Dummy data only; no network; no inference.
Run: PYTHONDONTWRITEBYTECODE=1 .venv/bin/python scripts/tl_int_48_synthetic_integration.py [--out DIR]"""
import argparse, hashlib, json, socket, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "runtime"))
from atie import exam_wire as W  # noqa: E402
from atie.exam_wire_run import CandidateFactory, OfflineBudgetedModel, RunBudget, frozen_description  # noqa: E402
from atie.exam_wire_stub import ExaminerStub  # noqa: E402
from atie.tests.test_exam_integration import EX, HANDOFF, NAMES, Host, Script, load_port  # noqa: E402
from atie.tests.test_exam_wire import make_view, market_from  # noqa: E402

h = lambda b: hashlib.sha256(b).hexdigest()
txt = lambda b: b.decode("utf-8") if isinstance(b, (bytes, bytearray)) else b


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--out", default=str(ROOT / "artifacts" / "tl_int_48_synthetic")); out = Path(ap.parse_args().out); out.mkdir(parents=True, exist_ok=True)
    orig_socket = socket.socket
    socket.socket = lambda *a, **k: (_ for _ in ()).throw(AssertionError("network access attempted"))          # zero-inference and no-network attestation for the whole run
    port, schemas = load_port(), W.Schemas()
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    dirty = subprocess.run(["git", "status", "--porcelain", "--untracked-files=no"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    td = Path(tempfile.mkdtemp())
    transcripts = {}
    describe = None
    try:
        for name in NAMES:
            d = EX / name
            view, dg = make_view()
            host = Host(td / "host", schemas)
            steps = []
            rpc_inner = market_from(d)

            def rpc(req, _inner=rpc_inner, _steps=steps):
                res = _inner(req)
                _steps.append({"market_rpc_call": {"request": txt(req), "request_sha256": h(req), "result_sha256": h(res)}})
                return res
            rpc.ack_delivery = lambda sha, _steps=steps: _steps.append({"market_rpc_delivery_ack": sha})
            audit = []
            model = OfflineBudgetedModel(Script(d))
            root = td / "root" / name; root.mkdir(parents=True)
            sess = port.bind_dummy(root, name, model, view, dg, rpc, factory_class=lambda r, m, v, dgst, market_service: CandidateFactory(r, m, v, dgst, market_service=market_service, schemas=schemas, expected_projection_commitment=v.commitment(),
                                                                                                                                           audit_channel=audit.append, evidence_sync=host.evidence_sync))
            if describe is None:
                describe = port.describe(CandidateFactory, sess)
            routing, item = (d / "routing.json").read_bytes(), (d / "1-item.json").read_bytes()
            r0 = sess.bind_routing(routing); steps.append({"callback": "bind_routing", "in": txt(routing), "in_sha256": h(routing), "out": r0})
            ms = sess.open(item); steps.append({"callback": "open", "in_sha256": h(item), "out": txt(ms), "out_sha256": h(ms)})
            ev, blobs = host.synced[name]
            steps.append({"evidence_sync": {"adapter_event_bytes_sha256": h(ev), "blobs": len(blobs), "host_returned_digest": h(ev), "events": txt(ev).rstrip("\n").split("\n")}})
            ack = host.stub.lock_method(name, ms, ev); steps.append({"host_lock_method": txt(ack), "ack_sha256": h(ack)})
            e1 = sess.on_method_ack(ack); steps.append({"callback": "on_method_ack", "in_sha256": h(ack), "out": e1})
            card = host.stub.comparison_card(name, json.loads((d / "comparisonCard.json").read_bytes())["instructions"])
            cs = sess.on_comparison_card(card); steps.append({"callback": "on_comparison_card", "in": txt(card), "out": txt(cs), "out_sha256": h(cs)})
            final = host.stub.lock_comparison(name, cs)
            e2 = sess.on_final_ack(final); steps.append({"callback": "on_final_ack", "in": txt(final), "out": e2})
            steps.append({"private_audit_channel_records": [{k: (v if k != "units" else [{x: y for x, y in u.items()} for u in v]) for k, v in a.items()} for a in audit]})
            transcripts[name] = {"block": json.loads(routing)["block"], "steps": steps, "model_calls": model.calls, "model_paid": model.paid, "final_state": sess._state(),
                                 "method_digest": json.loads(final)["method_digest"], "comparison_digest": json.loads(final)["comparison_digest"], "evidence_log_digest": json.loads(ack)["evidence_log_digest"]}
        cfg = ROOT / "atie" / "model_config_deepseek_flash.json"
        rb = RunBudget(td / "run_ledger.json", cfg).describe()
    finally:
        socket.socket = orig_socket
    py = sys.executable
    verify = {}
    for label, p in (("kit_v1", ROOT / "atie" / "exam_kit" / "TL48-Adapter"), ("handoff", HANDOFF)):
        r = subprocess.run([py, "verify.py"], cwd=p, capture_output=True, text=True)
        verify[label] = {"returncode": r.returncode, "tail": r.stdout.strip().splitlines()[-1] if r.stdout else r.stderr[-200:]}
    rec = {"schema": "tl_int_48.synthetic_integration.v1", "candidate_commit": head, "tracked_tree_clean": not dirty, "describe": describe, "run_budget": rb, "verify_py": verify,
           "zero_inference_attestation": {"models_used": "OfflineBudgetedModel (script only)", "paid_calls": 0, "network_sockets_opened": 0, "real_library_used": False, "examination_material_used": False},
           "exchanges": transcripts}
    (out / "SYNTHETIC_TRANSCRIPTS.json").write_text(json.dumps(rec, ensure_ascii=False, indent=1))
    print(json.dumps({"commit": head[:7], "clean": not dirty, "describe": describe, "verify": verify, "budget": rb, "exchanges": {n: (t["final_state"], t["model_calls"]) for n, t in transcripts.items()}}, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
