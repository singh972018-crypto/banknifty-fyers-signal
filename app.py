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
EARLY_TIMEFRAME="1"
EARLY_TIMEFRAME_SECONDS=60

PAGE="""<!doctype html><meta name="viewport" content="width=device-width,initial-scale=1"><meta http-equiv="refresh" content="60"><style>body{font-family:Arial;background:#111;color:#eee;padding:16px}.card{background:#1d1d1d;padding:18px;border-radius:15px;margin:12px 0}.sig{font-size:38px;font-weight:bold}.call,.pass{color:#35d07f}.put,.fail{color:#ff5c6c}.wait,.neutral{color:#bbb}.row{display:flex;justify-content:space-between;gap:10px;padding:8px 0;border-bottom:1px solid #333}.small{color:#aaa;font-size:13px;line-height:1.45}</style><h2>BankNifty 5-minute BALANCED Paper-Test</h2><div class="card"><h3>FYERS connection</h3><p class="small">Connect your FYERS account to load BankNifty index candles. Login is used only for market-data access; this app does not place orders.</p><a href="/login" style="display:inline-block;background:#2878e5;color:white;text-decoration:none;padding:12px 18px;border-radius:9px;font-weight:bold">Connect FYERS</a></div><div class="card"><b>Balanced mode ON · Paper testing only</b><p class="small">Completed candles only. One-candle fresh entry; two-candle reversal confirmation. No option-chain selection or order placement. Index volume may be unavailable; it is never fabricated or treated as a mandatory gate.</p></div><div class="card"><h3>Current paper signal</h3><div class="sig {{signal_cls}}">{{signal}}</div><div class="row"><span>Confirmed at (IST)</span><b>{{signal_time}}</b></div><div class="row"><span>Status / Core score</span><b>{{strength}} · {{score}}/4</b></div><div class="row"><span>Signal confirmation</span><b>{{pending_signal}} · {{pending_streak}}/2 candles</b></div><div class="row"><span>BankNifty spot</span><b>{{spot}}</b></div><p class="small">{{reason}}</p></div><div class="card"><h3>Market context</h3><div class="row"><span>15M trend</span><b>{{trend_15m}}</b></div><div class="row"><span>5M pattern</span><b>{{candle_pattern}} ({{pattern_direction}})</b></div><div class="row"><span>Pattern quality</span><b class="{{pattern_cls}}">{{pattern_confirmation}}</b></div><div class="row"><span>Breakout check</span><b>{{breakout}}</b></div><div class="row"><span>Volume data status</span><b>{{volume_status}}</b></div><div class="row"><span>1M warning</span><b>{{early_1m}}</b></div></div><div class="card"><h3>Core conditions</h3>{% for label,value in conditions_display %}<div class="row"><span>{{label}}</span><b class="{{'pass' if value=='PASS' else 'fail'}}">{{value}}</b></div>{% endfor %}</div><div class="card"><h3>Candle anatomy</h3><div class="row"><span>Body / range</span><b>{{body_ratio}}</b></div><div class="row"><span>Close location</span><b>{{close_location}}</b></div><div class="row"><span>Upper / lower wick</span><b>{{wick_info}}</b></div><div class="row"><span>Quality gate</span><b class="{{pattern_cls}}">{{pattern_gate}}</b></div><div class="row"><span>Confirmations</span><b>{{confirm_score}}/5</b></div></div><div class="card"><h3>Indicators</h3><div class="row"><span>Price</span><b>{{price}}</b></div><div class="row"><span>EMA 9 / 21</span><b>{{ema9}} / {{ema21}}</b></div><div class="row"><span>VWAP</span><b>{{vwap}}</b></div><div class="row"><span>RSI / ADX / ATR</span><b>{{rsi}} / {{adx}} / {{atr}}</b></div><div class="row"><span>Current / average volume</span><b>{{volume}} / {{avg_volume}}</b></div><div class="row"><span>Volume ratio</span><b>{{volume_ratio}}</b></div></div><div class="card"><h3>Reversal watch</h3><div class="sig wait" style="font-size:24px">{{reversal_status}}</div><div class="row"><span>Checks</span><b>{{reversal_score}}/3</b></div><div class="row"><span>Price / candle / RSI</span><b>{{rev_price}} / {{rev_candles}} / {{rev_rsi}}</b></div></div><div class="card"><h3>Recent signal changes</h3>{% for item in signal_history %}<div class="row"><span>{{item['signal']}}</span><b>{{item['time']}}</b></div>{% endfor %}<p class="small">Educational paper-test output only. No option recommendations, execution or guaranteed outcomes.</p></div>"""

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
    # Engulfing compares real bodies, not full candle ranges.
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
    """Warning-only on 1M; never changes the 5M main signal."""
    if len(candles) < 30:
        return "Insufficient 1M data"
    closes=[float(x[4]) for x in candles]
    e9=ema(closes[-60:],9)
    e21=ema(closes[-60:],21)
    rsi=_rsi_value(closes)
    if main_signal == "CALL" and (closes[-1] < e9 or e9 < e21 or rsi < 48):
        return "CALL momentum weakening"
    if main_signal == "PUT" and (closes[-1] > e9 or e9 > e21 or rsi > 52):
        return "PUT momentum weakening"
    if main_signal == "WAIT":
        return "No main trend — observe"
    return "No early warning"


