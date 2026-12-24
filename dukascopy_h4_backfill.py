"""LEGACY ONLY: Dukascopy XAUUSD downloader; do not run without prior written permission for automated use."""
import csv
import math
import subprocess
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path


def _read_side(path):
    rows = {}
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        required = {"timestamp", "open", "high", "low", "close"}
        if not required.issubset(set(reader.fieldnames or [])):
            raise ValueError(f"Dukascopy CSV missing columns: {sorted(required)}")
        for row in reader:
            stamp = datetime.fromtimestamp(int(row["timestamp"]) / 1000, timezone.utc)
            if int(stamp.timestamp()) % (4 * 60 * 60):
                raise ValueError(f"Dukascopy H4 candle is not UTC-aligned: {stamp.isoformat()}")
            values = {key: float(row[key]) for key in ("open", "high", "low", "close")}
            if not all(math.isfinite(value) and value > 0 for value in values.values()):
                raise ValueError("Dukascopy prices must be finite and positive")
            if values["high"] < max(values["open"], values["close"]) or values["low"] > min(values["open"], values["close"]) or values["low"] > values["high"]:
                raise ValueError("Dukascopy OHLC range is invalid")
            # Dukascopy may emit forward-filled flat bars while the FX market is
            # closed over the weekend. They are not traded H4 candles.
            if stamp.weekday() in (5, 6) and len(set(values.values())) == 1:
                continue
            rows[stamp] = values
    return rows


def fetch_dukascopy_mid_bars(start, end, now=None):
    """Return completed UTC H4 candles; end is exclusive. Bid/ask OHLC is averaged."""
    if start.tzinfo is None or end.tzinfo is None or start >= end:
        raise ValueError("start/end must be timezone-aware and start before end")
    now = now or datetime.now(timezone.utc)
    with tempfile.TemporaryDirectory(prefix="xauusd-dukascopy-") as directory:
        output = Path(directory)
        common = [
            "npx", "--yes", "dukascopy-node@1.52.0",
            "-i", "xauusd", "-from", start.date().isoformat(),
            "-to", (end.date() + timedelta(days=1)).isoformat(), "-t", "h4", "-f", "csv",
            "--retries", "3", "--retry-on-empty", "--silent",
            "-dir", str(output), "--batch-pause", "1000",
        ]
        for side in ("bid", "ask"):
            subprocess.run(
                common + ["-p", side, "-fn", f"xauusd-h4-{side}"],
                check=True, capture_output=True, text=True, timeout=240,
            )
        bid = _read_side(output / "xauusd-h4-bid.csv")
        ask = _read_side(output / "xauusd-h4-ask.csv")
        result = []
        for stamp in sorted(set(bid) & set(ask)):
            if stamp < start or stamp >= end or stamp + timedelta(hours=4) > now:
                continue
            mid = {
                key: round((bid[stamp][key] + ask[stamp][key]) / 2, 6)
                for key in ("open", "high", "low", "close")
            }
            if mid["high"] < max(mid["open"], mid["close"]) or mid["low"] > min(mid["open"], mid["close"]):
                raise ValueError("Averaged Dukascopy mid OHLC is invalid")
            result.append({
                "openTime": stamp.isoformat().replace("+00:00", "Z"),
                **mid,
                "source": "Dukascopy bid/ask midpoint",
            })
        return result
