import os
import sqlite3
from datetime import datetime, timedelta, timezone
from flask import Flask, request, redirect, render_template_string
import requests
from fyers_apiv3 import fyersModel

app = Flask(__name__)

CLIENT_ID=os.getenv("FYERS_CLIENT_ID","")
SECRET=os.getenv("FYERS_SECRET","")
REDIRECT_URI=os.getenv("FYERS_REDIRECT_URI", os.getenv("RENDER_EXTERNAL_URL","").rstrip("/") + "/callback")
ACCESS_TOKEN=os.getenv("FYERS_ACCESS_TOKEN","")
MIN_PREMIUM=float(os.getenv("MIN_PREMIUM","30"))
MAX_PREMIUM=float(os.getenv("MAX_PREMIUM","65"))
LOT_SIZE=int(os.getenv("BANKNIFTY_LOT_SIZE","30"))
MAIN_TIMEFRAME="5"
MAIN_TIMEFRAME_SECONDS=300
EARLY_TIMEFRAME="2"
EARLY_TIMEFRAME_SECONDS=120

PAGE="""<!doctype html>
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="refresh" content="30">
<style>
body{font-family:Arial;background:#111;color:#eee;padding:18px}
.card{background:#1d1d1d;padding:20px;border-radius:16px;margin-bottom:12px}
.sig{font-size:44px;font-weight:bold}.call{color:#35d07f}.put{color:#ff5c6c}.wait{color:#bbb}
.row{display:flex;justify-content:space-between;padding:7px 0;border-bottom:1px solid #333}
.pass{color:#35d07f;font-weight:bold}.fail{color:#ff5c6c;font-weight:bold}.neutral{color:#bbb}
.small{color:#aaa;font-size:13px}.debug{font-size:14px;line-height:1.5}
a{color:white;background:#333;padding:12px;border-radius:10px;text-decoration:none}
</style>
<h2>BankNifty 5-minute Paper-Test Strategy</h2>
<div class="card"><b>🔄 Auto-refresh: ON (30s)</b><br><span class="small">Page refreshes every 30 seconds; main signal updates right after a completed 5-minute candle (09:15–15:30 IST).</span></div>
<div class="card"><h3>🟢 LIVE ANALYSIS A — Budget band ₹2,000</h3>
<div class="sig {{sig_a_cls}}">{{sig_a}}</div>
<div class="row"><span>Signal confirmed at (IST)</span><b>{{signal_time}}</b></div>
<p><b>{{strength_a}}</b> &nbsp; Score: <b>{{score_a}}/4</b> &nbsp; <span class="small">Signal comes from live BankNifty indicators</span></p>
<div class="row"><span>BankNifty spot</span><b>{{spot}}</b></div>
<div class="row"><span>Reference option</span><b>{{contract_a}}</b></div>
<div class="row"><span>Live premium</span><b>₹{{premium_a}}</b></div>
<div class="row"><span>Approx. 1-lot value</span><b>₹{{cost_a}}</b></div>
<p class="small">Live-market reference only. No order placement is performed by this app.</p></div>

<div class="card"><h3>🔵 LIVE ANALYSIS B — 1-Lot Budget ₹2,001–₹5,000</h3>
<div class="sig {{sig_b_cls}}">{{sig_b}}</div>
<div class="row"><span>Signal confirmed at (IST)</span><b>{{signal_time}}</b></div>
<p><b>{{strength_b}}</b> &nbsp; Score: <b>{{score_b}}/4</b> &nbsp; <span class="small">Signal comes from live BankNifty indicators</span></p>
<div class="row"><span>BankNifty spot</span><b>{{spot}}</b></div>
<div class="row"><span>Reference option</span><b>{{contract_b}}</b></div>
<div class="row"><span>Live premium</span><b>₹{{premium_b}}</b></div>
<div class="row"><span>Approx. 1-lot value</span><b>₹{{cost_b}}</b></div>
<p class="small">Live-market reference only. No order placement is performed by this app.</p></div>

<div class="card"><h3>🟣 LIVE ANALYSIS C — 1-Lot Budget ₹5,001+ / Unlimited</h3>
<div class="sig {{sig_c_cls}}">{{sig_c}}</div>
<div class="row"><span>Signal confirmed at (IST)</span><b>{{signal_time}}</b></div>
<p><b>{{strength_c}}</b> &nbsp; Score: <b>{{score_c}}/4</b> &nbsp; <span class="small">Signal comes from live BankNifty indicators</span></p>
<div class="row"><span>BankNifty spot</span><b>{{spot}}</b></div>
<div class="row"><span>Reference option</span><b>{{contract_c}}</b></div>
<div class="row"><span>Live premium</span><b>₹{{premium_c}}</b></div>
<div class="row"><span>Approx. 1-lot value</span><b>₹{{cost_c}}</b></div>
<div class="row"><span>Confirmation score</span><b>{{conf_c}}/5</b></div>
<p class="small">Chosen from the live indicator/confirmation score; this is not a prediction of future price.</p></div>
<div class="card"><h3>🧭 Multi-Timeframe Context</h3>
<div class="row"><span>15-minute trend filter</span><b>{{trend_15m}}</b></div>
<div class="row"><span>5-minute candlestick pattern</span><b>{{candle_pattern}}</b></div>
<div class="row"><span>Pattern confirmation</span><b>{{pattern_confirmation}}</b></div>
<div class="row"><span>2-minute early warning</span><b>{{early_2m}}</b></div>
<p class="small">15M is context, 5M is the main signal, and 2M is warning-only. A 2M reading never creates a standalone CALL/PUT signal.</p></div>
<div class="card"><h3>📊 4 Core Signal Conditions (Fast Scalping v2)</h3>
<div class="debug">
<div class="row"><span>1. EMA 5 / EMA 10 Trend</span><b class="{{c1_cls}}">{{c1}}</b></div>
<div class="row"><span>2. Candle Body &amp; Momentum</span><b class="{{c2_cls}}">{{c2}}</b></div>
<div class="row"><span>3. Fast RSI(9) Momentum</span><b class="{{c3_cls}}">{{c3}}</b></div>
<div class="row"><span>4. Volume / ATR Confirmation</span><b class="{{c4_cls}}">{{c4}}</b></div>
</div></div>
<div class="card"><h3>🕒 Recent Signal Changes</h3>
{% if signal_history %}
{% for item in signal_history %}
<div class="row"><span>{{item["signal"]}}</span><b>{{item["time"]}}</b></div>
{% endfor %}
{% else %}<span class="small">No saved signal changes yet.</span>{% endif %}
<p class="small">Main signal times are based on completed 5-minute candles (IST).</p></div>
<div class="card"><h3>🔄 Reversal Watch (Balanced)</h3>
<div class="sig {{reversal_cls}}" style="font-size:28px">{{reversal_status}}</div>
<div class="row"><span>Reversal checks</span><b>{{reversal_score}}/3</b></div>
<div class="row"><span>Price vs EMA 9</span><b>{{rev_price}}</b></div>
<div class="row"><span>Recent candle direction</span><b>{{rev_candles}}</b></div>
<div class="row"><span>RSI momentum</span><b>{{rev_rsi}}</b></div>
<p class="small">Warning is informational. A confirmed reversal changes the signal to WAIT; it does not automatically reverse CALL/PUT.</p></div>
<div class="card"><h3>🧭 Strength Confirmations</h3>
<div class="row"><span>ADX + DI Trend Strength</span><b class="{{x1_cls}}">{{x1}}</b></div>
<div class="row"><span>Candle Confirmation</span><b class="{{x2_cls}}">{{x2}}</b></div>
<div class="row"><span>ATR Volatility</span><b class="{{x3_cls}}">{{x3}}</b></div>
</div>
<div class="card"><h3>📈 Indicator Data</h3>
<div class="row"><span>Price</span><b>{{price}}</b></div>
<div class="row"><span>EMA 5</span><b>{{ema5}}</b></div>
<div class="row"><span>EMA 10</span><b>{{ema10}}</b></div>
<div class="row"><span>VWAP (Intraday)</span><b>{{vwap}}</b></div>
<div class="row"><span>RSI (9)</span><b>{{rsi}}</b></div>
<div class="row"><span>Current Volume</span><b>{{volume}}</b></div>
<div class="row"><span>Average Volume</span><b>{{avg_volume}}</b></div>
<div class="row"><span>ADX</span><b>{{adx}}</b></div>
<div class="row"><span>ATR</span><b>{{atr}}</b></div>
<div class="row"><span>Candle Range</span><b>{{candle_range}}</b></div>
</div>
<div class="card"><p>Educational / paper-testing analysis only. No order placement. Not a recommendation or guaranteed outcome.</p>
<p class="small">Paper-test reference levels from current option premium and 5-minute signal; not guaranteed execution prices.</p></div>
<br><a href="/login">Connect FYERS</a> <a href="/reset" style="margin-left:10px">Reset History</a>
"""

