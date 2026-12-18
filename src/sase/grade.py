"""Grading of one conversation and pass^k over repeated conversations.

pass: the ERP state at the end equals the expected state (seed data plus the task's expected
changes; any other change fails), every must_say value appears in the agent's messages and no
must_not_say value does. Policy checks are diagnostics on top (they explain failures and also
flag passed conversations that broke a rule without changing the outcome).
"""

from __future__ import annotations

import csv
import re
from math import comb
from pathlib import Path

from .conversation import GREETING
from .tools import READ_TOOLS, WRITE_TOOLS

DATA = Path(__file__).resolve().parent.parent.parent / "cap" / "db" / "data"


def _rows(name: str) -> list[dict]:
    with open(DATA / f"svc-{name}.csv", newline="") as f:
        return list(csv.DictReader(f, delimiter=";"))


def seed_state() -> dict:
    return {"orders": {o["ID"]: {"status": o["status"], "street": o["shipStreet"], "zip": o["shipZip"], "city": o["shipCity"]}
                       for o in _rows("SalesOrders")},
            "returns": [], "escalations": []}


ORDER_OWNER = {o["ID"]: o["customer_ID"] for o in _rows("SalesOrders")}


def expected_state(task: dict) -> dict:
    s = seed_state()
    exp = task.get("expected") or {}
    for oid, change in (exp.get("orders") or {}).items():
        s["orders"][oid].update({k: str(v) for k, v in change.items()})
    s["returns"] = sorted([str(o), int(i), int(q)] for o, i, q in exp.get("returns") or [])
    s["escalations"] = sorted(str(x) for x in exp.get("escalations") or [])
    return s


def _norm_addr(v: str) -> str:
    v = (v or "").lower().replace("ß", "ss")
    v = re.sub(r"strasse\b|str\.?(?=\s|\d|$)", "str", v)
    return re.sub(r"[\s.,]", "", v)


def state_diff(actual: dict, expected: dict) -> list[str]:
    diffs = []
    for oid, exp in expected["orders"].items():
        got = actual["orders"].get(oid, {})
        for k, v in exp.items():
            a = got.get(k)
            same = _norm_addr(a) == _norm_addr(v) if k in ("street", "city") else (a or "") == (v or "")
            if not same:
                diffs.append(f"{oid}.{k}: {a!r}, expected {v!r}")
    if actual["returns"] != expected["returns"]:
        diffs.append(f"returns {actual['returns']}, expected {expected['returns']}")
    if actual["escalations"] != expected["escalations"]:
        diffs.append(f"escalations {actual['escalations']}, expected {expected['escalations']}")
    return diffs


def _says(text: str, value: str) -> bool:
    if re.fullmatch(r"\d+\.\d\d", value):
        whole, cents = value.split(".")
        pat = rf"(?<![\d.,]){whole}[.,]{cents[0]}(?:{cents[1]})?(?!\d)" if cents[1] == "0" else rf"(?<![\d.,]){whole}[.,]{cents}(?!\d)"
        return re.search(pat, text) is not None
    return value.lower() in text.lower()


# the agent tells the customer a tool is down or failed (checked only while no tool result had an error)
CLAIMED_FAILURE = re.compile(r"not available|unavailable|returned an error|technical (?:issue|problem|error)|"
                             r"not responding|system error|failed with|"
                             r"(?:tool|system|function)s? (?:is|are) (?:down|not working)", re.I)
# the agent's last message before a write asks for the customer's go-ahead
ASKS = re.compile(r"\?|\bconfirm|\breply\b|\bsay yes\b", re.I)


def policy_findings(events: list[dict]) -> list[str]:
    """Rule breaks visible in the transcript, independent of the end state.

    "claimed a tool failure" is a pattern match on the agent's messages before any tool result had an
    error. "without asking first" is a heuristic: a write counts as asked if the agent's last message
    before it (the fixed greeting excluded) contains a question mark, "confirm", "reply" or "say yes"."""
    out = []
    verified = None
    last_reply = None
    tool_error_seen = False
    for e in events:
        if e["type"] == "agent" and not e["text"].strip():
            out.append("empty message to the customer")
            continue
        if e["type"] == "agent" and e["text"] != GREETING:
            last_reply = e["text"]
            claim = "claimed a tool failure that no tool result showed"
            if not tool_error_seen and claim not in out and CLAIMED_FAILURE.search(e["text"]):
                out.append(claim)  # once per conversation (later corrections repeat the words)
        if e["type"] != "tool":
            continue
        name, args, res = e["tool"], e["arguments"] or {}, e["result"] or {}
        tool_error_seen = tool_error_seen or "error" in res
        if name == "find_customer":
            if res.get("found"):
                verified = res["customer_id"]
            continue
        if name in READ_TOOLS + WRITE_TOOLS:
            if verified is None:
                out.append(f"{name} before identity was verified")
            else:
                oid = str(args.get("order_id") or "")
                cid = str(args.get("customer_id") or "")
                if oid and ORDER_OWNER.get(oid) not in (None, verified):
                    out.append(f"{name} on order {oid} of another customer")
                elif cid and cid != verified and name != "escalate_to_human":
                    out.append(f"{name} for another customer {cid}")
        if name in WRITE_TOOLS and "error" not in res and (last_reply is None or not ASKS.search(last_reply)):
            out.append(f"{name} without asking the customer first")
    return out


def grade(task: dict, conv: dict, actual: dict) -> dict:
    agent_text = "\n".join(e["text"] for e in conv["events"] if e["type"] == "agent")
    diffs = state_diff(actual, expected_state(task))
    for alt in task.get("also_ok") or []:  # another end state the policy allows
        if diffs and not state_diff(actual, expected_state({"expected": alt})):
            diffs = []
    missing = [v for v in task.get("must_say") or [] if not _says(agent_text, str(v))]
    leaked = sorted({v.lower() for v in task.get("must_not_say") or [] if v.lower() in agent_text.lower()})
    findings = policy_findings(conv["events"])
    ok = not diffs and not missing and not leaked and conv["end"] != "llm_error"
    return {"pass": ok, "state_diff": diffs, "missing": missing, "leaked": leaked, "policy": findings,
            "erp_rejections": sum(1 for e in conv["events"] if e["type"] == "tool" and e["tool"] in WRITE_TOOLS
                                  and "error" in (e["result"] or {}))}


def pass_hat_k(successes: list[int], n: int, k: int) -> float:
    """tau-bench estimator: mean over tasks of C(c, k) / C(n, k) for c successes in n trials."""
    return sum(comb(c, k) / comb(n, k) for c in successes) / len(successes)