def calc(candles, trend_15m="Insufficient data"):
    """Balanced price-action analysis of completed 5-minute index candles."""
    if len(candles)<35: raise ValueError("At least 35 completed 5-minute candles are required.")
    op=[float(x[1]) for x in candles]; hi=[float(x[2]) for x in candles]; lo=[float(x[3]) for x in candles]; cl=[float(x[4]) for x in candles]
    vol=[float(x[5]) if len(x)>5 and x[5] is not None else 0.0 for x in candles]
    for i in range(-60,0):
        vals=(op[i],hi[i],lo[i],cl[i],vol[i])
        if not all(v==v and abs(v)!=float('inf') for v in vals) or vol[i]<0 or hi[i]<max(op[i],cl[i]) or lo[i]>min(op[i],cl[i]) or hi[i]<lo[i]:
            raise ValueError("Invalid OHLCV data in completed candles.")
    price=cl[-1]; e9=ema(cl[-60:],9); e21=ema(cl[-60:],21)
    total_vol=sum(max(0,v) for v in vol[-195:]); vwap=None
    if total_vol>0:
        typ=[(hi[i]+lo[i]+cl[i])/3 for i in range(len(cl))]
        vwap=sum(typ[i]*max(0,vol[i]) for i in range(max(0,len(cl)-195),len(cl)))/total_vol
    ch=[cl[i]-cl[i-1] for i in range(1,len(cl))][-14:]
    gains=sum(max(x,0) for x in ch)/14; losses=sum(max(-x,0) for x in ch)/14
    rsi=100.0 if losses==0 else 100-(100/(1+gains/losses))
    current_volume=vol[-1]; avg_volume=sum(vol[-21:-1])/20; volume_valid=current_volume>0 and avg_volume>0
    volume_ratio=current_volume/avg_volume if volume_valid else None
    tr=[]; pdm=[]; mdm=[]
    for i in range(1,len(cl)):
        up=hi[i]-hi[i-1]; down=lo[i-1]-lo[i]
        tr.append(max(hi[i]-lo[i],abs(hi[i]-cl[i-1]),abs(lo[i]-cl[i-1])))
        pdm.append(up if up>down and up>0 else 0.0); mdm.append(down if down>up and down>0 else 0.0)
    atr=sum(tr[-14:])/14 if len(tr)>=14 else 0.0
    pdi=100*(sum(pdm[-14:])/14)/(atr or 1); mdi=100*(sum(mdm[-14:])/14)/(atr or 1)
    dx=100*abs(pdi-mdi)/(pdi+mdi) if pdi+mdi else 0.0; dxs=[]
    for j in range(max(13,len(tr)-14),len(tr)):
        a=max(0,j-13); b=j+1; av=sum(tr[a:b])/len(tr[a:b]) or 1
        pp=100*(sum(pdm[a:b])/len(pdm[a:b]))/av; mm=100*(sum(mdm[a:b])/len(mdm[a:b]))/av
        dxs.append(100*abs(pp-mm)/(pp+mm) if pp+mm else 0.0)
    adx=sum(dxs)/len(dxs) if dxs else dx
    o,h,l,c=op[-1],hi[-1],lo[-1],cl[-1]; rng=max(h-l,1e-9); body=abs(c-o)
    body_ratio=body/rng; close_loc=(c-l)/rng; upper=(h-max(o,c))/rng; lower=(min(o,c)-l)/rng
    bull_candle=c>o and body_ratio>=.45 and close_loc>=.65
    bear_candle=c<o and body_ratio>=.45 and close_loc<=.35
    pattern,direction=detect_candlestick_pattern(candles)
    prior_high=max(hi[-21:-1]); prior_low=min(lo[-21:-1])
    bull_break=c>prior_high; bear_break=c<prior_low
    bull_mom=c>e9 and e9>e21 and rsi>=51; bear_mom=c<e9 and e9<e21 and rsi<=49
    atr_ok=atr>0 and rng>=atr*.30
    bull_pat=direction=="BULLISH" and body_ratio>=.20 and close_loc>=.60 and c>e9
    bear_pat=direction=="BEARISH" and body_ratio>=.20 and close_loc<=.40 and c<e9
    bull_break_q=bull_break and bull_candle and c>e9 and rsi>=55
    bear_break_q=bear_break and bear_candle and c<e9 and rsi<=45
    call_core=[e9>e21,(vwap is None or price>vwap),rsi>=50,bull_mom]
    put_core=[e9<e21,(vwap is None or price<vwap),rsi<=50,bear_mom]
    call_conf=[adx>=14 and pdi>mdi,bull_candle,atr_ok,(bull_pat or bull_break_q),(not volume_valid or volume_ratio>=0.85)]
    put_conf=[adx>=14 and mdi>pdi,bear_candle,atr_ok,(bear_pat or bear_break_q),(not volume_valid or volume_ratio>=0.85)]
    cs=sum(call_core); ps=sum(put_core); cc=sum(call_conf); pc=sum(put_conf)
    sig="WAIT"; strength="BALANCED — WAIT"; score=max(cs,ps); reason="No clear 5M direction yet; waiting for better alignment."
    selected=call_conf if cs>=ps else put_conf; chosen=call_core if cs>=ps else put_core
    # Higher timeframe is context: only an explicitly opposite trend vetoes a setup.
    if cs>=3 and cc>=3 and (bull_pat or bull_break_q or bull_candle) and trend_15m!="BEARISH":
        sig="CALL"; strength="PAPER TEST — BALANCED"; score=cs; selected=call_conf; chosen=call_core
        reason="Bullish 5M momentum and candlestick/breakout confirmation passed."
    elif ps>=3 and pc>=3 and (bear_pat or bear_break_q or bear_candle) and trend_15m!="BULLISH":
        sig="PUT"; strength="PAPER TEST — BALANCED"; score=ps; selected=put_conf; chosen=put_core
        reason="Bearish 5M momentum and candlestick/breakdown confirmation passed."
    elif cs>=2 and (bull_break or bull_candle): reason="WATCH: bullish setup forming; waiting for alignment."
    elif ps>=2 and (bear_break or bear_candle): reason="WATCH: bearish setup forming; waiting for alignment."
    elif not volume_valid: reason="Index volume unavailable; shown as unavailable and not used as a mandatory gate."
    conditions=["PASS" if x else "FAIL" for x in chosen]
    confirmations=["PASS" if x else "FAIL" for x in selected]
    return {"signal":sig,"score":score,"strength":strength,"reason":reason,"spot":price,"ema9":e9,"ema21":e21,"vwap":vwap,"rsi":rsi,
      "volume":current_volume,"avg_volume":avg_volume,"volume_ratio":volume_ratio,"adx":adx,"atr":atr,"candle_range":rng,"conditions":conditions,
      "confirmations":confirmations,"confirm_score":sum(selected),"candle_pattern":pattern,"pattern_direction":direction,
      "pattern_confirmation":"QUALITY PASS" if bull_pat or bear_pat else "CANDLE / BREAKOUT SUPPORT" if bull_candle or bear_candle or bull_break_q or bear_break_q else "NO CLEAR PATTERN","body_ratio":body_ratio,"close_location":close_loc,
      "wick_info":f"Upper {upper:.2f} / Lower {lower:.2f}","pattern_gate":"PASS" if bull_pat or bear_pat or bull_break_q or bear_break_q or bull_candle or bear_candle else "WAIT",
      "breakout":"BULLISH BREAKOUT" if bull_break else ("BEARISH BREAKDOWN" if bear_break else "No 20-candle breakout"),
      "volume_status":"VALID" if volume_valid else "UNAVAILABLE — NOT A GATE"}


