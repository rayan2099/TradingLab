"""Offline manifest/provenance/completeness audit. Prints aggregate evidence only."""
import argparse,hashlib,json
from pathlib import Path
from server import validate_dataset
def main():
    p=argparse.ArgumentParser();p.add_argument('manifest',type=Path);a=p.parse_args();manifest=json.loads(a.manifest.read_text())
    schedules=[];bars=0;feeds=set();digests=0
    for entry in manifest:
        path=Path(entry['path']);raw=path.read_bytes()
        if hashlib.sha256(raw).hexdigest()!=entry['sha256']:raise SystemExit('digest mismatch: '+entry['symbol'])
        digests+=1;data=json.loads(raw);meta=validate_dataset(data,entry);bars+=meta['bars'];feeds.add(meta['feed']);schedules.append(data['sessions'])
    common=all(x==schedules[0] for x in schedules)
    result=dict(instruments=len(manifest),digests_verified=digests,feeds=sorted(feeds),bars=bars,
                common_session_schedule=common,sessions=len(schedules[0]) if common else None,gap_filling=False)
    print(json.dumps(result,sort_keys=True))
    if not common or feeds!={'sip'}:raise SystemExit(2)
if __name__=='__main__':main()
