"""Measurement: every task k times per agent model, each conversation against a fresh ERP."""

from __future__ import annotations

import json
import math
import statistics
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import yaml

from . import conversation
from .capserver import CapServer
from .grade import grade, pass_hat_k
from .llm import Recording
from .odata import Client
from .tools import Tools, erp_state

ROOT = Path(__file__).resolve().parent.parent.parent
RECORDINGS = ROOT / "recordings"
MODELS = ("haiku", "sonnet")
CUSTOMER_MODEL = "sonnet"


def load_tasks(path: Path = ROOT / "eval" / "tasks.yaml") -> list[dict]:
    return yaml.safe_load(path.read_text())


def one(task: dict, model: str, run: int, mode: str, customer_model: str = CUSTOMER_MODEL,
        effort: str | None = None, recordings: Path = RECORDINGS) -> dict:
    rec = Recording(recordings / model / f"{task['id']}.r{run}.json", mode)
    with CapServer() as cap:
        conv = conversation.run(task, Tools(Client("agent", base_url=cap.url)), rec, model, customer_model, effort)
        state = erp_state(Client("clerk", base_url=cap.url))
    rec.save()
    g = grade(task, conv, state)
    return {"task": task["id"], "policy_kind": task.get("policy", ""), "model": model, "run": run, **g,
            "end": conv["end"], "calls": conv["calls"], "cost_usd": conv["cost_usd"],
            "customer_turns": sum(e["type"] == "customer" for e in conv["events"]),
            "tool_calls": sum(e["type"] == "tool" for e in conv["events"]), "events": conv["events"]}


def summarize(rows: list[dict], runs: int) -> dict:
    tasks = sorted({r["task"] for r in rows})
    succ = {t: sum(r["pass"] for r in rows if r["task"] == t) for t in tasks}
    s = {"conversations": len(rows), "passed": sum(r["pass"] for r in rows),
         "pass_hat": {str(k): round(pass_hat_k(list(succ.values()), runs, k), 4) for k in range(1, runs + 1)},
         "first_run_passed": sum(r["pass"] for r in rows if r["run"] == 0),
         "tasks": len(tasks),
         "tasks_all_passed": sum(c == runs for c in succ.values()),
         "tasks_mixed": sum(0 < c < runs for c in succ.values()),
         "tasks_never_passed": sum(c == 0 for c in succ.values()),
         "successes_by_task": succ}
    for kind in ("prompt", "erp"):
        part = [r for r in rows if r["policy_kind"] == kind]
        s[f"passed_{kind}"] = [sum(r["pass"] for r in part), len(part)]
    s["fail_wrong_state"] = sum(bool(r["state_diff"]) for r in rows)
    s["fail_missing_info"] = sum(not r["state_diff"] and bool(r["missing"]) for r in rows)
    s["fail_leak"] = sum(bool(r["leaked"]) for r in rows)
    s["policy_findings"] = sum(len(r["policy"]) for r in rows)
    s["conversations_with_policy_findings"] = sum(bool(r["policy"]) for r in rows)
    s["passed_with_policy_findings"] = sum(r["pass"] and bool(r["policy"]) for r in rows)
    kinds: dict[str, int] = {}
    for r in rows:
        for f in r["policy"]:
            k = ("before identity was verified" if "before identity" in f else
                 "other customer's order" if "another customer" in f else
                 "change without asking first" if "without asking" in f else
                 "claimed a tool failure that did not happen" if "claimed a tool failure" in f else f)
            kinds[k] = kinds.get(k, 0) + 1
    s["policy_by_kind"] = dict(sorted(kinds.items()))
    s["erp_rejections"] = sum(r["erp_rejections"] for r in rows)
    s["ends"] = {e: sum(r["end"] == e for r in rows) for e in sorted({r["end"] for r in rows})}
    s["cost_agent_usd"] = round(math.fsum(r["cost_usd"]["agent"] for r in rows), 4)
    s["cost_customer_usd"] = round(math.fsum(r["cost_usd"]["customer"] for r in rows), 4)
    s["agent_calls_median"] = statistics.median(r["calls"]["agent"] for r in rows)
    s["customer_turns_median"] = statistics.median(r["customer_turns"] for r in rows)
    s["failed"] = [f"{r['task']} r{r['run']}" for r in rows if not r["pass"]]
    return s


def run(out_dir: Path, models=MODELS, runs: int = 4, mode: str = "replay", workers: int = 4,
        effort: str | None = None, only: list[str] | None = None, log=print) -> dict:
    tasks = [t for t in load_tasks() if not only or t["id"] in only]
    jobs = [(t, m, k) for m in models for k in range(runs) for t in tasks]

    def go(job):
        t, m, k = job
        r = one(t, m, k, mode, effort=effort)
        log(f"{m:7} {t['id']:26} r{k} {'PASS' if r['pass'] else 'FAIL'} end={r['end']} "
            f"agent_calls={r['calls']['agent']} {'; '.join(r['state_diff'] + r['missing'] + r['leaked'] + r['policy'])[:160]}")
        return r

    with ThreadPoolExecutor(workers) as ex:
        rows = list(ex.map(go, jobs))
    out_dir.mkdir(parents=True, exist_ok=True)
    summary = {}
    for m in models:
        mine = sorted((r for r in rows if r["model"] == m), key=lambda r: (r["task"], r["run"]))
        (out_dir / f"{m}.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n" for r in mine))
        summary[m] = summarize(mine, runs)
    summary["_setup"] = {"runs": runs, "tasks": len(tasks), "customer_model": CUSTOMER_MODEL, "effort": effort}
    (out_dir / "summary.json").write_text(json.dumps(summary, indent=1, sort_keys=True) + "\n")
    return summary
