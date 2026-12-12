"""Offline schema and golden-wire checks. No agent, TradingLab, or network."""
import hashlib
import json
from pathlib import Path
from jsonschema import Draft202012Validator as Validator, FormatChecker

if not __debug__:
    raise RuntimeError("Run without -O")
root = Path(__file__).resolve().parent
def digest(data):
    return hashlib.sha256(data).hexdigest()
def unique(pairs):
    assert len(dict(pairs)) == len(pairs), "duplicate JSON key"
    return dict(pairs)
def fail(s):
    raise ValueError(s)
def parse(data):
    return json.loads(data.decode("utf-8"), object_pairs_hook=unique, parse_constant=fail)
for line in (root/"SHA256SUMS").read_text().splitlines():
    h, name = line.split("  ",1)
    path = (root/name).resolve()
    assert root in path.parents and digest(path.read_bytes()) == h, name
schemas = {}
for path in (root/"schemas").glob("*.json"):
    schema = parse(path.read_bytes())
    Validator.check_schema(schema)
    schemas[path.stem] = Validator(schema,format_checker=FormatChecker())
def validate(name,data):
    schemas[name].validate(data)
    return data
def invalid(name,data):
    assert not schemas[name].is_valid(data), name
for err in parse((root/"errors.json").read_bytes()):
    validate("error",err)
kinds = dict(item="item",market_request="marketRequest",market_result="marketResult",
             knowledge_request="knowledgeRequest",knowledge_result="knowledgeResult")
count = 0
for directory in sorted((root/"examples").iterdir()):
    def read(name):
        return (directory/(name+".json")).read_bytes()
    def get(name):
        return validate(name,parse(read(name)))
    routing = get("routing")
    alias, block = routing["alias"],routing["block"]
    assert alias == directory.name and routing["mode"] == "dummy"
    log = (directory/"evidence.ndjson").read_bytes()
    assert log.endswith(b"\n") and b"\r" not in log
    pending, seen, units, ids, requested = None,set(),{},set(),[]
    for seq, line in enumerate(log[:-1].split(b"\n"),1):
        e = validate("event",parse(line))
        kind, key = e["kind"],e["request_id"]
        payload = read(f"{seq}-{kind}")
        assert (seq,alias,digest(payload)) == (e["seq"],e["alias"],e["payload_sha256"])
        data = validate(kinds[kind],parse(payload))
        if seq == 1:
            assert kind == "item" and data["alias"] == alias
            validate("item"+block,data)
            invalid("item",dict(data,unexpected=True))
            for other in set("ABC")-{block}:
                invalid("item"+other,data)
            start = data["evidence"]
            if block == "C":
                ids.add("15m:"+start["initial_view"][0])
            seen.add(key)
        elif kind.endswith("_request"):
            assert not pending and key not in seen and block != "A"
            seen.add(key)
            pending = (kind.replace("_request","_result"),key,data)
            if kind == "market_request":
                assert block == "C" and data["symbol"] == start["symbol"]
                invalid("marketRequest",dict(data,cutoff="other"))
                if data["series"] not in requested:
                    requested.append(data["series"])
        else:
            assert pending and pending[:2] == (kind,key)
            if kind == "market_result":
                assert data["cutoff"] == start["cutoff"]
                assert all(data[k] == v for k,v in pending[2].items())
                ids.update(data["series"]+":"+r[0] for r in data["rows"])
                if data["series"] == "15m":
                    assert data["rows"][-1] == start["initial_view"]
            else:
                units.update({r["unit_id"]:r["text"] for r in data["results"]})
            pending = None
    assert pending is None
    if units:
        for ref in get("knowledgeRefs"):
            text = units[ref["unit_id"]]
            i,j = ref.get("span",[0,len(text)])
            assert 0 <= i < j <= len(text)
    m, ack, card, c, end = [get(n) for n in ("methodSubmit","methodAck","comparisonCard","comparisonSubmit","finalAck")]
    assert all(p["alias"] == alias for p in [m,ack,card,c,end])
    assert digest(log) == m["evidence_log_digest"] == ack["evidence_log_digest"]
    assert digest(log+b" ") != m["evidence_log_digest"]
    for stage, submit in [("method",m),("comparison",c)]:
        response = get(stage+"Response")
        assert response == submit["response"] and response["id"] == alias
        assert response["requested_series"] == requested and set(response["row_citations"]) <= ids
        wire = read(stage+"Response")
        assert b'"response":'+wire in read(stage+"Submit")
        assert digest(wire) == end[stage+"_digest"] != digest(wire+b" ")
    assert ack["method_digest"] == card["method_digest"] == c["method_digest"] == end["method_digest"]
    invalid("methodResponse",dict(m["response"],policy_verdict="premature"))
    invalid("comparisonSubmit",dict(c,method_digest="bad"))
    invalid("methodSubmit",dict(m,stage="comparison"))
    count += 1
    print(alias,block,"OK")
assert count == 5
print(len(schemas),"schemas; 5 synthetic exchanges; integrity, negative schema and digest checks passed.")
