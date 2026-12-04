
from dataclasses import dataclass, asdict
from datetime import datetime
import json

STARTING_CAPITAL = 1000.0
MAX_TRADE_RISK = 0.005
MAX_DAILY_LOSS = 0.02
MAX_DRAWDOWN = 0.05

ALLOWED_MARKETS = ["Forex", "Crypto", "Stocks"]

@dataclass
class TradeProposal:
    market: str
    symbol: str
    side: str
    entry: float
    stop_loss: float
    risk_usd: float

class RiskManager:

    def approve(self, proposal, capital):
        if proposal.market not in ALLOWED_MARKETS:
            return False, "Unsupported market"

        if proposal.side not in ["BUY", "SELL"]:
            return False, "Invalid trade direction"

        if proposal.entry <= 0 or proposal.stop_loss <= 0:
            return False, "Invalid price"

        if proposal.side == "BUY" and proposal.stop_loss >= proposal.entry:
            return False, "Invalid stop loss for BUY"

        if proposal.side == "SELL" and proposal.stop_loss <= proposal.entry:
            return False, "Invalid stop loss for SELL"

        if proposal.risk_usd <= 0:
            return False, "Invalid risk amount"

        if proposal.risk_usd > capital * MAX_TRADE_RISK:
            return False, "Trade risk limit exceeded"

        return True, "Risk checks passed"

class PaperExecutor:

    def __init__(self):
        self.capital = STARTING_CAPITAL
        self.trades = []
        self.emergency_stop = False
        self.risk_manager = RiskManager()

    def execute(self, proposal):

        if self.emergency_stop:
            return "REJECTED: Emergency stop active"

        approved, reason = self.risk_manager.approve(
            proposal, self.capital
        )

        if not approved:
            return f"REJECTED: {reason}"

        trade = {
            "id": len(self.trades) + 1,
            "time": datetime.utcnow().isoformat(),
            **asdict(proposal),
            "status": "PAPER_OPEN"
        }

        self.trades.append(trade)

        return f"PAPER TRADE APPROVED: {trade['id']}"

    def report(self):
        return {
            "capital": self.capital,
            "trade_count": len(self.trades),
            "emergency_stop": self.emergency_stop,
            "trades": self.trades
        }

if __name__ == "__main__":

    system = PaperExecutor()

    demo = TradeProposal(
        market="Forex",
        symbol="EURUSD",
        side="BUY",
        entry=1.0800,
        stop_loss=1.0750,
        risk_usd=5.0
    )

    print(system.execute(demo))
    print(json.dumps(system.report(), indent=4))
