"""BiQuote XAUUSD 15 DAKIKALIK demo trader, long ve short: HullMA(23)+RSI(14) (kurallar: hull.py).
DEMO ONLY. Dosya adi eski is akisi baglantisi icin korunuyor."""
import json, math, os, time
from decimal import Decimal, ROUND_DOWN
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError
from datetime import datetime, timezone
import hull
from pathlib import Path

BASE="https://biquote.io"
KEY=os.getenv("BIQUOTE_DEMO_KEY","").strip()
RISK=0.005
MAX_MARGIN=0.20
SECONDS=900
DAILY_LOSS=0.02  # gun basindan %2 kayipta yeni emir yok
STATE=Path("data/biquote_hull_last.json")  # son islem mumu ve gun basi varligi

def api(method,path,body=None,auth=True):
    h={"Accept":"application/json"}; data=None
    if body is not None:
        h["Content-Type"]="application/json"; data=json.dumps(body).encode()
    if auth: h["X-Demo-Key"]=KEY
    try:
        with urlopen(Request(BASE+path,data=data,headers=h,method=method),timeout=25) as x:
            raw=x.read(); return json.loads(raw.decode()) if raw else {}
    except HTTPError as e:
        raise RuntimeError(f"BiQuote HTTP {e.code}: {e.read().decode('utf-8','replace')[:300]}") from None
    except URLError as e:
        raise RuntimeError(f"BiQuote network error: {type(e).__name__}") from None

def notify(msg):
    token=os.getenv("TELEGRAM_TOKEN","").strip(); chat=os.getenv("TELEGRAM_CHAT_ID","").strip()
    if not token or not chat:
        print("Telegram secrets missing; details remain in Actions log."); return
    body=json.dumps({"chat_id":chat,"text":msg}).encode()
    with urlopen(Request(f"https://api.telegram.org/bot{token}/sendMessage",data=body,
                         headers={"Content-Type":"application/json"},method="POST"),timeout=20) as x:
        if x.status != 200: raise RuntimeError("Telegram delivery failed")

def floor_step(v,step):
    d=Decimal(str(step)); return float((Decimal(str(v))/d).to_integral_value(rounding=ROUND_DOWN)*d)

def candles_from(payload, now):
    """Yalnizca kapanmis 15 dk mumlar, eskiden yeniye."""
    rows={}
    for bar in payload.get("bars", []):
        t=datetime.fromisoformat(bar["openTime"].replace("Z","+00:00")).timestamp()
        o,h,l,c=(float(bar[k]) for k in ("open","high","low","close"))
        if bar.get("isOpen") is True or t+SECONDS>now or not (0<l<=min(o,c) and h>=max(o,c)): continue
        if h==l: continue  # piyasa kapaliyken uretilen duz mumlar
        rows[int(t)]=(int(t),o,h,l,c)
    return [rows[t] for t in sorted(rows)]

def fetch_candles():
    return candles_from(api("GET","/api/XAUUSD/ohlc?interval=15m&limit=192",auth=False), time.time())

def normalize_positions(payload):
    """BiQuote may return the open positions as a bare list or wrapped object."""
    if isinstance(payload, list):
        positions = payload
    elif isinstance(payload, dict):
        positions = payload.get("positions", [])
    else:
        raise RuntimeError(f"Unexpected positions response type: {type(payload).__name__}")
    if not isinstance(positions, list):
        raise RuntimeError(f"Unexpected positions collection type: {type(positions).__name__}")
    return [position for position in positions if isinstance(position, dict)]

