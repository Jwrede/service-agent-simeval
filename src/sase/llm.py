"""claude -p calls with recording and replay.

One conversation = one recording file (recordings/<agent model>/<task>.r<run>.json) holding every
LLM call of that conversation in order: agent steps and simulated customer turns. Each call is
keyed by a hash of system prompt, JSON schema, model, effort and prompt. Replay walks the list and
refuses a call whose key differs (prompt, policy, tool result or ERP data changed). Record mode
reuses matching calls from the start of an existing file and calls claude -p from the first
mismatch on.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path


class LLMError(Exception):
    pass


def key(system: str, schema: dict, model: str, effort: str | None, prompt: str) -> str:
    h = hashlib.sha256()
    for part in (system, json.dumps(schema, sort_keys=True), model, str(effort), prompt):
        h.update(part.encode())
        h.update(b"\0")
    return h.hexdigest()[:16]


@dataclass
class Answer:
    output: dict | None
    cost_usd: float
    duration_ms: int
    error: str = ""


def claude_p(system: str, schema: dict, model: str, effort: str | None, prompt: str, timeout: int = 180) -> dict:
    cmd = ["claude", "-p", "--model", model, "--tools", "", "--strict-mcp-config", "--mcp-config",
           '{"mcpServers":{}}', "--setting-sources", "", "--no-session-persistence",
           "--system-prompt", system, "--output-format", "json", "--json-schema", json.dumps(schema),
           "--max-budget-usd", "0.50"]
    if effort:
        cmd += ["--effort", effort]
    rec = {"model": model, "effort": effort, "output": None, "cost_usd": 0.0, "duration_ms": 0}
    t0 = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="sase-") as tmp:
        try:
            p = subprocess.run(cmd, input=prompt, capture_output=True, text=True, timeout=timeout, cwd=tmp)
        except subprocess.TimeoutExpired:
            rec.update(error=f"timeout after {timeout}s", duration_ms=int((time.monotonic() - t0) * 1000))
            return rec
    try:
        out = json.loads(p.stdout)
    except json.JSONDecodeError:
        rec.update(error=(p.stderr or p.stdout)[:300], duration_ms=int((time.monotonic() - t0) * 1000))
        return rec
    rec.update(cost_usd=out.get("total_cost_usd") or 0.0, duration_ms=out.get("duration_ms") or 0,
               resolved_models=sorted((out.get("modelUsage") or {}).keys()))
    if out.get("is_error") or out.get("structured_output") is None:
        rec["error"] = str(out.get("result") or out.get("subtype"))[:300]
    else:
        rec["output"] = out["structured_output"]
    return rec


class Recording:
    """mode "replay": recorded calls only. mode "record": reuse the matching prefix, then call claude -p."""

    def __init__(self, path: Path, mode: str = "replay", caller=claude_p):
        self.path, self.mode, self.caller = Path(path), mode, caller
        self.calls: list[dict] = []
        self.old: list[dict] = json.loads(self.path.read_text())["calls"] if self.path.exists() else []
        if mode == "replay" and not self.path.exists():
            raise LLMError(f"no recording {self.path}; run `sase measure --mode record`")
        self.diverged = False

    def ask(self, role: str, system: str, schema: dict, model: str, effort: str | None, prompt: str) -> Answer:
        k = key(system, schema, model, effort, prompt)
        i = len(self.calls)
        if not self.diverged and i < len(self.old) and self.old[i]["key"] == k:
            rec = self.old[i]
        elif self.mode == "replay":
            raise LLMError(f"{self.path}: call {i} ({role}) does not match the recording; record again")
        else:
            self.diverged = True
            rec = {**self.caller(system, schema, model, effort, prompt), "key": k, "role": role, "prompt": prompt}
        self.calls.append(rec)
        return Answer(rec["output"], rec.get("cost_usd") or 0.0, rec.get("duration_ms") or 0, rec.get("error", ""))

    def save(self):
        if self.mode == "replay":
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps({"calls": self.calls}, indent=1, ensure_ascii=False, sort_keys=True) + "\n")
