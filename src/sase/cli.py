"""sase measure | report | show"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import measure, report

ROOT = Path(__file__).resolve().parent.parent.parent


def show(model: str, task: str, run: int, results: Path) -> str:
    for line in (results / f"{model}.jsonl").read_text().splitlines():
        r = json.loads(line)
        if r["task"] == task and r["run"] == run:
            break
    else:
        raise SystemExit(f"no conversation {model} {task} r{run} in {results}")
    out = []
    for e in r["events"]:
        if e["type"] == "customer":
            out.append(f"customer> {e['text']}")
        elif e["type"] == "agent":
            out.append(f"agent>    {e['text']}")
        elif e["type"] == "tool":
            out.append(f"  tool    {e['tool']} {json.dumps(e['arguments'], ensure_ascii=False, sort_keys=True)}")
            out.append(f"  result  {json.dumps(e['result'], ensure_ascii=False, sort_keys=True)}")
        else:
            out.append(f"  error   {e}")
    verdict = "PASS" if r["pass"] else "FAIL"
    out.append(f"-> {verdict}; end={r['end']}; state_diff={r['state_diff']}; missing={r['missing']}; "
               f"leaked={r['leaked']}; policy={r['policy']}")
    return "\n".join(out)


def main(argv=None):
    p = argparse.ArgumentParser(prog="sase", description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("measure", help="run every task k times per model against a fresh CAP service")
    m.add_argument("--mode", choices=["replay", "record"], default="replay")
    m.add_argument("--models", default=",".join(measure.MODELS))
    m.add_argument("--runs", type=int, default=4)
    m.add_argument("--workers", type=int, default=4)
    m.add_argument("--effort", default=None)
    m.add_argument("--only", default="", help="comma-separated task ids (record or debug a subset)")
    m.add_argument("--out", type=Path, default=ROOT / "results")
    r = sub.add_parser("report", help="markdown tables from results/summary.json")
    r.add_argument("--results", type=Path, default=ROOT / "results")
    s = sub.add_parser("show", help="print one recorded conversation")
    s.add_argument("model")
    s.add_argument("task")
    s.add_argument("run", type=int)
    s.add_argument("--results", type=Path, default=ROOT / "results")
    a = p.parse_args(argv)
    if a.cmd == "measure":
        only = [x for x in a.only.split(",") if x]
        measure.run(a.out, tuple(a.models.split(",")), a.runs, a.mode, a.workers, a.effort, only=only,
                    log=lambda s: print(s, flush=True))
    elif a.cmd == "report":
        print(report.render(json.loads((a.results / "summary.json").read_text())))
    else:
        print(show(a.model, a.task, a.run, a.results))
    return 0


if __name__ == "__main__":
    sys.exit(main())