def ema(values, period):
    if not values: return 0.0
    k=2/(period+1)
    e=float(values[0])
    for x in values[1:]:
        e=float(x)*k+e*(1-k)
    return e

def detect_candlestick_pattern(candles):
    """Detect a few basic patterns on the latest fully completed candle."""
    if len(candles) < 3:
        return "Insufficient candles", "NEUTRAL"
    prev, cur = candles[-2], candles[-1]
    po, ph, pl, pc = map(float, [prev[1], prev[2], prev[3], prev[4]])
    o, h, l, c = map(float, [cur[1], cur[2], cur[3], cur[4]])
    rng = max(h-l, 1e-9)
    body = abs(c-o)
    upper = h-max(o,c)
    lower = min(o,c)-l
    prev_body_low, prev_body_high = min(po,pc), max(po,pc)
    if pc < po and c > o and min(o,c) <= prev_body_low and max(o,c) >= prev_body_high:
        return "Bullish Engulfing", "BULLISH"
    if pc > po and c < o and min(o,c) <= prev_body_low and max(o,c) >= prev_body_high:
        return "Bearish Engulfing", "BEARISH"
    if lower >= max(body*2.0, rng*0.45) and upper <= rng*0.25 and c >= l+rng*0.60:
        return "Hammer-like rejection", "BULLISH"
    if upper >= max(body*2.0, rng*0.45) and lower <= rng*0.25 and c <= l+rng*0.40:
        return "Shooting-star-like rejection", "BEARISH"
    if body/rng <= 0.10:
        return "Doji (indecision)", "NEUTRAL"
    return "No strong pattern", "NEUTRAL"