def condition_class(value):
    if value=="PASS" or "PASS" in value: return "pass"
    if value=="FAIL": return "fail"
    return "neutral"

# SQLite stores signal changes and reversal state. On Render, set SIGNAL_DB_PATH
# to a file on a mounted persistent disk (for example /var/data/signals.sqlite3).
SIGNAL_DB_PATH = os.getenv("SIGNAL_DB_PATH", "signal_history_5m_balanced.sqlite3")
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
        conn.execute("""CREATE TABLE IF NOT EXISTS signal_filter_state (
            id INTEGER PRIMARY KEY CHECK(id=1), pending_signal TEXT,
            pending_streak INTEGER NOT NULL DEFAULT 0
        )""")
        conn.execute("INSERT OR IGNORE INTO signal_filter_state(id,pending_signal,pending_streak) VALUES(1,NULL,0)")


def candle_epoch(candle):
    return int(float(candle[0]))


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


def evaluate_completed_history(completed_candles, trend_15m="Insufficient data"):
    """Balanced signal filter: quicker first entry, confirmed reversals, and WAIT hysteresis."""
    global REVERSAL_STATE
    if len(completed_candles) < 60:
        raise ValueError("Not enough completed 5-minute candles for signal calculation.")

    with db_connect() as conn:
        row=conn.execute("SELECT * FROM signal_state WHERE id=1").fetchone()
        filt=conn.execute("SELECT * FROM signal_filter_state WHERE id=1").fetchone()
        pending_signal=filt["pending_signal"] if filt else None
        pending_streak=int(filt["pending_streak"] or 0) if filt else 0
        if row:
            REVERSAL_STATE={"direction":row["reversal_direction"],
                "last_timestamp":row["reversal_last_timestamp"],
                "streak":int(row["reversal_streak"] or 0)}
            last_processed=int(row["last_processed_ts"] or 0)
            current_signal=row["signal"] or "WAIT"
            signal_time=row["signal_time"] or "—"
        else:
            REVERSAL_STATE={"direction":None,"last_timestamp":None,"streak":0}
            last_processed=0
            current_signal="WAIT"
            signal_time="—"

        latest_result=None
        for idx in range(59, len(completed_candles)):
            prefix=completed_candles[:idx+1]
            candle_ts=candle_epoch(prefix[-1])
            if row and candle_ts <= last_processed:
                continue
            result=calc(prefix, trend_15m)
            result=apply_reversal_filter(prefix,result)
            raw_signal=result["signal"]

            # Balanced entry/exit rules:
            # - WAIT -> CALL/PUT: one completed candle if the relaxed calc() setup qualifies.
            # - CALL <-> PUT: require two consecutive completed candles in the opposite direction.
            # - Active direction -> WAIT: tolerate one noisy WAIT candle; exit after two.
            if raw_signal == current_signal:
                pending_signal=None; pending_streak=0
            else:
                if raw_signal == pending_signal:
                    pending_streak += 1
                else:
                    pending_signal=raw_signal; pending_streak=1
                needed = 1 if current_signal == "WAIT" and raw_signal in ("CALL", "PUT") else 2
                if pending_streak >= needed:
                    current_signal=raw_signal
                    signal_time=ist_confirmed_time(prefix[-1])
                    conn.execute("INSERT OR IGNORE INTO signal_events(signal,candle_ts,confirmed_at) VALUES(?,?,?)",
                                 (current_signal,candle_ts,signal_time))
                    pending_signal=None; pending_streak=0

            result["raw_signal"] = raw_signal
            result["signal"] = current_signal
            if raw_signal != current_signal:
                result["strength"] = "BALANCED — CONFIRMING"
                result["reason"] = f"{current_signal} held; waiting for second completed candle confirmation of {raw_signal}."
            elif current_signal in ("CALL", "PUT"):
                result["strength"] = "PAPER TEST — BALANCED"
            result["pending_signal"] = pending_signal or "None"
            result["pending_streak"] = pending_streak
            last_processed=candle_ts
            save_signal_state(conn,last_processed,current_signal,signal_time,REVERSAL_STATE)
            conn.execute("UPDATE signal_filter_state SET pending_signal=?,pending_streak=? WHERE id=1",(pending_signal,pending_streak))
            latest_result=result

        if latest_result is None:
            latest_result=calc(completed_candles, trend_15m)
            latest_result=apply_reversal_filter(completed_candles,latest_result)
            latest_result["raw_signal"]=latest_result["signal"]
            latest_result["signal"]=current_signal
            latest_result["pending_signal"]=pending_signal or "None"
            latest_result["pending_streak"]=pending_streak
            if current_signal in ("CALL","PUT"):
                latest_result["strength"]="PAPER TEST — BALANCED"
            if not row:
                last_processed=candle_epoch(completed_candles[-1])
                save_signal_state(conn,last_processed,current_signal,signal_time,REVERSAL_STATE)

        events=conn.execute("SELECT signal,confirmed_at FROM signal_events ORDER BY candle_ts DESC,id DESC LIMIT 8").fetchall()
        history=[{"signal":e["signal"],"time":e["confirmed_at"]} for e in events]
        return latest_result, (signal_time or "—"), history

