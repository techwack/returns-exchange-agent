"""The three tools Claude can call.

The store rules are enforced here, in code. The system prompt states them too,
but a model that is talked into breaking them still cannot get past these checks.
"""

from datetime import date

RETURN_WINDOW_DAYS = 14

TOOL_DEFINITIONS = [
    {
        "name": "get_order_status",
        "description": (
            "Look up an order by its ID. Returns the product, size, delivery status and "
            "whether the order can still be exchanged. Call this before anything else."
        ),
        "input_schema": {
            "type": "object",
            "properties": {"order_id": {"type": "string", "description": "For example 4821"}},
            "required": ["order_id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "check_inventory",
        "description": "Get the number of units in stock for one product in one size.",
        "input_schema": {
            "type": "object",
            "properties": {
                "product_id": {"type": "string", "description": "As returned by get_order_status"},
                "size": {"type": "string", "description": "S, M, L or XL"},
            },
            "required": ["product_id", "size"],
            "additionalProperties": False,
        },
    },
    {
        "name": "create_exchange_request",
        "description": (
            "Create a size exchange for an order. Call this only when the customer asks to "
            "exchange, the order is eligible and the new size is in stock."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "order_id": {"type": "string"},
                "new_size": {"type": "string", "description": "S, M, L or XL"},
            },
            "required": ["order_id", "new_size"],
            "additionalProperties": False,
        },
    },
]


def _order_id(value):
    return value.strip().lstrip("#")


def _size(value):
    return value.strip().upper()


def _find_order(conn, order_id):
    return conn.execute(
        "SELECT o.*, p.name AS product_name FROM orders o "
        "JOIN products p USING (product_id) WHERE order_id = ?",
        (order_id,),
    ).fetchone()


def _ineligibility(conn, order, today):
    """Return why this order cannot be exchanged, or None if it can."""
    if order["status"] != "delivered":
        return "not_delivered"
    if (today - date.fromisoformat(order["delivered_on"])).days > RETURN_WINDOW_DAYS:
        return "outside_return_window"
    if conn.execute(
        "SELECT 1 FROM exchange_requests WHERE order_id = ?", (order["order_id"],)
    ).fetchone():
        return "already_exchanged"
    return None


def get_order_status(conn, today, order_id):
    order_id = _order_id(order_id)
    order = _find_order(conn, order_id)
    if order is None:
        return {"error": "order_not_found", "order_id": order_id}
    blocker = _ineligibility(conn, order, today)
    delivered_on = order["delivered_on"]
    return {
        "order_id": order_id,
        "product_id": order["product_id"],
        "product_name": order["product_name"],
        "size": order["size"],
        "status": order["status"],
        "delivered_on": delivered_on,
        "days_since_delivery": (
            (today - date.fromisoformat(delivered_on)).days if delivered_on else None
        ),
        "eligible_for_exchange": blocker is None,
        "ineligible_reason": blocker,
    }


def check_inventory(conn, today, product_id, size):
    product_id, size = product_id.strip().upper(), _size(size)
    row = conn.execute(
        "SELECT quantity FROM stock WHERE product_id = ? AND size = ?", (product_id, size)
    ).fetchone()
    if row is None:
        return {"error": "unknown_product_or_size", "product_id": product_id, "size": size}
    return {"product_id": product_id, "size": size, "quantity": row["quantity"]}


def create_exchange_request(conn, today, order_id, new_size):
    """Re-check every rule, then reserve the stock and record the exchange."""
    order_id, new_size = _order_id(order_id), _size(new_size)

    def refuse(reason):
        return {"error": reason, "order_id": order_id}

    with conn:  # one transaction: both writes happen or neither does
        order = _find_order(conn, order_id)
        if order is None:
            return refuse("order_not_found")
        blocker = _ineligibility(conn, order, today)
        if blocker:
            return refuse(blocker)
        if new_size == order["size"]:
            return refuse("same_size")
        reserved = conn.execute(
            "UPDATE stock SET quantity = quantity - 1 "
            "WHERE product_id = ? AND size = ? AND quantity > 0",
            (order["product_id"], new_size),
        )
        if reserved.rowcount == 0:
            return refuse("out_of_stock")
        cursor = conn.execute(
            "INSERT INTO exchange_requests (order_id, old_size, new_size, created_on) "
            "VALUES (?, ?, ?, ?)",
            (order_id, order["size"], new_size, today.isoformat()),
        )
    return {
        "exchange_id": cursor.lastrowid,
        "order_id": order_id,
        "old_size": order["size"],
        "new_size": new_size,
    }


TOOLS = {
    "get_order_status": get_order_status,
    "check_inventory": check_inventory,
    "create_exchange_request": create_exchange_request,
}


def run_tool(conn, today, name, args):
    """Validate a tool call from the model and run it."""
    definition = next((d for d in TOOL_DEFINITIONS if d["name"] == name), None)
    if definition is None:
        return {"error": "unknown_tool", "tool": name}
    expected = set(definition["input_schema"]["required"])
    if set(args) != expected or not all(isinstance(v, str) for v in args.values()):
        return {"error": "invalid_arguments", "expected": sorted(expected)}
    return TOOLS[name](conn, today, **args)