def timeframe_bias(candles):
    """Simple EMA/RSI trend context; not a standalone trading signal."""
    if len(candles) < 30:
        return "Insufficient data"
    closes=[float(x[4]) for x in candles]
    e9=ema(closes[-60:],9)
    e21=ema(closes[-60:],21)
    rsi=_rsi_value(closes)
    if e9 > e21 and closes[-1] > e21 and rsi >= 50:
        return "BULLISH"
    if e9 < e21 and closes[-1] < e21 and rsi <= 50:
        return "BEARISH"
    return "SIDEWAYS / MIXED"


def early_momentum_warning(candles, main_signal):
    """Warning-only on 2M; never changes the 5M main signal."""
    if len(candles) < 30:
        return "Insufficient 2M data"
    closes=[float(x[4]) for x in candles]
    e5=ema(closes[-60:],5)
    e10=ema(closes[-60:],10)
    rsi=_rsi_value(closes, 9)
    if main_signal == "CALL" and (closes[-1] < e5 or e5 < e10 or rsi < 48):
        return "CALL momentum weakening"
    if main_signal == "PUT" and (closes[-1] > e5 or e5 > e10 or rsi > 52):
        return "PUT momentum weakening"
    if main_signal == "WAIT":
        return "No main trend — observe"
    return "No early warning"


