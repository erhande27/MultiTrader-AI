# Execution Agent

This agent executes approved trading instructions.

Responsibilities:
- Receive approved trading proposals
- Verify Risk Manager authorization
- Execute paper trades
- Record all transactions
- Track entry and exit prices
- Monitor open positions
- Report execution errors

Rules:
- Paper trading only.
- Real trading is disabled.
- Never bypass Risk Manager.
- Never execute rejected proposals.
- Never change approved position sizes.
- Never trade without stop-loss protection.
- Record every action.
- Emergency stop must immediately block execution.

Future integrations:
- Forex broker APIs
- Cryptocurrency exchange APIs
- Stock broker APIs
