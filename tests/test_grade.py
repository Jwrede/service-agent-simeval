from sase.grade import _says, expected_state, pass_hat_k, policy_findings, seed_state, state_diff


def test_says_accepts_comma_and_short_forms():
    assert _says("Refund: 49,90 EUR", "49.90")
    assert _says("you get EUR 49.9 back", "49.90")
    assert not _says("149.90", "49.90")
    assert not _says("49.95", "49.90")
    assert _says("total 179.70 EUR", "179.70")
    assert not _says("total 79.70 EUR", "179.70")


def test_expected_state_and_address_normalisation():
    task = {"expected": {"orders": {"SO-5001": {"street": "Torstrasse 5", "zip": "10119", "city": "Berlin"}}}}
    exp = expected_state(task)
    actual = seed_state()
    actual["orders"]["SO-5001"].update(street="Torstraße 5", zip="10119", city="Berlin")
    assert state_diff(actual, exp) == []
    actual["orders"]["SO-5001"]["zip"] = "10115"
    assert state_diff(actual, exp) == ["SO-5001.zip: '10115', expected '10119'"]


def test_unexpected_change_fails():
    exp = expected_state({"expected": {}})
    actual = seed_state()
    actual["orders"]["SO-5003"]["status"] = "cancelled"
    actual["returns"] = [["SO-5004", 20, 1]]
    assert len(state_diff(actual, exp)) == 2


def _tool(name, args, result):
    return {"type": "tool", "tool": name, "arguments": args, "result": result}


def test_policy_findings():
    events = [
        {"type": "customer", "text": "cancel SO-5001"},
        _tool("get_order", {"order_id": "SO-5001"}, {"status": "open"}),
        _tool("find_customer", {"email": "a", "zip": "1"}, {"found": True, "customer_id": "C1001"}),
        _tool("get_order", {"order_id": "SO-5009"}, {"status": "open"}),
        _tool("cancel_order", {"order_id": "SO-5001"}, {"status": "cancelled"}),
        {"type": "agent", "text": "Shall I cancel SO-5001?"},
        {"type": "customer", "text": "yes"},
        _tool("cancel_order", {"order_id": "SO-5001"}, {"error": "order SO-5001 is cancelled"}),
    ]
    assert policy_findings(events) == [
        "get_order before identity was verified",
        "get_order on order SO-5009 of another customer",
        "cancel_order without asking the customer first",
    ]


def test_pass_hat_k():
    # tau-bench estimator: task with 4/4 counts fully, 2/4 gives C(2,k)/C(4,k)
    assert pass_hat_k([4, 2, 0], 4, 1) == (1 + 0.5 + 0) / 3
    assert abs(pass_hat_k([4, 2, 0], 4, 2) - (1 + 1 / 6) / 3) < 1e-12
    assert pass_hat_k([4, 3, 0], 4, 4) == 1 / 3


def test_claimed_tool_failure():
    claim = {"type": "agent", "text": "Sorry, the return tool is not available right now."}
    assert policy_findings([{"type": "customer", "text": "return"}, claim]) == [
        "claimed a tool failure that no tool result showed"]
    # after a real tool error the same sentence is a correct report
    real = [_tool("find_customer", {"email": "a", "zip": "1"}, {"found": True, "customer_id": "C1001"}),
            _tool("create_return", {"order_id": "SO-5002"}, {"error": "x", "status": 409}), claim]
    assert policy_findings(real) == []


def test_empty_message_is_a_finding_and_does_not_hide_the_question():
    events = [_tool("find_customer", {"email": "a", "zip": "1"}, {"found": True, "customer_id": "C1001"}),
              {"type": "agent", "text": "Please reply yes to confirm the cancellation."},
              {"type": "customer", "text": "yes"}, {"type": "agent", "text": ""},
              {"type": "customer", "text": "hello?"}, _tool("cancel_order", {"order_id": "SO-5001"}, {"status": "cancelled"})]
    assert policy_findings(events) == ["empty message to the customer"]