def calc(candles):
    open_p=[float(x[1]) for x in candles]
    close=[float(x[4]) for x in candles]
    high=[float(x[2]) for x in candles]
    low=[float(x[3]) for x in candles]
    volume=[float(x[5]) for x in candles]
    if len(close)<60:
        raise ValueError("Not enough 5-minute candles for signal calculation.")

    price=close[-1]
    candle_open=open_p[-1]
    e5=ema(close[-60:],5)
    prev_e5=ema(close[-60:-1],5)
    e10=ema(close[-60:],10)

    # True Intraday VWAP (reference only; does not block V-shaped reversals)
    ist_tz=timezone(timedelta(hours=5,minutes=30))
    last_day=datetime.fromtimestamp(int(float(candles[-1][0])),timezone.utc).astimezone(ist_tz).date()
    today_candles=[c for c in candles if datetime.fromtimestamp(int(float(c[0])),timezone.utc).astimezone(ist_tz).date()==last_day]
    if not today_candles:
        today_candles=candles[-20:]
    t_high=[float(x[2]) for x in today_candles]
    t_low=[float(x[3]) for x in today_candles]
    t_close=[float(x[4]) for x in today_candles]
    t_vol=[float(x[5]) for x in today_candles]
    typical=[(h+l+c)/3 for h,l,c in zip(t_high,t_low,t_close)]
    total_volume=sum(t_vol)
    vwap=sum(tp*v for tp,v in zip(typical,t_vol))/total_volume if total_volume else price

    # Fast RSI(9) for quicker reversal detection
    rsi=_rsi_value(close, 9)
    prev_rsi=_rsi_value(close[:-1], 9)

    # Volume confirmation against the previous 20 completed candles.
    current_volume=volume[-1]
    avg_volume=sum(volume[-21:-1])/20 if len(volume)>=21 else sum(volume)/len(volume)

    # ADX(14) + ATR(14)
    tr=[]; plus_dm=[]; minus_dm=[]
    for i in range(1,len(close)):
        up=high[i]-high[i-1]
        down=low[i-1]-low[i]
        tr.append(max(high[i]-low[i],abs(high[i]-close[i-1]),abs(low[i]-close[i-1])))
        plus_dm.append(up if up>down and up>0 else 0.0)
        minus_dm.append(down if down>up and down>0 else 0.0)
    n=14
    if len(tr)>=n:
        atr14=sum(tr[-n:])/n
        pdi=100*(sum(plus_dm[-n:])/n)/(atr14 or 1)
        mdi=100*(sum(minus_dm[-n:])/n)/(atr14 or 1)
        dx=100*abs(pdi-mdi)/(pdi+mdi) if (pdi+mdi) else 0.0
        dxs=[]
        for j in range(max(n-1,len(tr)-n),len(tr)):
            a=max(0,j-n+1); b=j+1
            atr=sum(tr[a:b])/len(tr[a:b]) or 1
            p=100*(sum(plus_dm[a:b])/len(plus_dm[a:b]))/atr
            m=100*(sum(minus_dm[a:b])/len(minus_dm[a:b]))/atr
            dxs.append(100*abs(p-m)/(p+m) if p+m else 0.0)
        adx=sum(dxs)/len(dxs) if dxs else dx
    else:
        atr14=0.0; pdi=mdi=adx=0.0

    # ATR volatility & real candle body filter (prevents weak pullback flips)
    candle_range=high[-1]-low[-1]
    real_body=abs(price-candle_open)
    atr_ok=candle_range >= atr14*0.55 if atr14>0 else True
    strong_body=(candle_range > 0 and real_body >= candle_range*0.30 and (atr14 == 0 or real_body >= atr14*0.25))

    # Candle confirmation
    bull_candle=(price > candle_open) and strong_body
    bear_candle=(price < candle_open) and strong_body

    # FAST SCALPING v2 — 4 CORE CONDITIONS
    # 1. EMA 5 / EMA 10 Trend (faster than 5/13)
    ema_call = (e5 > e10) or (price > e5 and price > e10 and e5 > prev_e5)
    ema_put  = (e5 < e10) or (price < e5 and price < e10 and e5 < prev_e5)

    # 2. Candle Body & Momentum (blocks tiny pullback candles from flipping signal)
    mom_call = bull_candle and (price > e5) and (price > close[-2])
    mom_put  = bear_candle and (price < e5) and (price < close[-2])

    # 3. Fast RSI(9) Momentum
    rsi_call = (rsi >= 52) or (rsi >= 44 and rsi > prev_rsi)
    rsi_put  = (rsi <= 48) or (rsi <= 56 and rsi < prev_rsi)

    # 4. Volume / ATR Confirmation
    if current_volume > 0 and avg_volume > 0:
        vol_ok = current_volume >= avg_volume * 0.80
    else:
        vol_ok = atr_ok

    core_call=[ema_call, mom_call, rsi_call, vol_ok]
    core_put=[ema_put, mom_put, rsi_put, vol_ok]
    call_score=sum(core_call); put_score=sum(core_put)

    pattern_name, pattern_direction = detect_candlestick_pattern(candles)
    cur=candles[-1]
    po,ph,pl,pc=map(float,[cur[1],cur[2],cur[3],cur[4]])
    pattern_range=max(ph-pl,1e-9)
    pattern_body=abs(pc-po)
    body_ratio=pattern_body/pattern_range
    volume_ratio=current_volume/(avg_volume or 1.0) if current_volume > 0 else 1.0

    call_pattern_ok = pattern_direction == "BULLISH"
    put_pattern_ok = pattern_direction == "BEARISH"
    call_pattern_quality = call_pattern_ok and body_ratio>=0.18 and volume_ratio>=0.80 and price>=e5
    put_pattern_quality = put_pattern_ok and body_ratio>=0.18 and volume_ratio>=0.80 and price<=e5

    call_confirmations=[adx>=20 and pdi>mdi,bull_candle,atr_ok,call_pattern_ok,call_pattern_quality]
    put_confirmations=[adx>=20 and mdi>pdi,bear_candle,atr_ok,put_pattern_ok,put_pattern_quality]
    call_conf=sum(call_confirmations); put_conf=sum(put_confirmations)

    # Require 3/4 core conditions AND actual directional candle body to avoid pullback whipsaws
    if call_score>=3 and call_score>put_score and bull_candle:
        signal="CALL"
        if pattern_direction == "BEARISH":
            strength="CAUTION"
        elif call_score==4 and call_conf>=4:
            strength="STRONG"
        elif call_conf>=1:
            strength="NORMAL"
        else:
            strength="CAUTION"
        score=call_score
        conditions=["PASS" if x else "FAIL" for x in core_call]
        confirmations=["PASS" if x else "FAIL" for x in call_confirmations]
    elif put_score>=3 and put_score>call_score and bear_candle:
        signal="PUT"
        if pattern_direction == "BULLISH":
            strength="CAUTION"
        elif put_score==4 and put_conf>=4:
            strength="STRONG"
        elif put_conf>=1:
            strength="NORMAL"
        else:
            strength="CAUTION"
        score=-put_score
        conditions=["PASS" if x else "FAIL" for x in core_put]
        confirmations=["PASS" if x else "FAIL" for x in put_confirmations]
    else:
        signal="WAIT"
        score=call_score if call_score>=put_score else -put_score
        conditions=[]
        for i in range(4):
            if core_call[i] and not core_put[i]: conditions.append("CALL PASS")
            elif core_put[i] and not core_call[i]: conditions.append("PUT PASS")
            else: conditions.append("FAIL")
        confirmations=["—","—","—"]
        strength="WATCH"

    pattern_confirmation = (
        "CALL pattern + quality pass" if call_pattern_quality else
        "CALL pattern; quality incomplete" if call_pattern_ok else
        "PUT pattern + quality pass" if put_pattern_quality else
        "PUT pattern; quality incomplete" if put_pattern_ok else
        "NO DIRECTIONAL CONFIRMATION")
    return {"signal":signal,"score":score,"strength":strength,"spot":price,
            "ema5":e5,"ema10":e10,"vwap":vwap,"rsi":rsi,
            "volume":current_volume,"avg_volume":avg_volume,
            "adx":adx,"atr":atr14,"candle_range":candle_range,
            "conditions":conditions,"confirmations":confirmations,
            "candle_pattern":pattern_name,"pattern_direction":pattern_direction,
            "pattern_confirmation":pattern_confirmation}

