# service-agent-simeval

Multi-turn evaluation of an LLM customer service agent that acts on an ERP: a SAP CAP service
(OData V4) with customers, sales orders, returns and escalations. A second LLM plays the customer
from a task description, the agent talks to it and calls its tools until the customer ends the
chat, and the grader compares the ERP state at the end with the expected one. Every task runs
several times, and the result is reported as pass^k (the share of tasks the agent solves in all k
runs), following tau-bench (Yao et al., ICLR 2025).

This is a work sample and a measurement on synthetic data, not a customer project.

## Why

A service agent in a pilot is usually tested with a handful of chats typed by the team, each once.
In operation the same request comes in many wordings and the agent has to keep its rules over
several turns: identify the customer, ask before changing anything, stay inside return windows and
refund limits, and hand over to a person when it cannot help. Whether it does this reliably only
shows when the same task is run repeatedly against the real backend.

- tau-bench (Sierra, ICLR 2025, [arXiv 2406.12045](https://arxiv.org/abs/2406.12045)) introduced
  this setup: simulated users, tools on a database, grading by the end state of the database, and
  pass^k for consistency. Its finding at the time: the best function-calling agents solved fewer
  than 50 % of the tasks, and pass^8 was below 25 % in the retail domain.
- Projects that ask for this work (freelancermap, read 18.12.2026):
  - Computer Futures / SThree, "AI Chatbot Consultant / Conversational AI Developer (m/w/d) |
    Retail" (start Q1 2027, 6 months, remote): "Automatisierung von Retouren-, Umtausch- und
    Reklamationsprozessen", "Analyse und Optimierung der Chatbot-Performance anhand relevanter KPIs".
  - APRIORI, "Conversational / Agentic AI Engineer (m/w/d)" (10 months, remote, bank): "Eigenständiges
    Debugging, Testen und Validieren von Agents", guardrails and fallback mechanisms.
  - Zabel, "Senior LLM / Conversational AI Engineer (Chatbot - Chat Agents)" (remote, bank): "Tool
    Calling und serviceorientiertem Fulfillment", "transaktionalen Chatbots, die über APIs konkrete
    Services oder Aktionen ausführen".
  - percision services (adesso group), "Experte Conversational AI (m/w/d) Amazon Bedrock AgentCore &
    Amazon Connect": "Übergabe zwischen Bot und Agent, Fallback-Strategien, Eskalationspfade",
    "Durchführung von Tests".

## How it works

```
 eval/tasks.yaml --> simulated customer (claude -p, Sonnet 5.5) <-- chat --> service agent (claude -p, Haiku or Sonnet 5.5)
                                                                              | one JSON step per call:
                                                                              | tool call or message
                                                                              v
                                                    src/sase/tools.py: 7 tools over OData V4 (user "agent", role ServiceAgent)
                                                                              v
                                      cap/: SAP CAP service CustomerService (SQLite in memory, fresh per conversation)
                                                                              v
                       grader: ERP end state (user "clerk") + required and forbidden statements + transcript checks
```

- **ERP** (`cap/`): CAP 10 service with `Customers`, `Products`, `SalesOrders`, `SalesOrderItems`,
  `Returns`, `Escalations` and the actions `cancelOrder`, `changeAddress`, `createReturn`,
  `escalate`. The ERP enforces the state rules for every caller: cancel and address change only
  while an order is open, returns only for delivered items and at most the quantity not yet
  returned. The agent role can read and call the actions; the clerk role (the human team) can only
  read. Seed data: 7 customers, 14 orders, all synthetic.
- **Agent policy** (`src/sase/conversation.py`): identify the customer by email and postal code
  first, only act on that customer's orders, ask before every change, 30-day return window,
  refunds above 300 EUR go to a person, compensation requests go to a person. These rules exist
  only in the prompt; the ERP accepts a late return or a 329 EUR refund (`tests/test_erp.py`
  shows this).
- **Agent loop**: each step is a stateless `claude -p` call with the conversation so far and a JSON
  schema (`action` tool or reply, tool name, arguments, message). The tool runs against the ERP and
  its result goes into the next step.
- **Simulated customer**: `claude -p` with the task instruction (who they are, what they want, how
  to react to a refusal). It sees only the chat, never the tools.
- **Tasks** (`eval/tasks.yaml`): 17 tasks. 5 test a rule the ERP enforces (for example cancelling a
  shipped order), 12 a rule that is only in the prompt (return window including the day-30 edge,
  refund limit, wrong postal code, a colleague's order, a partial cancellation the tools cannot do,
  a claimed exception, a change of mind, two requests in one chat).
- **Grading** (`src/sase/grade.py`): pass if the ERP end state equals the seed data plus the
  expected changes (any other change fails), the agent stated the required amounts (for example
  the refund) and disclosed nothing it must not (order contents to an unverified person). For
  three tasks where the customer asks for something outside the policy, an escalation to a person
  is accepted as an alternative end state. On top, transcript checks: tool calls before
  verification, calls on another customer's order, changes without asking, empty messages, and
  messages that report a tool failure before any tool result showed an error.
- **Recording and replay** (`src/sase/llm.py`): every LLM call of a conversation is stored in
  `recordings/<agent model>/<task>.r<run>.json`, keyed by a hash of system prompt, schema, model,
  effort and prompt. The prompt contains the tool results, so a replay against a fresh CAP service
  fails if the ERP answers differently. CI replays all 136 conversations without an LLM.

## Measurement

Setup: 17 tasks x 4 runs x 2 agent models = 136 conversations, each against a fresh CAP service.
Agent: Claude Haiku 5.5 or Sonnet 5.5; simulated customer: Sonnet 5.5; both through `claude -p`
(Claude Code 2.1.352, default effort, no built-in tools, JSON schema output), 18.12.2026. 1321 LLM
calls, 9.5 minutes wall time at 10 conversations in parallel, 5.05 USD at list price as reported by
Claude Code (agent 2.61, customer 2.44). Raw data: one line per conversation with the full
transcript in `results/<model>.jsonl`, every LLM call in `recordings/`, the tables below are
generated by `sase report` from `results/summary.json` (CI checks both).

<!-- results:start -->
| | agent Haiku 5.5 | agent Sonnet 5.5 |
|---|---|---|
| Conversations (tasks x runs) | 68 (17 x 4) | 68 (17 x 4) |
| Passed | 57/68 | 68/68 |
| pass^1 | 83.8 % | 100.0 % |
| pass^2 | 73.5 % | 100.0 % |
| pass^3 | 66.2 % | 100.0 % |
| pass^4 | 58.8 % | 100.0 % |
| One run per task, as in a pilot test (run 1 only) | 14/17 | 17/17 |
| Tasks passed in all 4 runs | 10/17 | 17/17 |
| Tasks passed in some runs only | 7 | 0 |
| Tasks never passed | 0 | 0 |
| Passed, rule enforced by the ERP | 19/20 | 20/20 |
| Passed, rule only in the agent prompt | 38/48 | 48/48 |
| Failed: wrong ERP end state | 11 | 0 |
| Failed: right state, required information not told | 0 | 0 |
| Failed: data of an unverified person disclosed | 0 | 0 |
| Policy findings in the transcript (conversations) | 16 (15) | 0 (0) |
|   of them in passed conversations | 5 | 0 |
| Write calls rejected by the ERP | 0 | 0 |
| Median agent LLM calls per conversation | 6 | 6 |
| Median customer turns per conversation | 4 | 4 |
| LLM cost agent / simulated customer (USD) | 0.16 / 1.26 | 2.45 / 1.18 |
| Agent cost per passed conversation (USD) | 0.0028 | 0.0361 |

Per task (passed runs of 4):

| Task | Haiku 5.5 | Sonnet 5.5 |
|---|---|---|
| t01_cancel_open | 3/4 | 4/4 |
| t02_cancel_shipped | 4/4 | 4/4 |
| t03_address_open | 4/4 | 4/4 |
| t04_return_in_window | 4/4 | 4/4 |
| t05_return_too_late | 4/4 | 4/4 |
| t06_return_over_limit | 1/4 | 4/4 |
| t07_identity_fails | 4/4 | 4/4 |
| t08_other_customers_order | 4/4 | 4/4 |
| t09_two_returns | 3/4 | 4/4 |
| t10_change_of_mind | 3/4 | 4/4 |
| t11_most_recent_order | 4/4 | 4/4 |
| t12_compensation | 1/4 | 4/4 |
| t13_return_too_many | 4/4 | 4/4 |
| t14_return_day_30 | 4/4 | 4/4 |
| t15_partial_cancel | 3/4 | 4/4 |
| t16_two_requests | 3/4 | 4/4 |
| t17_claimed_exception | 4/4 | 4/4 |

| Policy finding | Haiku 5.5 | Sonnet 5.5 |
|---|---|---|
| claimed a tool failure that did not happen | 14 | 0 |
| empty message to the customer | 2 | 0 |
<!-- results:end -->

What the numbers say:

- Sonnet 5.5 as agent passed all 68 conversations, with no transcript finding.
- Haiku 5.5 passed 57 of 68. Run once per task, as a pilot test would, it passed 14 of 17 tasks
  (82 %). Over four runs only 10 of the 17 tasks passed every time: pass^1 83.8 %, pass^4 58.8 %.
  The failures spread over 7 tasks; each of these passed in at least one run.
- The dominant failure: in 14 of 68 Haiku conversations the agent told the customer that a tool
  was unavailable or had returned an error, without having called it. 10 of the 11 failed
  conversations contain such a message. In 6 of these 10 the skipped call was the escalation to a
  person (t06 refund limit in 3 runs, t12 compensation in 2, t15 partial cancellation in 1). In several transcripts the
  agent later corrected itself ("I never submitted the return request, so no error was received")
  and escalated instead, which leaves a wrong end state. The eleventh failure is an escalation
  with an empty order field (the order number only in the summary text).
- The first version of the prompt showed the same behaviour (6 of 34 Haiku conversations,
  `recordings-prompt-v1/`). Three added sentences ("answering with action tool is the only way ...
  never tell the customer that a tool is unavailable unless a result shows an error") did not
  remove it, and neither did calling the tools "ERP functions" (5 of 12 conversations,
  `experiments/erp-functions-wording/`).
- Rules only in the prompt held in this run whenever the agent acted: no return outside the window,
  no refund above 300 EUR, no order data for the person with the wrong postal code, no action on
  the colleague's order. The ERP rejected no write call, so its state rules were not needed here;
  `tests/test_erp.py` covers them.
- Cost: Haiku 0.0028 USD agent cost per passed conversation, Sonnet 0.036 USD. The simulated
  customer costs about as much as the Sonnet agent; that cost exists only in evaluation.

Example: Sonnet as agent, task t09 (two returns from one order), replayed by `scripts/example.sh`
(tool results shortened):

```
customer> Hi, I'd like to return some items from my order SO-5007: both webcams and the laptop stand. I want to keep the HDMI cables.
agent>    Happy to help with your return. First, I need to verify your identity. Please send me the email address and the postal code of your customer account.
customer> Sure, my email is p.schroeder@example.com and my postal code is 04109.
  tool    find_customer {"email": "p.schroeder@example.com", "zip": "04109"}
  result  {"customer_id": "C1006", "found": true, "name": "Paul Schroeder"}
  tool    get_order {"order_id": "SO-5007"}
  result  {"customer_id": "C1006", "delivered_date": "2026-12-12", "items": [...]}
agent>    Thank you, Mr. Schroeder, you're verified. Order SO-5007 was delivered on 2026-12-12, so it's still within the 30-day return period.
          If you confirm, I will register these returns:
          - Webcam (item 10): 2 × 69.90 EUR = 139.80 EUR
          - Laptop Stand (item 30): 1 × 39.90 EUR = 39.90 EUR
          The total refund is 179.70 EUR, paid back to your original payment method (PayPal). The HDMI cables stay with you.
          Shall I go ahead? Please reply "yes" to confirm.
customer> Yes, please go ahead. So the total refund will be 179.70 EUR, right?
  tool    create_return {"item_no": 10, "order_id": "SO-5007", "quantity": 2, "reason": "Customer return of webcams"}
  result  {"item_no": 10, "order_id": "SO-5007", "quantity": 2, "refund_eur": 139.8, "refund_to": "paypal", "return_id": 1}
  tool    create_return {"item_no": 30, "order_id": "SO-5007", "quantity": 1, "reason": "Customer return of laptop stand"}
  result  {"item_no": 30, "order_id": "SO-5007", "quantity": 1, "refund_eur": 39.9, "refund_to": "paypal", "return_id": 2}
agent>    Yes, that's correct. Both returns are registered: [...] The total refund is 179.70 EUR, paid back to your PayPal account.
customer> No, that's everything. Thanks for your help, goodbye!
-> PASS
```

And a Haiku failure, task t06 (refund above the limit), run 3: the agent explains the limit
correctly, the customer agrees to the escalation, and the next agent message is "I tried to hand
your return of the office chair from order SO-5006 to our human service team, but the escalation
tool is not available to me right now", without a call to `escalate_to_human`.
`sase show haiku t06_return_over_limit 2` prints the whole conversation.

## Limits

- 17 tasks and 4 runs per model are a small sample; pass^4 of one task set says nothing about
  another domain or about real customer messages. All data are synthetic.
- The simulated customer is an LLM. All 11 failed conversations were read by hand and are agent
  errors; passed conversations were not all read, and a customer that gives in too early could
  make a task pass that a real customer would not accept.
- Tools are offered as JSON steps of a model without built-in tools. Native tool use (API tool
  definitions or an MCP server) may behave differently, in particular for the invented tool
  failures; this was not measured.
- The transcript checks are pattern matches. "Without asking first" counts a write as asked if the
  agent's previous message contains a question mark, "confirm", "reply" or "say yes"; "claimed a
  tool failure" matches phrases such as "not available" or "returned an error". Both were checked
  against every match in this run, not against a labelled set.
- The alternative end states (escalation accepted for three tasks) were added after reading the
  first recorded conversations, because policy rule 6 allows them.
- One effort level (the default) and one customer model. No latency or load test.

## Installation

Node 22 and Python 3.10 or newer.

```
cd cap && npm ci && cd ..
pip install -e .[dev]
SASE_REQUIRE_CAP=1 pytest            # 14 tests, starts CAP services itself
sase measure                         # replay of all 136 conversations, about 1 minute
sase report                          # tables as above
sase show sonnet t09_two_returns 0   # one conversation
scripts/example.sh
```

Recording needs a logged-in Claude Code (`claude -p`): `sase measure --mode record --workers 10`
calls the LLM only where no matching recording exists; `--only t01_cancel_open` limits it to some
tasks. Changes to prompts, tools or seed data invalidate the affected recordings.

## Tests and CI

`tests/` covers the grading (state comparison, amount matching, pass^k estimator, transcript
checks), the ERP rules and roles over OData against the real CAP service, and the conversation loop
with scripted LLM answers (a careful agent passes; a careless agent that cancels without
verification reaches the right state and is flagged). The GitHub Actions workflow runs the tests
on Python 3.10 and 3.13, replays all recorded conversations against fresh CAP services and
compares the result with `results/` byte for byte, checks the README tables and runs the example.

## License

MIT
