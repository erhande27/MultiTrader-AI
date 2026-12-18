"""Read-only verification of the OKX TR Demo API and XAUT-USDT spot instrument."""
import os
import okx

INST_ID = "XAUT-USDT"


def main():
    if os.environ.get("XAUT_READONLY_APPROVAL", "").lower() != "true":
        raise SystemExit("Blocked: run only through the manual read-only workflow.")
    client = okx.Client.from_env(demo=True, base=os.environ.get("OKX_BASE", "https://tr.okx.com"))
    instrument = client.instrument(INST_ID)
    if instrument.get("instId") != INST_ID:
        raise SystemExit("Unexpected instrument response; stopping.")
    # Authenticated read-only call. This does not place, amend, or cancel orders.
    balances = client.request("GET", "/api/v5/account/balance", params={"ccy": "USDT,XAUT"})
    print("OKX DEMO READ-ONLY CHECK: SUCCESS")
    print(f"Mode: {'DEMO' if client.demo else 'LIVE'}")
    print(f"Endpoint: {client.base}")
    print(f"Instrument: {instrument.get('instId')}")
    print(f"Instrument state: {instrument.get('state')}")
    print(f"Minimum size: {instrument.get('minSz')}")
    print(f"Lot size: {instrument.get('lotSz')}")
    print(f"Tick size: {instrument.get('tickSz')}")
    print(f"Authenticated balance query: successful ({len(balances)} response row(s))")
    print("Orders sent: 0")


if __name__ == "__main__":
    main()