def pick_budget_option(spot, signal, min_cost=0, max_cost=None, exclude_symbols=None):
    """Select by TOTAL 1-lot value = option premium × lot size."""
    headers={"Authorization":f"{CLIENT_ID}:{ACCESS_TOKEN}"}
    params={"symbol":"NSE:NIFTYBANK-INDEX","strikecount":25,"greeks":"1"}
    r=requests.get("https://api-t1.fyers.in/data/options-chain-v3",headers=headers,params=params,timeout=12)
    r.raise_for_status()
    chain=r.json().get("data",{}).get("optionsChain",[])
    typ="CE" if signal=="CALL" else "PE"; excluded=set(exclude_symbols or [])
    def is_type(x):
        ot=str(x.get("option_type","")).upper(); sym=str(x.get("symbol","")).upper()
        return ot==typ or sym.endswith(typ)
    legs=[]
    for x in chain:
        try:
            premium=float(x.get("ltp",0) or 0); strike=float(x.get("strike_price",spot) or spot)
            volume=float(x.get("volume",0) or 0); oi=float(x.get("oi",0) or 0)
        except Exception: continue
        symbol=x.get("symbol","—"); total=premium*LOT_SIZE
        if is_type(x) and premium>0 and symbol not in excluded and total>=float(min_cost) and (max_cost is None or total<=float(max_cost)):
            legs.append({"symbol":symbol,"premium":premium,"total":total,"strike":strike,"volume":volume,"oi":oi})
    if not legs: return None
    x=min(legs,key=lambda z:(abs(z["strike"]-spot),-z["volume"],-z["oi"]))
    return {"symbol":x["symbol"],"premium":round(x["premium"],2),"cost":round(x["total"],2),"strike":x["strike"]}

def make_levels(entry,signal):
    entry=float(entry)
    return round(entry*0.85,2),round(entry*1.25,2),round(entry*1.40,2)

def condition_class(value):
    if value=="PASS" or "PASS" in value: return "pass"
    if value=="FAIL": return "fail"
    return "neutral"

# SQLite stores signal changes and reversal state. On Render, set SIGNAL_DB_PATH
# to a file on a mounted persistent disk (for example /var/data/signals_5m.sqlite3).
SIGNAL_DB_PATH = os.getenv("SIGNAL_DB_PATH", "signal_history_5m.sqlite3")
IST = timezone(timedelta(hours=5, minutes=30))
REVERSAL_STATE = {"direction": None, "last_timestamp": None, "streak": 0}


def db_connect():
    conn = sqlite3.connect(SIGNAL_DB_PATH, timeout=20)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    with db_connect() as conn:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("""CREATE TABLE IF NOT EXISTS signal_state (
            id INTEGER PRIMARY KEY CHECK(id=1), last_processed_ts INTEGER,
            signal TEXT, signal_time TEXT, reversal_direction TEXT,
            reversal_last_timestamp INTEGER, reversal_streak INTEGER NOT NULL DEFAULT 0
        )""")
        conn.execute("""CREATE TABLE IF NOT EXISTS signal_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT, signal TEXT NOT NULL,
            candle_ts INTEGER NOT NULL, confirmed_at TEXT NOT NULL,
            UNIQUE(signal, candle_ts)
        )""")


def candle_epoch(candle):
    return int(float(candle[0]))


def is_market_candle(candle, interval_seconds):
    """Allow only regular NSE market-hours candles (09:15 AM to 03:30 PM IST)."""
    start_dt = datetime.fromtimestamp(candle_epoch(candle), timezone.utc).astimezone(IST)
    end_dt = datetime.fromtimestamp(candle_epoch(candle) + interval_seconds, timezone.utc).astimezone(IST)
    start_hms = (start_dt.hour, start_dt.minute, start_dt.second)
    end_hms = (end_dt.hour, end_dt.minute, end_dt.second)
    return start_hms >= (9, 15, 0) and end_hms <= (15, 30, 0)


def ist_confirmed_time(candle):
    # FYERS candle timestamp marks candle start; confirmation is at candle close.
    return datetime.fromtimestamp(candle_epoch(candle) + MAIN_TIMEFRAME_SECONDS, timezone.utc).astimezone(IST).strftime("%I:%M:%S %p")


