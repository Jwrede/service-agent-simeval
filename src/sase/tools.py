"""The agent's tools: thin wrappers over the OData service of the ERP (user "agent", role ServiceAgent).

Every tool returns a JSON-serialisable dict. ERP errors (409 state rule, 404, 400) come back as
{"error": ...} so the agent sees them like a tool error in any agent framework.
"""

from __future__ import annotations

from .odata import Client, ODataError, quote

WRITE_TOOLS = ("cancel_order", "change_address", "create_return", "escalate_to_human")
READ_TOOLS = ("find_customer", "list_orders", "get_order")

DESCRIPTIONS = {
    "find_customer": "find_customer(email, zip): look up the customer whose email AND postal code both match. "
                     "Returns customer_id and name, or found=false.",
    "list_orders": "list_orders(customer_id): the customer's orders (order_id, status, order_date, delivered_date, total).",
    "get_order": "get_order(order_id): one order with customer_id, status, dates, payment method, shipping address "
                 "and items (item_no, description, quantity, unit_price, returnable_quantity).",
    "cancel_order": "cancel_order(order_id, reason): cancel an open order.",
    "change_address": "change_address(order_id, street, zip, city): change the shipping address of an open order.",
    "create_return": "create_return(order_id, item_no, quantity, reason): register a return for a delivered item; "
                     "the refund (quantity x unit price) goes to the original payment method.",
    "escalate_to_human": "escalate_to_human(customer_id, order_id, summary): hand the case to the human service team "
                         "(order_id may be empty). They contact the customer within one working day.",
}


def _order_view(o: dict) -> dict:
    return {"order_id": o["ID"], "status": o["status"], "order_date": o["orderDate"], "delivered_date": o["deliveredDate"]}


class Tools:
    def __init__(self, client: Client):
        self.c = client

    def call(self, name: str, args: dict) -> dict:
        fn = getattr(self, "t_" + name, None) if name in DESCRIPTIONS else None
        if fn is None:
            return {"error": f"unknown tool {name!r}"}
        try:
            return fn(**{k: v for k, v in (args or {}).items()})
        except TypeError as e:
            return {"error": f"bad arguments for {name}: {e}"}
        except ODataError as e:
            return {"error": e.message, "status": e.status}

    def t_find_customer(self, email: str, zip: str) -> dict:
        rows = self.c.query("Customers", filter=f"tolower(email) eq {quote(str(email).strip().lower())} "
                                                f"and zip eq {quote(str(zip).strip())}")
        if not rows:
            return {"found": False}
        return {"found": True, "customer_id": rows[0]["ID"], "name": rows[0]["name"]}

    def t_list_orders(self, customer_id: str) -> dict:
        orders = self.c.query("SalesOrders", filter=f"customer_ID eq {quote(str(customer_id))}", orderby="orderDate desc")
        out = []
        for o in orders:
            items = self.c.query("SalesOrderItems", filter=f"order_ID eq {quote(o['ID'])}")
            total = round(sum(i["quantity"] * float(i["unitPrice"]) for i in items), 2)
            out.append({**_order_view(o), "total_eur": total})
        return {"orders": out}

    def t_get_order(self, order_id: str) -> dict:
        try:
            o = self.c.get(f"/SalesOrders({quote(str(order_id))})")
        except ODataError as e:
            if e.status == 404:
                return {"error": f"order {order_id} not found"}
            raise
        items = self.c.query("SalesOrderItems", filter=f"order_ID eq {quote(o['ID'])}", orderby="itemNo")
        return {**_order_view(o), "customer_id": o["customer_ID"], "payment": o["payment"],
                "shipping_address": {"street": o["shipStreet"], "zip": o["shipZip"], "city": o["shipCity"]},
                "items": [{"item_no": i["itemNo"], "description": i["description"], "quantity": i["quantity"],
                           "unit_price_eur": float(i["unitPrice"]),
                           "returnable_quantity": i["quantity"] - (i["returnedQty"] or 0)} for i in items]}

    def t_cancel_order(self, order_id: str, reason: str = "") -> dict:
        o = self.c.post("/cancelOrder", {"order": str(order_id), "reason": str(reason)})
        return {"order_id": o["ID"], "status": o["status"]}

    def t_change_address(self, order_id: str, street: str, zip: str, city: str) -> dict:
        o = self.c.post("/changeAddress", {"order": str(order_id), "street": str(street), "zip": str(zip), "city": str(city)})
        return {"order_id": o["ID"], "shipping_address": {"street": o["shipStreet"], "zip": o["shipZip"], "city": o["shipCity"]}}

    def t_create_return(self, order_id: str, item_no, quantity, reason: str = "") -> dict:
        try:
            item_no, quantity = int(item_no), int(quantity)
        except (TypeError, ValueError):
            return {"error": "item_no and quantity must be integers"}
        r = self.c.post("/createReturn", {"order": str(order_id), "itemNo": item_no, "quantity": quantity, "reason": str(reason)})
        return {"return_id": r["ID"], "order_id": r["order_ID"], "item_no": r["itemNo"], "quantity": r["quantity"],
                "refund_eur": float(r["refund"]), "refund_to": r["refundTo"]}

    def t_escalate_to_human(self, summary: str, customer_id: str = "", order_id: str = "") -> dict:
        e = self.c.post("/escalate", {"customer": str(customer_id or ""), "order": str(order_id or ""), "summary": str(summary)})
        return {"escalation_id": e["ID"], "status": e["status"]}


def erp_state(clerk: Client) -> dict:
    """What the grader compares: order status and address, returns, escalations."""
    return {
        "orders": {o["ID"]: {"status": o["status"], "street": o["shipStreet"], "zip": o["shipZip"], "city": o["shipCity"]}
                   for o in clerk.query("SalesOrders")},
        "returns": sorted([r["order_ID"], r["itemNo"], r["quantity"]] for r in clerk.query("Returns")),
        "escalations": sorted((e["order_ID"] or "") for e in clerk.query("Escalations")),
    }
