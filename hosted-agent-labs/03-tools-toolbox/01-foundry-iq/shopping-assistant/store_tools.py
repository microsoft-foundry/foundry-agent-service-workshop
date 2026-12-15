from typing import TypedDict

from langchain.tools import tool


class _Order(TypedDict):
    item: str
    variant: str
    amount_paid: float
    delivered_days_ago: int


_RETURN_WINDOW_DAYS = 30
_ORDERS: dict[str, _Order] = {
    "ORD-1001": {
        "item": "Trail Daypack",
        "variant": "Forest, 25L",
        "amount_paid": 69.0,
        "delivered_days_ago": 7,
    },
    "ORD-1002": {
        "item": "Summit Waterproof Hiking Boot",
        "variant": "Brown, size 9",
        "amount_paid": 119.0,
        "delivered_days_ago": 45,
    },
    "ORD-1003": {
        "item": "Archive Cotton Crew Tee",
        "variant": "Ink, size M",
        "amount_paid": 38.0,
        "delivered_days_ago": 12,
    },
}


@tool
def lookup_order(order_id: str) -> dict[str, object]:
    """Look up an order and check whether it is within the return window."""
    order_id = order_id.strip().upper()
    order = _ORDERS.get(order_id)
    if order is None:
        return {
            "status": "not_found",
            "message": "Order not found. Check the order number.",
        }
    return {
        "status": "found",
        "order_id": order_id,
        **order,
        "currency": "USD",
        "return_window_days": _RETURN_WINDOW_DAYS,
        "within_return_window": order["delivered_days_ago"] <= _RETURN_WINDOW_DAYS,
        "requires_unused_with_tags": True,
    }


@tool
def create_return(
    order_id: str, reason: str, unused_with_tags: bool
) -> dict[str, object]:
    """Check eligibility and prepare a preview without saving or issuing a refund."""
    order_id = order_id.strip().upper()
    order = _ORDERS.get(order_id)
    if order is None:
        return {
            "status": "not_found",
            "message": "Order not found. Check the order number.",
        }
    if not reason.strip():
        return {
            "status": "invalid_request",
            "message": "A return reason is required.",
        }
    if (
        order["delivered_days_ago"] > _RETURN_WINDOW_DAYS
        or not unused_with_tags
    ):
        return {
            "status": "not_eligible",
            "message": (
                "Returns require an unused item with tags within "
                f"{_RETURN_WINDOW_DAYS} days."
            ),
        }
    return {
        "status": "prepared",
        "return_id": f"RET-{order_id.removeprefix('ORD-')}",
        "order_id": order_id,
        "reason": reason.strip(),
        "refund_amount": order["amount_paid"],
        "currency": "USD",
        "request_saved": False,
        "refund_status": "not_issued",
    }