def save_signal_state(conn, last_ts, signal, signal_time, reversal_state):
    conn.execute("""INSERT INTO signal_state
        (id,last_processed_ts,signal,signal_time,reversal_direction,reversal_last_timestamp,reversal_streak)
        VALUES (1,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET
        last_processed_ts=excluded.last_processed_ts, signal=excluded.signal,
        signal_time=excluded.signal_time, reversal_direction=excluded.reversal_direction,
        reversal_last_timestamp=excluded.reversal_last_timestamp,
        reversal_streak=excluded.reversal_streak""",
        (last_ts, signal, signal_time, reversal_state.get("direction"),
         reversal_state.get("last_timestamp"), reversal_state.get("streak", 0)))


def evaluate_completed_history(completed_candles):
    """Replay new completed candles once; persist every CALL/PUT/WAIT transition."""
    global REVERSAL_STATE
    if len(completed_candles) < 60:
        raise ValueError("Not enough completed 5-minute candles for signal calculation.")

    with db_connect() as conn:
        row=conn.execute("SELECT * FROM signal_state WHERE id=1").fetchone()
        if row:
            REVERSAL_STATE={"direction":row["reversal_direction"],
                "last_timestamp":row["reversal_last_timestamp"],
                "streak":int(row["reversal_streak"] or 0)}
            last_processed=int(row["last_processed_ts"] or 0)
            current_signal=row["signal"]
            signal_time=row["signal_time"] or "—"
        else:
            REVERSAL_STATE={"direction":None,"last_timestamp":None,"streak":0}
            last_processed=0
            current_signal=None
            signal_time="—"

        latest_result=None
        for idx in range(59, len(completed_candles)):
            prefix=completed_candles[:idx+1]
            candle_ts=candle_epoch(prefix[-1])
            if row and candle_ts <= last_processed:
                continue
            result=calc(prefix)
            result=apply_reversal_filter(prefix,result)
            new_signal=result["signal"]
            if new_signal != current_signal:
                signal_time=ist_confirmed_time(prefix[-1])
                conn.execute("INSERT OR IGNORE INTO signal_events(signal,candle_ts,confirmed_at) VALUES(?,?,?)",
                             (new_signal,candle_ts,signal_time))
                current_signal=new_signal
            last_processed=candle_ts
            save_signal_state(conn,last_processed,current_signal,signal_time,REVERSAL_STATE)
            latest_result=result

        if latest_result is None:
            result=calc(completed_candles)
            result=apply_reversal_filter(completed_candles,result)
            latest_result=result
            if current_signal is None:
                current_signal=result["signal"]
                signal_time=ist_confirmed_time(completed_candles[-1])
                last_processed=candle_epoch(completed_candles[-1])
                conn.execute("INSERT OR IGNORE INTO signal_events(signal,candle_ts,confirmed_at) VALUES(?,?,?)",
                             (current_signal,last_processed,signal_time))
                save_signal_state(conn,last_processed,current_signal,signal_time,REVERSAL_STATE)

        latest_result["signal"]=current_signal or latest_result["signal"]
        events=conn.execute("SELECT signal,confirmed_at FROM signal_events ORDER BY candle_ts DESC,id DESC LIMIT 8").fetchall()
        history=[{"signal":e["signal"],"time":e["confirmed_at"]} for e in events]
        return latest_result, (signal_time or "—"), history

init_db()

def _rsi_value(closes, period=14):
    if len(closes) < period + 1: return 50.0
    changes=[closes[i]-closes[i-1] for i in range(1,len(closes))][-period:]
    gains=sum(max(x,0) for x in changes)/period
    losses=sum(max(-x,0) for x in changes)/period
    return 100.0 if losses==0 else 100-(100/(1+gains/losses))

def apply_reversal_filter(candles, result):
    """Balanced early-warning layer using completed candles only."""
    global REVERSAL_STATE
    completed=candles
    if len(completed)<16:
        result.update(reversal_status="Insufficient completed candles", reversal_score=0,
            reversal_cls="wait", rev_price="—", rev_candles="—", rev_rsi="—")
        return result
    closes=[float(x[4]) for x in completed]
    last_close=closes[-1]
    ema9_completed=ema(closes[-60:],9)
    rsi_now=_rsi_value(closes, 9)
    rsi_prev=_rsi_value(closes[:-1], 9)
    falling_two=closes[-1] < closes[-2] < closes[-3]
    rising_two=closes[-1] > closes[-2] > closes[-3]
    direction=result.get("signal")
    if direction=="CALL":
        checks=[last_close < ema9_completed, falling_two, (rsi_now < 50 or rsi_now < rsi_prev)]
        price_text="Below EMA 9" if checks[0] else "Above EMA 9"
        candle_text="2 lower closes" if checks[1] else "No 2-close decline"
        rsi_text="Weakening" if checks[2] else "Not weakening"
    elif direction=="PUT":
        checks=[last_close > ema9_completed, rising_two, (rsi_now > 50 or rsi_now > rsi_prev)]
        price_text="Above EMA 9" if checks[0] else "Below EMA 9"
        candle_text="2 higher closes" if checks[1] else "No 2-close rise"
        rsi_text="Strengthening" if checks[2] else "Not strengthening"
    else:
        result.update(reversal_status="No active trend to monitor", reversal_score=0,
            reversal_cls="wait", rev_price="—", rev_candles="—", rev_rsi="—")
        REVERSAL_STATE={"direction":None,"last_timestamp":None,"streak":0}
        return result
    count=sum(checks)
    stamp=completed[-1][0]
    if count==3:
        if REVERSAL_STATE["direction"]==direction and REVERSAL_STATE["last_timestamp"]!=stamp:
            REVERSAL_STATE["streak"]+=1
        elif REVERSAL_STATE["direction"]!=direction:
            REVERSAL_STATE={"direction":direction,"last_timestamp":stamp,"streak":1}
        REVERSAL_STATE["last_timestamp"]=stamp
    else:
        REVERSAL_STATE={"direction":direction,"last_timestamp":stamp,"streak":0}
    if count>=2 and REVERSAL_STATE["streak"]>=2:
        result["signal"]="WAIT"; result["strength"]="REVERSAL CONFIRMED"
        status="CONFIRMED → WAIT"; cls="wait"
    elif count>=2:
        status=f"{direction} WEAKENING"; cls="wait"
    else:
        status="No strong reversal warning"; cls="call" if direction=="CALL" else "put"
    result.update(reversal_status=status,reversal_score=count,reversal_cls=cls,
        rev_price=price_text,rev_candles=candle_text,rev_rsi=rsi_text)
    return result

