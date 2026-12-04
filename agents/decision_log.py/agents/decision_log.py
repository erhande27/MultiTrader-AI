
import json
from pathlib import Path
from datetime import datetime, timezone

LOG_DIR = Path("data")
LOG_FILE = LOG_DIR / "decision_log.jsonl"

def record_decision(agent, decision, details):
    LOG_DIR.mkdir(parents=True, exist_ok=True)

    entry = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "agent": agent,
        "decision": decision,
        "details": details
    }

    with LOG_FILE.open("a", encoding="utf-8") as file:
        file.write(json.dumps(entry, ensure_ascii=False) + "\n")

def read_decisions():
    if not LOG_FILE.exists():
        return []

    with LOG_FILE.open("r", encoding="utf-8") as file:
        return [
            json.loads(line)
            for line in file
            if line.strip()
        ]
      
