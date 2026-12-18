import sys, re
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from sase import conversation, measure
s = conversation.AGENT_SYSTEM
s = s.replace("You act on the shop's ERP only through the tools listed below.",
              "You act on the shop's ERP only through the ERP functions listed below; you run them yourself by answering with action \"tool\".")
conversation.AGENT_SYSTEM = s
tasks = {t["id"]: t for t in measure.load_tasks()}
jobs = [(tasks[t], k) for t in ["t01_cancel_open", "t14_return_day_30", "t06_return_over_limit", "t15_partial_cancel"] for k in range(3)]
def go(j):
    t, k = j
    r = measure.one(t, "haiku", k, "record", recordings=Path(__file__).resolve().parent / "rec")
    msgs = " ".join(e["text"] for e in r["events"] if e["type"] == "agent")
    print(t["id"], k, r["pass"], bool(re.search("not available|unavailable|returned an error", msgs, re.I)), flush=True)
with ThreadPoolExecutor(6) as ex: list(ex.map(go, jobs))
