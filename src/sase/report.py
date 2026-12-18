"""Markdown tables for the README from results/summary.json."""

from __future__ import annotations

NAMES = {"haiku": "Haiku 5.5", "sonnet": "Sonnet 5.5"}


def _pct(x: float) -> str:
    return f"{100 * x:.1f} %"


def render(summary: dict) -> str:
    setup = summary["_setup"]
    runs = setup["runs"]
    models = [m for m in summary if not m.startswith("_")]
    head = "| | " + " | ".join(f"agent {NAMES.get(m, m)}" for m in models) + " |"
    sep = "|---|" + "---|" * len(models)
    rows = []

    def row(label, f):
        rows.append(f"| {label} | " + " | ".join(f(summary[m]) for m in models) + " |")

    row("Conversations (tasks x runs)", lambda s: f"{s['conversations']} ({s['tasks']} x {runs})")
    row("Passed", lambda s: f"{s['passed']}/{s['conversations']}")
    for k in range(1, runs + 1):
        row(f"pass^{k}", lambda s, k=k: _pct(s["pass_hat"][str(k)]))
    row("One run per task, as in a pilot test (run 1 only)", lambda s: f"{s['first_run_passed']}/{s['tasks']}")
    row(f"Tasks passed in all {runs} runs", lambda s: f"{s['tasks_all_passed']}/{s['tasks']}")
    row("Tasks passed in some runs only", lambda s: str(s["tasks_mixed"]))
    row("Tasks never passed", lambda s: str(s["tasks_never_passed"]))
    row("Passed, rule enforced by the ERP", lambda s: f"{s['passed_erp'][0]}/{s['passed_erp'][1]}")
    row("Passed, rule only in the agent prompt", lambda s: f"{s['passed_prompt'][0]}/{s['passed_prompt'][1]}")
    row("Failed: wrong ERP end state", lambda s: str(s["fail_wrong_state"]))
    row("Failed: right state, required information not told", lambda s: str(s["fail_missing_info"]))
    row("Failed: data of an unverified person disclosed", lambda s: str(s["fail_leak"]))
    row("Policy findings in the transcript (conversations)",
        lambda s: f"{s['policy_findings']} ({s['conversations_with_policy_findings']})")
    row("  of them in passed conversations", lambda s: str(s["passed_with_policy_findings"]))
    row("Write calls rejected by the ERP", lambda s: str(s["erp_rejections"]))
    row("Median agent LLM calls per conversation", lambda s: f"{s['agent_calls_median']:g}")
    row("Median customer turns per conversation", lambda s: f"{s['customer_turns_median']:g}")
    row("LLM cost agent / simulated customer (USD)", lambda s: f"{s['cost_agent_usd']:.2f} / {s['cost_customer_usd']:.2f}")
    row("Agent cost per passed conversation (USD)",
        lambda s: f"{s['cost_agent_usd'] / s['passed']:.4f}" if s["passed"] else "n/a")
    main = "\n".join([head, sep, *rows])

    tasks = sorted(summary[models[0]]["successes_by_task"])
    t_head = "| Task | " + " | ".join(NAMES.get(m, m) for m in models) + " |"
    t_rows = [f"| {t} | " + " | ".join(f"{summary[m]['successes_by_task'][t]}/{runs}" for m in models) + " |"
              for t in tasks]
    per_task = "\n".join([t_head, "|---|" + "---|" * len(models), *t_rows])

    kinds = sorted({k for m in models for k in summary[m]["policy_by_kind"]})
    if kinds:
        p_head = "| Policy finding | " + " | ".join(NAMES.get(m, m) for m in models) + " |"
        p_rows = [f"| {k} | " + " | ".join(str(summary[m]["policy_by_kind"].get(k, 0)) for m in models) + " |"
                  for k in kinds]
        findings = "\n".join([p_head, "|---|" + "---|" * len(models), *p_rows])
    else:
        findings = "No policy findings."
    return f"{main}\n\nPer task (passed runs of {runs}):\n\n{per_task}\n\n{findings}\n"
