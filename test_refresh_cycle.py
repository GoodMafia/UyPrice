"""Replay saved real captures through collector import and staged release.
No synthetic announcements/timestamps and no network. Test release is separate.
Run under same Python environment as training; expected runtime minutes.
"""
from pathlib import Path
import argparse, json, shutil, subprocess, sys, tempfile
from capture_ingest import SPECS, records, write, stamp, successes, merge_capture

ROOT=Path(__file__).resolve().parent


def split_archive(archive, older, collectors_dir):
    split={}
    for source,(raw,log,time,count,row_page,log_page,*extra) in SPECS.items():
        rf, rows=records(archive/raw); lf, logs=records(archive/log)
        dates=sorted(set(successes(logs,time,count,log_page).values()))
        # Cut between actual logged captures; keep most of inventory in baseline.
        cutoff=dates[max(0,int(len(dates)*.75)-1)]
        old_logs=[r for r in logs if stamp(r[time])<=cutoff]
        newer_logs=[r for r in logs if stamp(r[time])>cutoff]
        pages=successes(old_logs,time,count,log_page)
        old_rows=[r for r in rows if (stamp(r[time])<=cutoff if source=="OLX" else r[row_page] in pages)]
        # The incoming batch contains only rows first found in later pages.
        old_ids={r["id"] for r in old_rows}; new_rows=[r for r in rows if r["id"] not in old_ids]
        dst=collectors_dir/source.lower()
        write(older/raw,rf,old_rows);write(older/log,lf,old_logs)
        write(dst/"rows.csv",rf,new_rows);write(dst/"pages.csv",lf,newer_logs)
        for name in extra:
            f,evidence=records(archive/name)
            earlier=[r for r in evidence if r["page_url"] in pages or r["id"] in old_ids]
            earlier_ids={r["id"] for r in earlier}
            later=[r for r in evidence if r["id"] not in earlier_ids]
            write(older/name,f,earlier);write(dst/"geo_evidence.csv",f,later)
        split[source]={"baseline_rows":len(old_rows),"later_rows":len(new_rows),
                       "full_archive_rows":len(rows),"cutoff":cutoff.isoformat(),
                       "baseline_pages":len(old_logs),"later_pages":len(newer_logs)}
        assert len(old_rows)>0 and len(new_rows)>0
    return split


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output",type=Path,required=True)
    args=p.parse_args()
    out=args.output.resolve()
    if out.exists() or ROOT in out.parents: p.error("output must be a new directory outside project")
    out.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent,prefix=".replay-") as t:
        t=Path(t); baseline=t/"baseline"; collectors=t/"collector_output"
        shutil.copytree(ROOT,baseline,ignore=shutil.ignore_patterns("__pycache__","dist","offline",".venv"))
        split=split_archive(ROOT/"data/refresh",baseline/"data/refresh",collectors)
        # Recompute the actual baseline count without training. Nothing is
        # presented as a fully trained older model; this is a replay fixture.
        subprocess.run([sys.executable,"reconcile.py"],cwd=baseline,check=True)
        code="from study import prepare; import json; d,s=prepare(); print(json.dumps({'source_counts':s['source_counts'],'mixed':s['combined']}))"
        before=json.loads(subprocess.check_output([sys.executable,"-c",code],cwd=baseline,text=True).strip().splitlines()[-1])
        # Baseline is a replay fixture, not a trained release. Set only the
        # previous-count fields read by the update receipt to actual fixture counts.
        baseline_report=baseline/"data/report.json"
        meta=json.loads(baseline_report.read_text(encoding="utf8"))
        meta["stats"]["source_counts"]=before["source_counts"]
        meta["stats"]["combined"]=before["mixed"]
        baseline_report.write_text(json.dumps(meta,ensure_ascii=False),encoding="utf8")
        print("Replay split:",json.dumps(split,indent=2),flush=True)
        print("Older capture cleaned counts:",before,flush=True)
        # Full CLI lifecycle, not individual mocked stages.
        flags=[v for source in SPECS for v in ("--source",source)]
        cmd=[sys.executable,str(baseline/"refresh_project.py"),"--collectors",str(collectors),*flags,"--output",str(out)]
        subprocess.run(cmd+["--check-only"],cwd=baseline,check=True)
        subprocess.run(cmd,cwd=baseline,check=True)
        # Input row IDs and values must be recovered exactly. Order can differ
        # when historical data from different pages was interleaved.
        for source,(raw,log,*_) in SPECS.items():
            expected={r["id"]:r for r in records(ROOT/"data/refresh"/raw)[1]}
            actual={r["id"]:r for r in records(out/"data/refresh"/raw)[1]}
            assert expected==actual,source
            assert successes(records(ROOT/"data/refresh"/log)[1],SPECS[source][2],SPECS[source][3],SPECS[source][5])==successes(records(out/"data/refresh"/log)[1],SPECS[source][2],SPECS[source][3],SPECS[source][5])
        result=json.loads((out/"data/report.json").read_text(encoding="utf8"))
        receipt=json.loads((out/"data/refresh/update_receipt.json").read_text(encoding="utf8"))
        proof={"kind":"historical replay, not new collection","split":split,"baseline_cleaned":before,
               "after_cleaned":{"source_counts":result["stats"]["source_counts"],"mixed":result["stats"]["combined"]},
               "full_archive_rows_recovered":True,"stages_seconds":receipt["stages_seconds"]}
        (out/"data/refresh/replay_receipt.json").write_text(json.dumps(proof,ensure_ascii=False,indent=2),encoding="utf8")
        print("Replay verified:",json.dumps(proof,indent=2),flush=True)

if __name__=="__main__":main()