init_db()

def _rsi_value(closes):
    if len(closes) < 15: return 50.0
    changes=[closes[i]-closes[i-1] for i in range(1,len(closes))][-14:]
    gains=sum(max(x,0) for x in changes)/14
    losses=sum(max(-x,0) for x in changes)/14
    return 100.0 if losses==0 else 100-(100/(1+gains/losses))

def apply_reversal_filter(candles, result):
    """Balanced early-warning layer using completed candles only."""
    global REVERSAL_STATE
    completed=candles  # caller passes only fully completed candles
    if len(completed)<16:
        result.update(reversal_status="Insufficient completed candles", reversal_score=0,
            reversal_cls="wait", rev_price="—", rev_candles="—", rev_rsi="—")
        return result
    closes=[float(x[4]) for x in completed]
    last_close=closes[-1]
    ema9_completed=ema(closes[-60:],9)
    rsi_now=_rsi_value(closes)
    rsi_prev=_rsi_value(closes[:-1])
    falling_two=closes[-1] < closes[-2] < closes[-3]
    rising_two=closes[-1] > closes[-2] > closes[-3]
    direction=result.get("signal")
    if direction=="CALL":
        checks=[last_close < ema9_completed, falling_two, (rsi_now < 50 or rsi_now < rsi_prev)]
        opposite="PUT"; price_text="Below EMA 9" if checks[0] else "Above EMA 9"
        candle_text="2 lower closes" if checks[1] else "No 2-close decline"
        rsi_text="Weakening" if checks[2] else "Not weakening"
    elif direction=="PUT":
        checks=[last_close > ema9_completed, rising_two, (rsi_now > 50 or rsi_now > rsi_prev)]
        opposite="CALL"; price_text="Above EMA 9" if checks[0] else "Below EMA 9"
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
    if count==3:
        result["signal"]="WAIT"; result["strength"]="REVERSAL CONFIRMED"
        status="CONFIRMED → WAIT"; cls="wait"
    elif count>=2:
        status=f"{direction} WEAKENING — WATCH"; cls="wait"
    else:
        status="No strong reversal warning"; cls="call" if direction=="CALL" else "put"
    result.update(reversal_status=status,reversal_score=count,reversal_cls=cls,
        rev_price=price_text,rev_candles=candle_text,rev_rsi=rsi_text)
    return result