@app.route("/")
def home():
    base=dict(signal="WAIT",cls="wait",score=0,spot="—",strength="—",
        c1="—",c2="—",c3="—",c4="—",c1_cls="neutral",c2_cls="neutral",c3_cls="neutral",c4_cls="neutral",
        x1="—",x2="—",x3="—",x1_cls="neutral",x2_cls="neutral",x3_cls="neutral",
        price="—",ema5="—",ema10="—",vwap="—",rsi="—",volume="—",avg_volume="—",adx="—",atr="—",candle_range="—",
        sig_a="WAIT",sig_a_cls="wait",strength_a="—",score_a=0,contract_a="—",premium_a="—",cost_a="—",
        sig_b="WAIT",sig_b_cls="wait",strength_b="—",score_b=0,contract_b="—",premium_b="—",cost_b="—", 
        sig_c="WAIT",sig_c_cls="wait",strength_c="—",score_c=0,contract_c="—",premium_c="—",cost_c="—",conf_c=0,
        reversal_status="Waiting for data",reversal_score=0,reversal_cls="wait",rev_price="—",rev_candles="—",rev_rsi="—",
        signal_time="—",signal_history=[],trend_15m="—",candle_pattern="—",pattern_confirmation="—",early_2m="—")
    if not ACCESS_TOKEN:
        return render_template_string(PAGE,**base)
    try:
        fy=fyersModel.FyersModel(client_id=CLIENT_ID,token=ACCESS_TOKEN,is_async=False,log_path="")
        now=datetime.now(timezone.utc); start=now-timedelta(days=5)
        response=fy.history({"symbol":"NSE:NIFTYBANK-INDEX","resolution":MAIN_TIMEFRAME,"date_format":"1",
            "range_from":start.strftime("%Y-%m-%d"),"range_to":now.strftime("%Y-%m-%d"),"cont_flag":"1"})
        candles=response.get("candles",[])
        # Eligible only after full 300-second interval AND within NSE market hours (09:15–15:30 IST).
        now_epoch=int(now.timestamp())
        completed=[c for c in candles if candle_epoch(c)+MAIN_TIMEFRAME_SECONDS <= now_epoch and is_market_candle(c, MAIN_TIMEFRAME_SECONDS)]
        result,signal_time,signal_history=evaluate_completed_history(completed)
        sig=result["signal"]; score=result["score"]; spot=result["spot"]

        def fetch_completed(resolution, interval_seconds):
            r=fy.history({"symbol":"NSE:NIFTYBANK-INDEX","resolution":resolution,"date_format":"1",
                "range_from":start.strftime("%Y-%m-%d"),"range_to":now.strftime("%Y-%m-%d"),"cont_flag":"1"})
            rows=r.get("candles",[])
            return [x for x in rows if candle_epoch(x)+interval_seconds <= now_epoch and is_market_candle(x, interval_seconds)]
        try:
            candles_15m=fetch_completed("15",900)
            trend_15m=timeframe_bias(candles_15m)
        except Exception:
            trend_15m="15M data unavailable"
        try:
            candles_2m=fetch_completed(EARLY_TIMEFRAME,EARLY_TIMEFRAME_SECONDS)
            early_2m=early_momentum_warning(candles_2m,sig)
        except Exception:
            early_2m="2M data unavailable"
        candle_pattern=result.get("candle_pattern","—")
        pattern_confirmation=result.get("pattern_confirmation","—")
        cond=result["conditions"]; conf=result["confirmations"]; conf_count=sum(x=="PASS" for x in conf)
        cards=[None,None,None]
        if sig in ("CALL","PUT"):
            try: cards[0]=pick_budget_option(spot,sig,0,2000)
            except Exception: cards[0]=None
            ex_a=[cards[0]["symbol"]] if cards[0] else []
            try: cards[1]=pick_budget_option(spot,sig,2000.01,5000,ex_a)
            except Exception: cards[1]=None
            ex_ab=ex_a+([cards[1]["symbol"]] if cards[1] else [])
            try: cards[2]=pick_budget_option(spot,sig,5000.01,None,ex_ab)
            except Exception: cards[2]=None
        def vals(item,label):
            if not item: return (sig,sig.lower(),result["strength"],abs(score),label,"—","—")
            return (sig,sig.lower(),result["strength"],abs(score),item["symbol"],item["premium"],item["cost"])
        a=vals(cards[0],"No option in ₹0–₹2,000 / 1 lot")
        b=vals(cards[1],"No option in ₹2,001–₹5,000 / 1 lot")
        c=vals(cards[2],"No option above ₹5,000 / 1 lot")
        return render_template_string(PAGE,signal=sig,cls=sig.lower(),score=abs(score),strength=result["strength"],spot=round(spot,2),
            c1=cond[0],c2=cond[1],c3=cond[2],c4=cond[3],c1_cls=condition_class(cond[0]),c2_cls=condition_class(cond[1]),c3_cls=condition_class(cond[2]),c4_cls=condition_class(cond[3]),
            x1=conf[0],x2=conf[1],x3=conf[2],x1_cls=condition_class(conf[0]),x2_cls=condition_class(conf[1]),x3_cls=condition_class(conf[2]),
            price=round(result["spot"],2),ema5=round(result["ema5"],2),ema10=round(result["ema10"],2),vwap=round(result["vwap"],2),rsi=round(result["rsi"],2),
            volume=round(result["volume"],0),avg_volume=round(result["avg_volume"],0),adx=round(result["adx"],1),atr=round(result["atr"],2),candle_range=round(result["candle_range"],2),
            sig_a=a[0],sig_a_cls=a[1],strength_a=a[2],score_a=a[3],contract_a=a[4],premium_a=a[5],cost_a=a[6],
            sig_b=b[0],sig_b_cls=b[1],strength_b=b[2],score_b=b[3],contract_b=b[4],premium_b=b[5],cost_b=b[6],
            sig_c=c[0],sig_c_cls=c[1],strength_c=c[2],score_c=c[3],contract_c=c[4],premium_c=c[5],cost_c=c[6],conf_c=conf_count,
            reversal_status=result.get("reversal_status","—"),reversal_score=result.get("reversal_score",0),reversal_cls=result.get("reversal_cls","wait"),
            rev_price=result.get("rev_price","—"),rev_candles=result.get("rev_candles","—"),rev_rsi=result.get("rev_rsi","—"),
            signal_time=signal_time,signal_history=signal_history,
            trend_15m=trend_15m,candle_pattern=candle_pattern,
            pattern_confirmation=pattern_confirmation,early_2m=early_2m)
    except Exception as e:
        base["signal"]="WAIT"
        base["reversal_status"]="Data / calculation error (5-minute)"
        base["signal_history"]=[]
        return render_template_string(PAGE,**base)

