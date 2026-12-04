
"""
MultiTrader AI - Bot Manager
Tum robotlari yoneten ana merkez.
"""

import json
import logging
import os

from datetime import datetime, timezone
from strategy_engine import StrategyEngine
from trade_memory import TradeMemory

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class BotManager:

    def __init__(self, starting_balance=1000):
        self.engine = StrategyEngine(starting_balance)
        self.memory = TradeMemory()
        self.report_file = "scan_reports.json"
        self.is_running = False

    def save_report(self, report):
        reports = []

        if os.path.exists(self.report_file):
            try:
                with open(self.report_file, "r", encoding="utf-8") as file:
                    reports = json.load(file)

                if not isinstance(reports, list):
                    reports = []

            except (json.JSONDecodeError, OSError):
                reports = []

        reports.append(report)

        with open(self.report_file, "w", encoding="utf-8") as file:
            json.dump(
                reports[-100:],
                file,
                indent=4,
                ensure_ascii=False
            )

    def run_once(self):
        logger.info("Market scan started.")

        report = self.engine.get_report()

        report["timestamp"] = datetime.now(
            timezone.utc
        ).isoformat()

        self.save_report(report)

        logger.info("Market scan completed.")

        return report

    def get_dashboard(self):
        return {
            "system": "MultiTrader AI",
            "running": self.is_running,
            "balance": self.engine.risk_manager.current_balance,
            "risk_status": self.engine.risk_manager.get_status(),
            "trade_statistics": self.memory.get_statistics()
        }

    def get_recent_reports(self):
        if not os.path.exists(self.report_file):
            return []

        try:
            with open(self.report_file, "r", encoding="utf-8") as file:
                return json.load(file)

        except (json.JSONDecodeError, OSError):
            return []

    def start(self):
        self.is_running = True

        try:
            return self.run_once()

        finally:
            self.is_running = False


if __name__ == "__main__":

    manager = BotManager(starting_balance=1000)

    print("MULTITRADER AI")
    print("================")

    report = manager.start()

    print("\nSCAN REPORT:")
    print(json.dumps(report, indent=4, ensure_ascii=False))

    print("\nDASHBOARD:")
    print(json.dumps(
        manager.get_dashboard(),
        indent=4,
        ensure_ascii=False
    ))
  