@app.route("/")
def home():
    base=dict(signal="WAIT",signal_cls="wait",signal_time="—",strength="Waiting for data",score=0,spot="—",reason="Connect FYERS data.",trend_15m="—",candle_pattern="—",pattern_direction="—",pattern_confirmation="—",pattern_cls="neutral",breakout="—",volume_status="—",early_1m="—",conditions_display=[],body_ratio="—",close_location="—",wick_info="—",pattern_gate="—",confirm_score=0,price="—",ema9="—",ema21="—",vwap="—",rsi="—",adx="—",atr="—",volume="—",avg_volume="—",volume_ratio="—",reversal_status="Waiting for data",reversal_score=0,rev_price="—",rev_candles="—",rev_rsi="—",signal_history=[],pending_signal="None",pending_streak=0)
    if not ACCESS_TOKEN: return render_template_string(PAGE,**base)
    try:
        fy=fyersModel.FyersModel(client_id=CLIENT_ID,token=ACCESS_TOKEN,is_async=False,log_path="")
        now=datetime.now(timezone.utc); start=now-timedelta(days=5); now_epoch=int(now.timestamp())
        def fetch(res,secs):
            r=fy.history({"symbol":"NSE:NIFTYBANK-INDEX","resolution":res,"date_format":"1","range_from":start.strftime("%Y-%m-%d"),"range_to":now.strftime("%Y-%m-%d"),"cont_flag":"1"})
            return [x for x in r.get("candles",[]) if candle_epoch(x)+secs<=now_epoch]
        c15=fetch("15",900); trend=timeframe_bias(c15)
        candles=fetch(MAIN_TIMEFRAME,MAIN_TIMEFRAME_SECONDS)
        result,st,history=evaluate_completed_history(candles,trend)
        try: early=early_momentum_warning(fetch("1",60),result["signal"])
        except Exception: early="1M data unavailable"
        cond=result["conditions"]
        display=[("EMA 9 / EMA 21",cond[0]),("Price vs VWAP",cond[1]),("RSI Momentum",cond[2]),("Volume",cond[3]),("15M trend context", trend)]
        return render_template_string(PAGE,signal=result["signal"],signal_cls=result["signal"].lower(),signal_time=st,strength=result["strength"],score=result["score"],spot=round(result["spot"],2),reason=result["reason"],trend_15m=trend,candle_pattern=result["candle_pattern"],pattern_direction=result["pattern_direction"],pattern_confirmation=result["pattern_confirmation"],pattern_cls="pass" if result["pattern_gate"]=="PASS" else "fail",breakout=result.get("breakout","—"),volume_status=result.get("volume_status","—"),early_1m=early,conditions_display=display,body_ratio=f'{result["body_ratio"]:.2f}',close_location=f'{result["close_location"]:.2f}',wick_info=result["wick_info"],pattern_gate=result["pattern_gate"],confirm_score=result["confirm_score"],price=round(result["spot"],2),ema9=round(result["ema9"],2),ema21=round(result["ema21"],2),vwap="—" if result["vwap"] is None else round(result["vwap"],2),rsi=round(result["rsi"],2),adx=round(result["adx"],1),atr=round(result["atr"],2),volume=round(result["volume"],0),avg_volume=round(result["avg_volume"],0),volume_ratio="UNAVAILABLE" if result["volume_ratio"] is None else round(result["volume_ratio"],2),reversal_status=result.get("reversal_status","—"),reversal_score=result.get("reversal_score",0),rev_price=result.get("rev_price","—"),rev_candles=result.get("rev_candles","—"),rev_rsi=result.get("rev_rsi","—"),signal_history=history,pending_signal=result.get("pending_signal","None"),pending_streak=result.get("pending_streak",0))
    except Exception as e:
        base["reason"]="Data/calculation error: "+str(e)[:160]; base["strength"]="WAIT — DATA ERROR"
        return render_template_string(PAGE,**base)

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