def main():
    if not KEY: raise SystemExit("BIQUOTE_DEMO_KEY missing; no orders sent.")
    candles=fetch_candles()
    if len(candles)<100: print(f"Yetersiz 15 dk mum ({len(candles)}); emir yok."); return
    last=candles[-1]; age=time.time()-(last[0]+SECONDS)
    sig=hull.analyze(candles); action=sig["action"]
    if age>=SECONDS: action="HOLD"  # yalnizca yeni kapanan sinyal mumu (piyasa kapaliysa da)
    q=api("GET","/api/XAUUSD",auth=False)
    bid,ask=float(q["bid"]),float(q["ask"])
    ts=q.get("timestamp")
    if q.get("stale") is True or ts is None or not (0<bid<ask): print("Quote invalid/stale; no order."); return
    if isinstance(ts,str): ts=datetime.fromisoformat(ts.replace("Z","+00:00")).timestamp()
    else:
        ts=float(ts); ts=ts/1000 if ts>10_000_000_000 else ts
    if abs(time.time()-ts)>180: print("Quote older than 180 seconds; no order."); return
    a0=api("GET","/api/demo/account"); acct=a0.get("account",a0)
    equity=float(acct["equity"]); free=float(acct.get("freeMargin",0))
    leverage=float(acct.get("leverage",0) or 0)
    if not all(math.isfinite(v) and v > 0 for v in (equity, leverage)) or not math.isfinite(free) or free <= 0:
        raise SystemExit("Account equity/free margin/leverage invalid; no order.")
    p0=api("GET","/api/demo/positions"); positions=normalize_positions(p0)
    own=[p for p in positions if p.get("symbol")=="XAUUSD"]
    if len(own)>1: raise SystemExit("Multiple XAUUSD positions found; safety halt.")
    print(f"DEMO ONLY | M15 bars={len(candles)} | signal={action} | ATR={sig['atr']:.4f} | bid={bid} ask={ask}")
    print(f"Balance={acct.get('balance')} Equity={equity:.2f} FreeMargin={free:.2f} Open={len(own)}")
    # Cikis yalnizca borsadaki stopLoss/takeProfit ile; ters sinyal pozisyon kapatmaz.
    if action not in ("BUY","SELL"): print("HOLD: no order."); return
    if own: print("Position already open; duplicate blocked."); return
    state=json.loads(STATE.read_text()) if STATE.exists() else {}
    if state.get("candle")==last[0]: print("This signal candle was already traded; no order."); return
    today=datetime.now(timezone.utc).date().isoformat()
    if state.get("day")!=today:
        state.update(day=today,day_equity=equity)
        STATE.write_text(json.dumps(state))
    if equity<=state["day_equity"]*(1-DAILY_LOSS): print("Daily loss limit reached; no new order."); return
    atr=float(sig["atr"])
    if not math.isfinite(atr) or atr<=0: raise SystemExit("ATR invalid; no order.")
    entry=ask if action=="BUY" else bid
    stop=hull.stop_price(sig)
    dist=entry-stop if action=="BUY" else stop-entry
    if dist<=0: print("Price already beyond the HullMA stop; no order."); return
    target=entry+hull.REWARD*dist if action=="BUY" else entry-hull.REWARD*dist
    i0=api("GET","/api/demo/instruments/XAUUSD",auth=False); inst=i0.get("instrument",i0)
    required=("minVolume","volumeStep","maxVolume","contractSize")
    if any(inst.get(k) is None for k in required): raise SystemExit("Instrument terms incomplete; no order.")
    minv,step,maxv,contract=(float(inst[k]) for k in required)
    if minv<=0 or step<=0 or maxv<minv or contract<=0: raise SystemExit("Instrument terms invalid.")
    budget=equity*RISK
    vol=min(floor_step(budget/(dist*contract),step),floor_step(maxv,step))
    # BiQuote's instrument endpoint may expose margin-per-lot directly.
    # For XAUUSD (USD quote currency), otherwise derive it from contract size,
    # entry price and the demo account's leverage; always enforce the margin cap.
    mpl=float(inst.get("marginPerLot",0) or 0)
    if not math.isfinite(mpl) or mpl <= 0:
        mpl=contract*entry/leverage
    if not math.isfinite(mpl) or mpl <= 0:
        raise SystemExit("Could not calculate XAUUSD margin per lot; no order.")
    vol=min(vol,floor_step(free*MAX_MARGIN/mpl,step))
    if vol<minv:
        min_risk=minv*dist*contract
        reason=(f"NO TRADE: risk/margin-sized volume {vol} below minimum {minv}; "
                f"minimum-lot stop risk would be {min_risk:.2f} USD vs budget {budget:.2f} USD. "
                "Risk cap preserved; no order sent.")
        print(reason); notify("BiQuote DEMO | "+reason); return
    est=vol*dist*contract
    if est>budget*1.001: raise SystemExit("Risk cap exceeded; no order.")
    body={"symbol":"XAUUSD","side":action.lower(),"volume":vol,
          "stopLoss":round(stop,2),"takeProfit":round(target,2),
          "comment":"MultiTrader M15 HullMA-RSI DEMO"}
    result=api("POST","/api/demo/orders",body); pos=result.get("position")
    if not pos or pos.get("id") is None: raise SystemExit("No confirmed opened position in API response.")
    msg=(f"BiQuote DEMO OPEN {action} XAUUSD id={pos['id']} volume={vol} "
         f"entry={pos.get('openPrice')} SL={pos.get('stopLoss')} TP={pos.get('takeProfit')} "
         f"planned risk~{est:.2f} USD | M15 HullMA+RSI")
    state["candle"]=last[0]; STATE.write_text(json.dumps(state))
    print(msg); notify(msg)

if __name__=="__main__": main()
