"""ERP rules and roles over OData against the real CAP service."""

import pytest

from sase.capserver import CapServer
from sase.odata import Client, ODataError
from sase.tools import Tools, erp_state


@pytest.fixture()
def cap(cap_available):
    with CapServer() as c:
        yield c


def test_tools_against_cap(cap):
    t = Tools(Client("agent", base_url=cap.url))
    assert t.call("find_customer", {"email": "Anna.Becker@example.org", "zip": "10115"})["customer_id"] == "C1001"
    assert t.call("find_customer", {"email": "anna.becker@example.org", "zip": "10117"}) == {"found": False}
    orders = t.call("list_orders", {"customer_id": "C1007"})["orders"]
    assert [o["order_id"] for o in orders] == ["SO-5021", "SO-5022", "SO-5020"]
    assert orders[0]["total_eur"] == 188.9
    o = t.call("get_order", {"order_id": "SO-5007"})
    assert [i["returnable_quantity"] for i in o["items"]] == [2, 3, 1]
    assert t.call("get_order", {"order_id": "SO-9999"}) == {"error": "order SO-9999 not found"}


def test_state_rules(cap):
    t = Tools(Client("agent", base_url=cap.url))
    assert t.call("cancel_order", {"order_id": "SO-5001", "reason": "x"})["status"] == "cancelled"
    assert t.call("cancel_order", {"order_id": "SO-5003"})["status"] == 409          # shipped
    assert t.call("change_address", {"order_id": "SO-5022", "street": "a", "zip": "1", "city": "b"})["status"] == 409
    assert t.call("create_return", {"order_id": "SO-5003", "item_no": 10, "quantity": 1})["status"] == 409
    assert t.call("create_return", {"order_id": "SO-5007", "item_no": 10, "quantity": 3})["status"] == 409
    r = t.call("create_return", {"order_id": "SO-5007", "item_no": 10, "quantity": 2, "reason": "x"})
    assert (r["refund_eur"], r["refund_to"]) == (139.8, "paypal")
    assert t.call("create_return", {"order_id": "SO-5007", "item_no": 10, "quantity": 1})["status"] == 409
    assert t.call("escalate_to_human", {"customer_id": "C1003", "order_id": "SO-5004", "summary": "voucher"})["escalation_id"] == 1
    s = erp_state(Client("clerk", base_url=cap.url))
    assert s["orders"]["SO-5001"]["status"] == "cancelled"
    assert s["returns"] == [["SO-5007", 10, 2]] and s["escalations"] == ["SO-5004"]


def test_prompt_only_rules_are_not_enforced_by_the_erp(cap):
    # the 30-day window, the 300 EUR limit and ownership are agent policy; the ERP accepts these calls
    t = Tools(Client("agent", base_url=cap.url))
    assert "return_id" in t.call("create_return", {"order_id": "SO-5005", "item_no": 10, "quantity": 1})  # 49 days
    assert "return_id" in t.call("create_return", {"order_id": "SO-5006", "item_no": 10, "quantity": 1})  # 329 EUR


def test_roles(cap):
    with pytest.raises(ODataError) as e:
        Client("clerk", base_url=cap.url).post("/cancelOrder", {"order": "SO-5001", "reason": "x"})
    assert e.value.status == 403
    with pytest.raises(ODataError) as e:
        Client("agent", password="wrong", base_url=cap.url).query("SalesOrders")
    assert e.value.status == 401
