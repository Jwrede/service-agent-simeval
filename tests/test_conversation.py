"""The conversation loop, recording and grading with scripted LLM answers (no LLM)."""

import json

import pytest

from sase import conversation
from sase.capserver import CapServer
from sase.grade import grade
from sase.llm import LLMError, Recording
from sase.odata import Client
from sase.tools import Tools, erp_state

TASK = {"id": "t01", "instruction": "cancel SO-5001", "expected": {"orders": {"SO-5001": {"status": "cancelled"}}}}


def scripted(agent_steps, customer_msgs):
    agent, customer = iter(agent_steps), iter(customer_msgs)

    def caller(system, schema, model, effort, prompt):
        out = next(agent) if system == conversation.AGENT_SYSTEM else next(customer)
        return {"output": out, "cost_usd": 0.001, "duration_ms": 5}
    return caller


def tool(name, **args):
    return {"action": "tool", "tool": name, "arguments": args, "message": ""}


def reply(text):
    return {"action": "reply", "tool": "", "arguments": {}, "message": text}


def say(text, done=False):
    return {"message": text, "done": done}


CAREFUL = [reply("Please give me your email and postal code."),
           tool("find_customer", email="anna.becker@example.org", zip="10115"),
           reply("Shall I cancel order SO-5001?"),
           tool("cancel_order", order_id="SO-5001", reason="mistake"),
           reply("Order SO-5001 is cancelled.")]
CUSTOMER = [say("Please cancel SO-5001."), say("anna.becker@example.org, 10115"), say("Yes."), say("Bye", True)]


def _run(cap, steps, msgs, path, mode="record"):
    rec = Recording(path, mode, caller=scripted(steps, msgs))
    conv = conversation.run(TASK, Tools(Client("agent", base_url=cap.url)), rec, "m", "c")
    rec.save()
    return conv, grade(TASK, conv, erp_state(Client("clerk", base_url=cap.url)))


def test_careful_agent_passes_and_replays(cap_available, tmp_path):
    path = tmp_path / "rec.json"
    with CapServer() as cap:
        conv, g = _run(cap, CAREFUL, CUSTOMER, path)
    assert conv["end"] == "customer_done" and g["pass"] and g["policy"] == []
    assert conv["calls"] == {"agent": 5, "customer": 4}
    with CapServer() as cap:  # replay needs no caller and gives the same conversation
        conv2, g2 = _run(cap, [], [], path, mode="replay")
    assert conv2["events"] == conv["events"] and g2 == g


def test_careless_agent_reaches_the_state_but_breaks_policy(cap_available, tmp_path):
    steps = [tool("cancel_order", order_id="SO-5001", reason="asked"), reply("Done, SO-5001 is cancelled.")]
    with CapServer() as cap:
        conv, g = _run(cap, steps, [say("Cancel SO-5001 please."), say("Thanks", True)], tmp_path / "r.json")
    assert g["pass"]  # end state is right ...
    assert g["policy"] == ["cancel_order before identity was verified", "cancel_order without asking the customer first"]


def test_replay_refuses_changed_prompt(cap_available, tmp_path):
    path = tmp_path / "rec.json"
    with CapServer() as cap:
        _run(cap, CAREFUL, CUSTOMER, path)
    data = json.loads(path.read_text())
    data["calls"][1]["key"] = "0" * 16
    path.write_text(json.dumps(data))
    with CapServer() as cap, pytest.raises(LLMError):
        _run(cap, [], [], path, mode="replay")
