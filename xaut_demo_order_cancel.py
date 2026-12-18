"""Place a tiny post-only XAUT buy on OKX DEMO and immediately cancel it.

This script is deliberately separate from okxgolddemo.py. It never constructs a
live client, never submits a market order, and refuses to run without the
workflow_dispatch approval input.
"""
import os
import time
import uuid
from decimal import Decimal, ROUND_DOWN

import okx

INST_ID = "XAUT-USDT"
MAX_SIZE = Decimal("0.001")
PRICE_FRACTION = Decimal("0.50")  # far below best bid to reduce fill likelihood
POLL_ATTEMPTS = 8


class DemoOrderTestError(RuntimeError):
    pass


def floor_to(value, step):
    step = Decimal(str(step))
    if step <= 0:
        raise DemoOrderTestError("Invalid exchange tick/lot size")
    return (Decimal(str(value)) / step).to_integral_value(rounding=ROUND_DOWN) * step


def run(client, approved=False, sleep=time.sleep):
    if getattr(client, "demo", None) is not True:
        raise DemoOrderTestError("BLOCKED: demo client required; no live orders allowed")
    if approved is not True:
        raise DemoOrderTestError("BLOCKED: explicitly approve the demo order in workflow_dispatch")

    info = client.instrument(INST_ID)
    if info.get("state") != "live":
        raise DemoOrderTestError(f"Instrument is not live: {info.get('state')}")
    min_size = Decimal(str(info["minSz"]))
    lot_size = Decimal(str(info["lotSz"]))
    tick_size = Decimal(str(info["tickSz"]))
    size = floor_to(MAX_SIZE, lot_size)
    if size < min_size:
        raise DemoOrderTestError(
            f"Safe cap {MAX_SIZE} is below exchange minimum {min_size}; no order sent"
        )

    book_rows = client.request(
        "GET", "/api/v5/market/books", params={"instId": INST_ID, "sz": "1"}
    )
    if not book_rows or not book_rows[0].get("bids"):
        raise DemoOrderTestError("No best bid available; no order sent")
    best_bid = Decimal(str(book_rows[0]["bids"][0][0]))
    limit_price = floor_to(best_bid * PRICE_FRACTION, tick_size)
    if best_bid <= 0 or limit_price <= 0 or limit_price >= best_bid:
        raise DemoOrderTestError("Invalid protective limit price; no order sent")

    cl_ord_id = "xautc" + uuid.uuid4().hex[: twintig] if False else "xautc" + uuid.uuid4().hex[:20]
    body = {
        "instId": INST_ID,
        "tdMode": "cash",
        "side": "buy",
        "ordType": "post_only",
        "px": format(limit_price, "f"),
        "sz": format(size, "f"),
        "clOrdId": cl_ord_id,
    }
    ack_rows = client.request("POST", "/api/v5/trade/order", body=body)
    if not ack_rows or not ack_rows[0].get("ordId"):
        raise DemoOrderTestError("Exchange did not return an order id")

    order_id = ack_rows[0]["ordId"]
    # Cancel immediately; do not wait for the order to rest in the book.
    client.request(
        "POST",
        "/api/v5/trade/cancel-order",
        body={"instId": INST_ID, "ordId": order_id},
    )

    last = None
    for _ in range(POLL_ATTEMPTS):
        last = client.order(INST_ID, cl_ord_id)
        if last and last.get("state") in ("canceled", "filled", "mmp_canceled"):
            break
        sleep(1)

    if not last:
        raise DemoOrderTestError(
            f"Cancel was requested for {order_id}, but final order state could not be read"
        )
    filled = Decimal(str(last.get("accFillSz") or "0"))
    state = last.get("state", "unknown")
    if state != "canceled" or filled != 0:
        raise DemoOrderTestError(
            f"Manual review required: state={state}, filled={filled}, order_id={order_id}"
        )

    return [
        "Mode: DEMO (client constructed with demo=True)",
        f"Instrument: {INST_ID}",
        f"Order type: post_only limit buy",
        f"Size: {size} XAUT (hard cap {MAX_SIZE})",
        f"Limit price: {limit_price} USDT (50% of observed best bid)",
        f"Order id: {order_id}",
        f"Final state: {state}",
        f"Filled amount: {filled} XAUT",
        "Result: demo order canceled and zero fill verified",
    ]


def main():
    if os.environ.get("XAUT_DEMO_ORDER_APPROVAL", "").lower() != "true":
        raise SystemExit("BLOCKED: set workflow_dispatch confirm_demo_order=true")
    # Hard-code demo=True. No environment variable can switch this to live.
    client = okx.Client.from_env(demo=True, base=os.environ.get("OKX_BASE", okx.BASE))
    lines = ["OKX XAUT DEMO LIMIT/CANCEL TEST", *run(client, approved=True)]
    output = "\n".join(lines)
    print(output)
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as handle:
            handle.write("```text\n" + output + "\n```\n")


if __name__ == "__main__":
    main()