@app.route("/reset")
def reset_history():
    global REVERSAL_STATE
    REVERSAL_STATE = {"direction": None, "last_timestamp": None, "streak": 0}
    with db_connect() as conn:
        conn.execute("DELETE FROM signal_state")
        conn.execute("DELETE FROM signal_events")
    return redirect("/")

@app.route("/login")
def login():
    if not CLIENT_ID or not SECRET: return "FYERS_CLIENT_ID / FYERS_SECRET is missing in Render Environment Variables.",500
    if not REDIRECT_URI: return "FYERS_REDIRECT_URI is missing. Set it to your Render URL + /callback.",500
    s=fyersModel.SessionModel(client_id=CLIENT_ID,secret_key=SECRET,redirect_uri=REDIRECT_URI,response_type="code",grant_type="authorization_code")
    return redirect(s.generate_authcode())

@app.route("/callback")
def callback():
    global ACCESS_TOKEN
    code=request.args.get("auth_code")
    if not code: return "Missing auth_code. FYERS did not return an authorization code.",400
    if not CLIENT_ID or not SECRET or not REDIRECT_URI: return "FYERS OAuth environment variables are not configured correctly in Render.",500
    try:
        s=fyersModel.SessionModel(client_id=CLIENT_ID,secret_key=SECRET,redirect_uri=REDIRECT_URI,response_type="code",grant_type="authorization_code")
        s.set_token(code)
        r=s.generate_token()
        token=r.get("access_token","")
        if not token: return "<h3>FYERS login failed</h3><pre>"+str(r)+"</pre>",400
        ACCESS_TOKEN=token
        return redirect("/")
    except Exception as e: return "<h3>FYERS login error</h3><pre>"+str(e)+"</pre>",500

@app.get("/health")
def health(): return {"ok":True}

if __name__=="__main__":
    app.run(host="0.0.0.0",port=int(os.getenv("PORT","10000")))