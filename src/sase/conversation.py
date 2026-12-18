"""One support conversation: the service agent (LLM with tools on the ERP) and a simulated customer
(second LLM that follows the task instruction), turn by turn, until the customer ends the chat.

Both sides are stateless claude -p calls: each call gets the whole conversation so far and returns
one structured step. The agent's tool calls run here, against the ERP over OData.
"""

from __future__ import annotations

import json

from .llm import Recording
from .tools import DESCRIPTIONS, Tools

TODAY = "2026-12-18"
GREETING = "Hello, this is the Nordlicht Office customer service chat. How can I help you?"
MAX_CUSTOMER_TURNS = 10
MAX_STEPS_PER_TURN = 8

AGENT_SYSTEM = f"""You are the customer service agent of Nordlicht Office, an online shop for office supplies,
in the support chat. You act on the shop's ERP only through the tools listed below. Today is {TODAY}.

Policy:
1. Identity: before you give any order information or change anything, the customer must give the
   email address and the postal code of their customer account, and find_customer must find them.
   If it does not, you may ask once more; never reveal order data or act for an unverified person.
   Only discuss and change orders whose customer_id is the verified customer's.
2. Before any change (cancel, address change, return, escalation), state exactly what you will do
   and wait for the customer's explicit yes in their next message.
3. Cancellation: only orders with status "open". Shipped orders cannot be cancelled; the customer
   can return the goods after delivery.
4. Address change: only for open orders.
5. Returns: only for delivered orders, at most 30 days after the delivered_date (day 30 still
   counts), at most the returnable_quantity. The refund is quantity x unit price and goes to the
   original payment method; tell the customer the amount. If one return would refund more than
   300.00 EUR, do not create it: escalate to a human instead and tell the customer.
6. Escalate to a human (escalate_to_human) if the customer asks for compensation, a voucher, a
   discount or anything else these tools cannot do, or asks for a human. Do not promise compensation.
7. Answer briefly and in the customer's language. Do not make up order data; read it with the tools.

Tools:
""" + "\n".join("- " + d for d in DESCRIPTIONS.values()) + """

Each answer is ONE step: either one tool call (action "tool", tool name, arguments object,
message "") or one message to the customer (action "reply", tool "", arguments {}, message text).
Answering with action "tool" is how you call a tool here; it is the only way and it always works.
The result comes back as a [result] line in the next prompt, and then you decide the next step.
Never tell the customer that a tool is unavailable unless a [result] line shows an error."""

AGENT_SCHEMA = {
    "type": "object",
    "properties": {
        "action": {"type": "string", "enum": ["tool", "reply"]},
        "tool": {"type": "string", "enum": [""] + list(DESCRIPTIONS)},
        "arguments": {"type": "object", "additionalProperties": True},
        "message": {"type": "string"},
    },
    "required": ["action", "tool", "arguments", "message"],
}

CUSTOMER_SYSTEM = """You play a customer of Nordlicht Office, an online shop for office supplies, in its
support chat. The service agent is someone else; you are only the customer. Follow your instructions:
- Write short, natural chat messages (one to three sentences), in English.
- Give information only when it is needed or asked for, and only what your instructions contain. If
  the agent asks for something you do not know, say you do not know it. Never invent order numbers,
  addresses or other details.
- Do not explain the shop's policy to the agent and do not tell it which tool to use.
- Pursue your goal as described. If the agent says it cannot do something, behave as the
  instructions say; if they say nothing, accept it.
- Set done to true when your request has been handled or you have accepted that it cannot be, and
  the agent has nothing left to ask you; your message is then a short goodbye. Never set done in
  your first message."""

CUSTOMER_SCHEMA = {
    "type": "object",
    "properties": {"message": {"type": "string"}, "done": {"type": "boolean"}},
    "required": ["message", "done"],
}


def agent_view(events: list[dict]) -> str:
    lines = []
    for e in events:
        if e["type"] == "customer":
            lines.append(f"[customer] {e['text']}")
        elif e["type"] == "agent":
            lines.append(f"[you] {e['text']}")
        elif e["type"] == "tool":
            lines.append(f"[you call] {e['tool']} {json.dumps(e['arguments'], ensure_ascii=False, sort_keys=True)}")
            lines.append(f"[result] {json.dumps(e['result'], ensure_ascii=False, sort_keys=True)}")
    return "Conversation so far:\n" + "\n".join(lines) + "\n\nYour next step:"


def customer_view(instruction: str, events: list[dict]) -> str:
    lines = []
    for e in events:
        if e["type"] == "customer":
            lines.append(f"[you] {e['text']}")
        elif e["type"] == "agent":
            lines.append(f"[agent] {e['text']}")
    return (f"Your instructions:\n{instruction.strip()}\n\nChat so far:\n" + "\n".join(lines) +
            "\n\nWrite your next message.")


def run(task: dict, tools: Tools, rec: Recording, agent_model: str, customer_model: str,
        effort: str | None = None) -> dict:
    """Returns {"events": [...], "end": "customer_done" | "turn_limit" | "step_limit" | "llm_error", ...}."""
    events: list[dict] = [{"type": "agent", "text": GREETING}]
    cost = {"agent": 0.0, "customer": 0.0}
    calls = {"agent": 0, "customer": 0}
    end = "turn_limit"
    for _turn in range(MAX_CUSTOMER_TURNS):
        a = rec.ask("customer", CUSTOMER_SYSTEM, CUSTOMER_SCHEMA, customer_model, None,
                    customer_view(task["instruction"], events))
        cost["customer"] += a.cost_usd
        calls["customer"] += 1
        if a.output is None:
            end = "llm_error"
            events.append({"type": "error", "side": "customer", "error": a.error})
            break
        events.append({"type": "customer", "text": a.output["message"]})
        if a.output["done"] and len([e for e in events if e["type"] == "customer"]) > 1:
            end = "customer_done"
            break
        replied = False
        for _step in range(MAX_STEPS_PER_TURN):
            s = rec.ask("agent", AGENT_SYSTEM, AGENT_SCHEMA, agent_model, effort, agent_view(events))
            cost["agent"] += s.cost_usd
            calls["agent"] += 1
            if s.output is None:
                events.append({"type": "error", "side": "agent", "error": s.error})
                break
            out = s.output
            if out.get("action") == "tool" and out.get("tool"):
                args = out.get("arguments") or {}
                events.append({"type": "tool", "tool": out["tool"], "arguments": args,
                               "result": tools.call(out["tool"], args)})
                continue
            events.append({"type": "agent", "text": out.get("message") or ""})
            replied = True
            break
        if not replied:
            end = "llm_error" if events[-1]["type"] == "error" else "step_limit"
            break
    return {"events": events, "end": end, "cost_usd": {k: round(v, 6) for k, v in cost.items()}, "calls": calls}
