from datetime import datetime, timezone
import json
from .db import connect
from .extractor import extract, text_hash

def store_source(source):
    digest = text_hash(source.text)
    extracted = extract(source.text, source.market)
    now = datetime.now(timezone.utc).isoformat()
    with connect() as db:
        cur = db.execute("""INSERT INTO sources(platform,url,title,language,market,captured_at,text_hash,raw_text)
            VALUES(?,?,?,?,?,?,?,?)""",
            (source.platform, source.url, source.title, source.language, source.market, now, digest, source.text))
        source_id = cur.lastrowid
        cur = db.execute("""INSERT INTO strategies(source_id,name,market,instruments,timeframe,direction,
            indicators,entry_clues,exit_clues,confidence,strategy_families,backtest_support)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
            (source_id, extracted["name"], extracted["market"], json.dumps(extracted["instruments"]),
             extracted["timeframe"], extracted["direction"], json.dumps(extracted["indicators"]),
             json.dumps(extracted["entry_clues"]), json.dumps(extracted["exit_clues"]), extracted["confidence"],
             json.dumps(extracted["strategy_families"]), extracted["backtest_support"]))
        strategy_id = cur.lastrowid
        db.commit()
    return {"source_id": source_id, "strategy_id": strategy_id, **extracted,
            "validation_status": "untested"}
