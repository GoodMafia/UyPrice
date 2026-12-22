"""Merge collector captures and build a verified new local release.

Provide either collector output directories or normalized CSVs. No network
requests and no automatic jobs. Inputs and prior release stay untouched.
"""
from pathlib import Path
from datetime import datetime, timezone
import argparse, json, shutil, subprocess, sys, tempfile, time

from capture_ingest import SPECS, merge_capture

ROOT = Path(__file__).resolve().parent
STAGES = ("reconcile.py","study.py","details.py","rebuild_geo.py","geo.py",
          "audit_coverage.py","build.py","verify.py")


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    choice=parser.add_mutually_exclusive_group(required=True)
    choice.add_argument("--capture",type=Path,help="folder with normalized data/refresh filenames")
    choice.add_argument("--collectors",type=Path,help="folder containing olx/, qayoda/, uytoping/ collector CSV outputs")
    parser.add_argument("--source",action="append",required=True,choices=list(SPECS))
    parser.add_argument("--output",type=Path,required=True,help="new release folder outside current project")
    parser.add_argument("--check-only",action="store_true")
    args=parser.parse_args()
    output=args.output.resolve()
    if output.exists() or ROOT in output.parents:
        parser.error("output must be a new path outside existing project")
    incoming=(args.capture or args.collectors).resolve()
    with tempfile.TemporaryDirectory(prefix="uyprice-import-") as temp:
        capture=Path(temp)/"capture"
        summaries=[]
        try:
            for source in dict.fromkeys(args.source):
                summaries.append(merge_capture(ROOT/"data/refresh",incoming,capture,source,bool(args.collectors)))
        except (ValueError,OSError,KeyError) as e:
            parser.error(str(e))
        print(json.dumps(summaries,ensure_ascii=False,indent=2),flush=True)
        if args.check_only:
            return
        output.parent.mkdir(parents=True,exist_ok=True)
        with tempfile.TemporaryDirectory(dir=output.parent,prefix=".uyprice-stage-") as staging:
            stage=Path(staging)/"release"
            shutil.copytree(ROOT,stage,ignore=shutil.ignore_patterns("__pycache__",".venv","*.pyc","dist","offline",".git"))
            for name in capture.iterdir():
                shutil.copy2(name,stage/"data/refresh"/name.name)
            timings={}
            previous=json.loads((ROOT/"data/report.json").read_text(encoding="utf8"))
            for step in STAGES:
                start=time.monotonic()
                print("==>",step,flush=True)
                subprocess.run([sys.executable,str(stage/step)],cwd=stage,check=True)
                timings[step]=round(time.monotonic()-start,2)
            current=json.loads((stage/"data/report.json").read_text(encoding="utf8"))
            report={"finished_utc":datetime.now(timezone.utc).isoformat(),"captures":summaries,
                    "stages_seconds":timings,"previous_saved_release_counts":previous["stats"]["source_counts"],
                    "new_release_counts":current["stats"]["source_counts"],"mixed_count":current["stats"]["combined"],
                    "note":"Counts compare saved releases. Archived offers can be unavailable. Successful files must still be reviewed for data and model quality."}
            (stage/"data/refresh/update_receipt.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf8")
            if output.exists():
                raise FileExistsError(output)
            stage.rename(output)
    print("Verified release:",output,flush=True)


if __name__=="__main__":
    main()
