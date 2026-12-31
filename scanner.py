"""MomentumMate – daglig skanner (v2)

Kör:  python scanner.py        -> skriver data.json
Kräver: pip install -r requirements.txt
Valfritt: export BENZINGA_KEY=...   (Benzinga news API)

Lägga till en ny börs:  se MARKETS nedan (en rad per börs).
Lägga till enstaka aktier (t.ex. till din portfölj): skriv Yahoo-tickern i extra_tickers.txt.
"""
import warnings
# yfinance anropar pandas med "inplace=True", som pandas varnar för inför en kommande version.
# Varningen gäller yfinances kod, inte vår, och fyllde loggen med tusentals rader. Tystas här.
warnings.filterwarnings("ignore", message=".*inplace keyword.*")
# Filtret ovan räcker inte: yfinance öppnar egna warnings-kontexter som lägger sig före våra filter.
# Därför byts själva utskriftsfunktionen – bara den här kända pandas-varningen tystas, allt annat skrivs ut.
_show_warning = warnings.showwarning

def live_watch():
    """Appens portföljinnehav (2026-11-24). Läses ur Actions-variabeln LIVE_WATCH (komma-separerad, inte publik) och,
    under övergången, ur den gamla filen live_watch.json om den finns. Listan skrivs aldrig ut i loggen (loggarna är publika)."""
    import os, json as _j
    out = [t.strip() for t in (os.environ.get("LIVE_WATCH") or "").split(",") if t.strip()]
    try: out += [t for t in _j.load(open("live_watch.json", encoding="utf-8")).get("tickers", []) if isinstance(t, str)]
    except Exception: pass
    return list(dict.fromkeys(out))

def _quiet_showwarning(message, category, *args, **kwargs):
    if "inplace keyword" in str(message) or getattr(category, "__name__", "") == "Pandas4Warning":
        return
    _show_warning(message, category, *args, **kwargs)
warnings.showwarning = _quiet_showwarning
import json, os, io, re, sys, time, math, datetime as dt
from concurrent.futures import ThreadPoolExecutor
from email.utils import parsedate_to_datetime
import xml.etree.ElementTree as ET
import logging
import pandas as pd, numpy as np, requests, yfinance as yf

# yfinance loggar varje 401/429 från Yahoo. De är ofarliga (biblioteket gör om anropet)
# men dränker loggen i tusentals rader, vilket gjorde riktiga fel omöjliga att hitta.
for _lg in ("yfinance", "yfinance.data", "yfinance.utils", "yfinance.scrapers",
            "peewee", "urllib3", "requests"):
    logging.getLogger(_lg).setLevel(logging.CRITICAL)
logging.getLogger().setLevel(logging.WARNING)

UA = {"User-Agent": "Mozilla/5.0"}
BENZ = os.getenv("BENZINGA_KEY")
CHUNK = 60          # tickers per nedladdning
WORKERS = 5         # parallella anrop för info/nyheter
NEWS_KEEP = 6
MIN_DAYS = 5        # minsta kurshistorik för att en aktie ska tas med (nynoterade; poäng 0 tills måtten finns)

# ----------------------------------------------------------------------------------
# TICKERLISTOR
# ----------------------------------------------------------------------------------
OMXS_MID = [  # OMX Stockholm Mid Cap och större Small Cap – nordisk motsvarighet till S&P 400/600.
    "LAGR-B.ST","BUFAB.ST","NOLA-B.ST","THULE.ST","VITR.ST","AAK.ST","ADDT-B.ST","BEIJ-B.ST","CTT.ST",
    "FAG.ST","GARO.ST","HEM.ST","INSTAL.ST","LIAB.ST","MEKO.ST","MYCR.ST","NCAB.ST","NETEL.ST","NIBE-B.ST",
    "OEM-B.ST","PACT.ST","RVRC.ST","SECT-B.ST","SYSR.ST","TROAX.ST","VIMIAN.ST","XVIVO.ST","BICO.ST","CIBUS.ST",
    "COOR.ST","DOM.ST","EOLU-B.ST","HOFI.ST","HTRO.ST","IVSO.ST","JOMA.ST","KAR.ST","LIME.ST",
    "MCOV-B.ST","MIPS.ST","MMGR-B.ST","MTRS.ST","NEWA-B.ST","NOBI.ST","NP3.ST","PDX.ST","PLAZ-B.ST",
    "QLINEA.ST","RAY-B.ST","SAGA-B.ST","SDIP-B.ST","SEZI.ST","SOBI.ST","STOR-B.ST","SVOL-B.ST","VNV.ST"]
OMXS = ["VOLV-B.ST","ERIC-B.ST","HM-B.ST","ABB.ST","ATCO-A.ST","ATCO-B.ST","SEB-A.ST","SWED-A.ST","SHB-A.ST","INVE-B.ST",
        "SAND.ST","ASSA-B.ST","EVO.ST","SINCH.ST","NIBE-B.ST","HEXA-B.ST","ALFA.ST","ESSITY-B.ST","BOL.ST","SKA-B.ST",
        "TELIA.ST","SAAB-B.ST","GETI-B.ST","EPI-A.ST","KINV-B.ST","LIFCO-B.ST","ELUX-B.ST","SCA-B.ST","SSAB-A.ST","SKF-B.ST",
        "TEL2-B.ST","SECU-B.ST","LUND-B.ST","INDT.ST","EMBRAC-B.ST","FABG.ST","CAST.ST","SBB-B.ST","BALD-B.ST","LATO-B.ST",
        "AZN.ST","NDA-SE.ST","ALIV-SDB.ST","HUSQ-B.ST","TREL-B.ST","SWEC-B.ST","PEAB-B.ST","AXFO.ST","BILL.ST","AAK.ST",
        "SOBI.ST","WALL-B.ST","FPAR-A.ST","LOOMIS.ST","VOLCAR-B.ST","THULE.ST","NCC-B.ST","HPOL-B.ST","SAGA-B.ST","MTRS.ST"]
SP500_FALLBACK = ["AAPL","MSFT","NVDA","AMZN","META","GOOGL","GOOG","BRK-B","AVGO","TSLA","LLY","JPM","V","XOM","UNH","MA","COST",
        "HD","PG","NFLX","JNJ","CRM","ABBV","BAC","ORCL","KO","AMD","PEP","WMT","CVX","TMO","ADBE","MRK","LIN","CSCO","ACN",
        "MCD","ABT","WFC","GE","IBM","PM","NOW","INTU","TXN","CAT","ISRG","DIS","VZ","QCOM","AMAT"]
NASDAQ_FALLBACK = ["SPCX","NBIS","CRWV","ALAB","RKLB","TER","AAPL","MSFT","NVDA","AMZN","META","GOOGL","GOOG","AVGO","TSLA","COST","NFLX","TMUS","ASML","CSCO","AZN","LIN","PEP","ADBE","AMD","PLTR",
        "TXN","QCOM","INTU","ISRG","AMGN","BKNG","HON","AMAT","ARM","PANW","ADP","GILD","VRTX","CMCSA","ADI","MU","LRCX","KLAC","APP","MELI","SBUX","CRWD",
        "INTC","CEG","MSTR","CDNS","DASH","SNPS","PYPL","MDLZ","REGN","CTAS","ORLY","MAR","MRVL","WDAY","ADSK","ABNB","CSX","FTNT","PDD","NXPI","ROP","AEP",
        "ROST","PCAR","FAST","KDP","PAYX","EXC","XEL","CCEP","IDXX","TTWO","EA","BKR","CPRT","ODFL","DDOG","GEHC","MNST","LULU","KHC","CSGP",
        "ON","FANG","CDW","BIIB","TTD","MDB","GFS","WBD","DXCM","TEAM","LIN","MCHP","AXON","SHOP","TRI","ISRG","EXE","FER"]
DOW_FALLBACK = ["AAPL","AMGN","AMZN","AXP","BA","CAT","CRM","CSCO","CVX","DIS","GS","HD","HON","IBM","JNJ","JPM","KO","MCD","MMM",
        "MRK","MSFT","NKE","NVDA","PG","SHW","TRV","UNH","V","WMT","GOOGL"]

LIST_WARN = {}
CACHE_FILE = "lists_cache.json"
EXPECT = {"SP500": (480, 520), "NASDAQ": (95, 112), "DOW": (28, 32), "SP400": (380, 420), "SP600": (550, 650)}   # rimliga storlekar – annars litar vi inte på listan
LISTS_META = {}

def _cache_load():
    try: return json.load(open(CACHE_FILE, encoding="utf-8"))
    except Exception: return {}
_CACHE = _cache_load()
def _today(): return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d")

def register_list(key, tickers, src):
    """Godkänner en nyhämtad lista om storleken är rimlig, sparar den som 'senast kända bra' och loggar ändringar mot förra listan."""
    lo, hi = EXPECT.get(key, (1, 10**6))
    if not (lo <= len(tickers) <= hi): return False
    old = (_CACHE.get(key) or {}).get("t"); ch = (_CACHE.get(key) or {}).get("changes", [])
    if old and set(old) != set(tickers):
        ch = ([{"ts": _today(), "added": sorted(set(tickers) - set(old)), "removed": sorted(set(old) - set(tickers))}] + ch)[:5]
    _CACHE[key] = {"t": list(tickers), "src": src, "ts": _today(), "changes": ch}
    LISTS_META[key] = {"src": src, "ts": _today(), "n": len(tickers), "fb": False}
    LIST_WARN.pop(key, None)
    return True

def use_cache_or_fallback(key, fallback, why=""):
    """Alla live-källor misslyckades: använd senast lyckade lista (hellre än min inbyggda), annars den inbyggda."""
    c = _CACHE.get(key)
    if c and c.get("t"):
        LISTS_META[key] = {"src": f"senast lyckade hämtning ({c['src']})", "ts": c["ts"], "n": len(c["t"]), "fb": True}
        LIST_WARN[key] = f"live-källor misslyckades – använder lista från {c['ts']}. {why}"[:600]
        return list(c["t"])
    LISTS_META[key] = {"src": "inbyggd reservlista", "ts": "okänd", "n": len(fallback), "fb": True}
    LIST_WARN[key] = f"live-källor misslyckades och ingen sparad lista finns – inbyggd reservlista. {why}"[:160]
    return fallback

def save_cache():
    try:
        with open(CACHE_FILE, "w", encoding="utf-8") as f: json.dump(_CACHE, f, ensure_ascii=False, separators=(",", ":"))
    except Exception as e: print("Varning: kunde inte spara listcache:", e)

def _wiki(url, cols, fallback, minimum, key=None):
    """Hämtar tickers från en Wikipedia-tabell. Letar i alla tabeller efter en kolumn vars namn innehåller något i `cols`."""
    try:
        r = requests.get(url, headers=WIKI_UA if "wikipedia" in url else UA, timeout=20); r.raise_for_status()
        best, seen = [], []
        cands = []                                          # alla tabeller som ser ut som tickerlistor
        for t in pd.read_html(io.StringIO(r.text), flavor="lxml"):
            t = t.copy()
            t.columns = [" ".join(str(x) for x in c if "Unnamed" not in str(x)).strip() if isinstance(c, tuple) else str(c) for c in t.columns]
            seen.append([c[:18] for c in list(t.columns)[:5]])
            for c in t.columns:
                if any(k in c.lower() for k in cols):
                    vals = []
                    for x in t[c]:
                        if not isinstance(x, str) or not x.strip(): continue
                        v = x.split(":")[-1].strip().split()[0]
                        if re.fullmatch(r"[A-Za-z0-9.\-]{1,8}", v): vals.append(v.replace(".", "-"))
                    if vals: cands.append(vals)
        # Välj den största tabellen INOM förväntat spann. S&P 400-sidan har en historiktabell
        # med 594 rader som annars vinner över medlemstabellen på ~400.
        lo, hi = EXPECT.get(key, (minimum, 10**6)) if key else (minimum, 10**6)
        inrange = [v for v in cands if lo <= len(dict.fromkeys(v)) <= hi]
        best = max(inrange, key=len) if inrange else (max(cands, key=len) if cands else [])
        if len(best) >= minimum:
            res = list(dict.fromkeys(best))
            if key and not register_list(key, res, "Wikipedia"): raise ValueError(f"listan har orimlig storlek ({len(res)})")
            return res
        raise ValueError(f"ingen lämplig tabell (hittade {len(best)} tickers, behövde {minimum}; tabellkolumner: {seen[:5]})")
    except Exception as e:
        print("Varning: Wikipedia-hämtning misslyckades (", url.split("/")[-1], "):", e, "– använder reservlista.")
        return use_cache_or_fallback(key, fallback, str(e)[:100]) if key else fallback

EODHD_INDEX = {"SP500": "GSPC.INDX", "SP400": "SP400.INDX", "SP600": "SP600.INDX",
               "NASDAQ": "NDX.INDX", "DOW": "DJI.INDX"}

def eodhd_index(key):
    """Medlemmar i ett index från EODHD:s fundamentaldata. Returnerar [] om nyckel saknas."""
    if not EODHD_KEY or key not in EODHD_INDEX or globals().get("_EODHD_NO_FUND"): return []
    try:
        j = eodhd_get(f"fundamentals/{EODHD_INDEX[key]}")
        comp = (j or {}).get("Components") or {}
        out = []
        for v in comp.values():
            code = (v.get("Code") or "").strip()
            if code: out.append(code.replace(".", "-"))        # BRK.B → BRK-B som Yahoo och appen använder
        lo, hi = EXPECT.get(key, (0, 10**6))
        if lo <= len(out) <= hi:
            print(f"  {key}: {len(out)} medlemmar från EODHD")
            return out
        print(f"  {key}: EODHD gav {len(out)} medlemmar – utanför rimligt spann, använder annan källa")
    except Exception as e:
        msg = str(e)
        if "403" in msg:
            global _EODHD_NO_FUND
            if not globals().get("_EODHD_NO_FUND"):
                print("  EODHD: planen omfattar inte fundamentaldata (403) – indexlistor, namn och nyckeltal hämtas från andra källor")
                _EODHD_NO_FUND = True
        else:
            print(f"  {key}: EODHD-indexlista misslyckades ({msg[:50]})")
    return []

def _idx(key, fallback_fn):
    return eodhd_index(key) or fallback_fn()

def sp500():    return _idx("SP500", lambda: _wiki("https://en.wikipedia.org/wiki/List_of_S%26P_500_companies", ["symbol", "ticker"], SP500_FALLBACK, 400, key="SP500"))
NASDAQ_ALWAYS = ["SPCX", "NBIS", "CRWV", "ALAB", "RKLB", "TER"]   # bekräftade medlemmar 2026 (SPCX: snabbinträde efter börsnoteringen 12 juni; övriga: Nasdaq-100 omviktning 22 juni)

def nasdaq_api():
    """Nasdaq-100 direkt från Nasdaqs egen lista. Två försök med längre tidsgräns – API:et är ofta långsamt från GitHubs löpare."""
    hdr = dict(UA, Accept="application/json", **{"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/120 Safari/537.36"})
    for i in range(2):
        try:
            r = requests.get("https://api.nasdaq.com/api/quote/list-type/nasdaq100", headers=hdr, timeout=45); r.raise_for_status()
            return [x["symbol"].replace(".", "-") for x in r.json()["data"]["data"]["rows"] if x.get("symbol")]
        except Exception as e:
            print(f"Varning: Nasdaq API misslyckades (försök {i+1}):", str(e)[:120])
    return []

WIKI_UA = {"User-Agent": "MomentumMate/3.0 (https://github.com/MomentumMate/MomentumMate; aktiescanner) python-requests"}   # Wikipedia vill ha en beskrivande User-Agent

def _wikitext_tickers(page, minimum):
    """Reserv: läser wikitexten via Wikipedias API och plockar första kolumnen ur tabellrader ("| ADBE || [[Adobe Inc.]] …")."""
    r = requests.get("https://en.wikipedia.org/w/api.php", params={"action": "parse", "page": page, "prop": "wikitext", "format": "json", "formatversion": 2}, headers=WIKI_UA, timeout=25); r.raise_for_status()
    txt = r.json()["parse"]["wikitext"]
    best = []
    for tbl in re.findall(r"\{\|.*?\|\}", txt, flags=re.S):
        if not re.search(r"^!.*?(Ticker|Symbol)", tbl, re.I | re.M): continue
        rows = re.findall(r"^\|\s*(?:\[\[[^\]|]*\|)?([A-Z][A-Z0-9.\-]{0,7})(?:\]\])?\s*(?:\|\||\n)", tbl, flags=re.M)
        rows = list(dict.fromkeys(rows))
        if len(rows) > len(best): best = rows
    if len(best) >= minimum: return [t.replace(".", "-") for t in best]
    raise ValueError(f"wikitext gav {len(best)} tickers")

def _qqq_csv(minimum):
    """Reserv: Invesco QQQ:s innehavsfil (CSV) – fonden följer Nasdaq-100 exakt. Kolumnen "Holding Ticker"."""
    import csv, io
    url = "https://www.invesco.com/us/financial-products/etfs/holdings/main/holdings/0?audienceType=Investor&action=download&ticker=QQQ"
    r = requests.get(url, headers=UA, timeout=30); r.raise_for_status()
    rows = list(csv.reader(io.StringIO(r.text)))
    hdr = next((i for i, row in enumerate(rows) if any("Holding Ticker" in c for c in row)), None)
    if hdr is None: raise ValueError("ingen rubrik Holding Ticker")
    col = next(i for i, c in enumerate(rows[hdr]) if "Holding Ticker" in c)
    out = []
    for row in rows[hdr + 1:]:
        if len(row) <= col: continue
        t = row[col].strip().replace(".", "-")
        if re.fullmatch(r"[A-Z][A-Z0-9\-]{0,7}", t): out.append(t)
    out = list(dict.fromkeys(out))
    if len(out) >= minimum: return out
    raise ValueError(f"QQQ-filen gav {len(out)} tickers")

def _html_ticker_table(url, minimum, head=("Ticker", "Symbol")):
    """Reserv när pandas inte känner igen tabellen: läser första kolumnen ur den HTML-tabell vars rubrik börjar med Ticker/Symbol."""
    r = requests.get(url, headers=WIKI_UA if "wikipedia" in url else UA, timeout=25); r.raise_for_status()
    pat = "|".join(head)
    for tbl in re.findall(r"<table.*?</table>", r.text, flags=re.S):
        if not re.search(rf"<th[^>]*>\s*(?:<a[^>]*>)?\s*({pat})\b", tbl, re.I): continue
        out = []
        for row in re.findall(r"<tr.*?</tr>", tbl, flags=re.S):
            m = re.search(r"<td[^>]*>\s*(?:<a[^>]*>)?\s*([A-Z][A-Z0-9.\-]{0,7})\s*(?:</a>)?\s*</td>", row)
            if m: out.append(m.group(1).replace(".", "-"))
        out = list(dict.fromkeys(out))
        if len(out) >= minimum: return out
    raise ValueError("ingen tabell med Ticker/Symbol-rubrik")

def nasdaq100():
    """Nasdaq-100 i turordning: Nasdaq API → egen listfil nasdaq100.txt → Invesco QQQ (CSV) → Wikipedia (pandas) → Wikipedia (HTML-tabell) → slickcharts → stockanalysis → senast lyckade lista → inbyggd."""
    api = nasdaq_api()
    if register_list("NASDAQ", api, "Nasdaq API"): print("  Nasdaq-100 hämtad från Nasdaq API"); return list(dict.fromkeys(api + NASDAQ_ALWAYS))
    # Egen listfil (2026-12-29): ägaren/projektledaren håller nasdaq100.txt uppdaterad; räknas som godkänd källa, ingen varning i appen.
    try:
        own = [l.strip().upper() for l in open("nasdaq100.txt", encoding="utf-8") if l.strip() and not l.startswith("#")]
        if register_list("NASDAQ", own, "egen listfil nasdaq100.txt"): print(f"  Nasdaq-100 från egen listfil ({len(own)})"); return list(dict.fromkeys(own + NASDAQ_ALWAYS))
    except FileNotFoundError: pass
    sources = [
        ("Invesco QQQ", lambda: _qqq_csv(80)),
        ("Wikipedia", lambda: _wiki("https://en.wikipedia.org/wiki/Nasdaq-100", ["ticker", "symbol"], [], 80)),
        ("Wikipedia (HTML)", lambda: _html_ticker_table("https://en.wikipedia.org/wiki/Nasdaq-100", 80)),
        ("Wikipedia (wikitext)", lambda: _wikitext_tickers("Nasdaq-100", 80)),
        ("slickcharts", lambda: _html_ticker_table("https://www.slickcharts.com/nasdaq100", 80)),
        ("stockanalysis", lambda: _html_ticker_table("https://stockanalysis.com/list/nasdaq-100-stocks/", 80)),
    ]
    errs = []
    for name, fn in sources:
        try:
            got = fn()
            if register_list("NASDAQ", got, name): print(f"  Nasdaq-100 hämtad från {name} ({len(got)})"); return list(dict.fromkeys(got + NASDAQ_ALWAYS))
            errs.append(f"{name}: {len(got)} tickers")
        except Exception as e:
            errs.append(f"{name}: {type(e).__name__} {str(e)[:90]}")
    print("  Varning: Nasdaq-100 – alla live-källor föll: " + " | ".join(errs))
    got = use_cache_or_fallback("NASDAQ", NASDAQ_FALLBACK, "; ".join(errs)[:400])
    return list(dict.fromkeys(got + NASDAQ_ALWAYS))

def dow30():    return _wiki("https://en.wikipedia.org/wiki/List_of_Dow_Jones_Industrial_Average_companies", ["symbol", "ticker"], DOW_FALLBACK, 25, key="DOW")

def _nasdaqtrader(url):
    r = requests.get(url, headers=UA, timeout=30); r.raise_for_status()
    lines = [l for l in r.text.splitlines() if l.strip() and not l.startswith("File Creation Time")]
    return pd.read_csv(io.StringIO("\n".join(lines)), sep="|", dtype=str, keep_default_na=False)

_GOOD = re.compile(r"common stock|ordinary shares?|common shares?|american depositary shares?|class [a-z] (common|ordinary)", re.I)
_BAD = re.compile(r"warrant|\brights?\b|\bunits?\b|preferred|notes? due|trust\b|\bfund\b|\betf\b|\betn\b|acquisition corp|depositary shares each", re.I)

def nasdaq_all():
    """Alla vanliga aktier noterade på Nasdaq (officiell symbollista från Nasdaq Trader)."""
    try:
        df = _nasdaqtrader("https://www.nasdaqtrader.com/dynamic/symdir/nasdaqlisted.txt"); out = []
        for _, r in df.iterrows():
            sym, name = r["Symbol"].strip(), r["Security Name"]
            if r.get("ETF", "N") != "N" or r.get("Test Issue", "N") != "N" or r.get("Financial Status", "N") not in ("N", ""): continue
            if re.fullmatch(r"[A-Z]{1,5}", sym) and _GOOD.search(name) and not _BAD.search(name): out.append(sym)
        print(f"  Nasdaq-listan: {len(out)} aktier")
        return out
    except Exception as e:
        print("Varning: kunde inte hämta Nasdaq-listan:", e); return []

def nyse_all():
    """Alla vanliga aktier på NYSE och NYSE American."""
    try:
        df = _nasdaqtrader("https://www.nasdaqtrader.com/dynamic/symdir/otherlisted.txt"); out = []
        for _, r in df.iterrows():
            sym, name = r["ACT Symbol"].strip().replace(".", "-"), r["Security Name"]
            if r.get("Exchange") not in ("N", "A") or r.get("ETF", "N") != "N" or r.get("Test Issue", "N") != "N": continue
            if re.fullmatch(r"[A-Z]{1,5}(-[A-Z])?", sym) and _GOOD.search(name) and not _BAD.search(name): out.append(sym)
        print(f"  NYSE-listan: {len(out)} aktier")
        return out
    except Exception as e:
        print("Varning: kunde inte hämta NYSE-listan:", e); return []

# Wikipedias börskoder → Yahoos suffix. Wikipedia skriver "ETR: ADS", "SIX: ABBN" osv.
WIKI_EXCH = {"ETR": ".DE", "FWB": ".DE", "XETRA": ".DE", "FRA": ".DE",
             "SIX": ".SW", "SWX": ".SW", "LSE": ".L", "LON": ".L",
             "AMS": ".AS", "EURONEXT AMSTERDAM": ".AS", "EPA": ".PA", "EURONEXT PARIS": ".PA",
             "BME": ".MC", "MAD": ".MC", "BIT": ".MI", "MIL": ".MI", "MTA": ".MI",
             "STO": ".ST", "OMX": ".ST", "NASDAQ STOCKHOLM": ".ST", "CPH": ".CO", "OMXC": ".CO",
             "OSL": ".OL", "OSE": ".OL", "HEL": ".HE", "OMXH": ".HE",
             "EBR": ".BR", "BRU": ".BR", "EURONEXT BRUSSELS": ".BR", "WBAG": ".VI", "VIE": ".VI",
             "ELI": ".LS", "LIS": ".LS", "EURONEXT LISBON": ".LS", "WSE": ".WA", "GPW": ".WA",
             "ISE": ".IR", "EURONEXT DUBLIN": ".IR", "ATH": ".AT", "PRA": ".PR"}

def stoxx600():
    """STOXX Europe 600. Wikipedia listar tickers som 'ETR: ADS' – börskoden före kolon
    översätts till Yahoos suffix. Tidigare kastades koden bort, vilket gjorde att 365 av
    459 aktier inte gick att hämta (Yahoo tolkade 'ADS' som en amerikansk ticker)."""
    try:
        r = requests.get("https://en.wikipedia.org/wiki/STOXX_Europe_600", headers=UA, timeout=20); r.raise_for_status()
        best = []
        for t in pd.read_html(io.StringIO(r.text), flavor="lxml"):
            t = t.copy()
            t.columns = [" ".join(str(x) for x in c if "Unnamed" not in str(x)).strip() if isinstance(c, tuple) else str(c) for c in t.columns]
            tcol = next((c for c in t.columns if any(k in c.lower() for k in ("ticker", "symbol"))), None)
            if not tcol: continue
            ccol = next((c for c in t.columns if any(k in c.lower() for k in ("country", "exchange", "market"))), None)
            vals = []
            for idx, x in t[tcol].items():
                if not isinstance(x, str) or not x.strip(): continue
                raw = x.strip()
                suf = None
                if ":" in raw:
                    ex, sym = raw.split(":", 1)
                    suf = WIKI_EXCH.get(ex.strip().upper())
                    sym = sym.strip().split()[0]
                else:
                    sym = raw.split()[0]
                    if ccol:                                  # härled ur landskolumnen
                        c = str(t.at[idx, ccol]).strip().lower()
                        suf = {"germany": ".DE", "switzerland": ".SW", "united kingdom": ".L", "uk": ".L",
                               "netherlands": ".AS", "france": ".PA", "spain": ".MC", "italy": ".MI",
                               "sweden": ".ST", "denmark": ".CO", "norway": ".OL", "finland": ".HE",
                               "belgium": ".BR", "austria": ".VI", "portugal": ".LS", "poland": ".WA",
                               "ireland": ".IR", "luxembourg": ".PA"}.get(c)
                m_cls = re.fullmatch(r"([A-Z0-9]+)([a-z])", sym)          # ATCOa, ASSAb, INVEb
                if m_cls: sym = m_cls.group(1) + "-" + m_cls.group(2).upper()
                if "." in sym and sym.split(".")[-1].isalpha() and len(sym.split(".")[-1]) <= 2:
                    pass                                      # har redan suffix
                elif suf:
                    sym = sym.replace(".", "-") + suf         # 'BRK.B' → 'BRK-B' + suffix
                else:
                    continue                                  # kan inte avgöra börs – hoppa över
                if re.fullmatch(r"[A-Za-z0-9\-]{1,8}\.[A-Z]{1,2}", sym): vals.append(sym)
            if len(vals) > len(best): best = vals
        res = list(dict.fromkeys(best))
        if len(res) >= 300 and register_list("STOXX600", res, "Wikipedia"):
            print(f"  STOXX600: {len(res)} tickers med börssuffix")
            return res
        raise ValueError(f"för få ({len(res)})")
    except Exception as e:
        print("Varning: STOXX600 från Wikipedia misslyckades:", e)
        return use_cache_or_fallback("STOXX600", [], str(e))

SP400_FALLBACK = [
    "AAON","ACIW","ACM","AFG","AGCO","ALTR","AMED","AMG","AN","ANF","AR","ARW","ASB","ASGN","ATI","AVNT","AVT",
    "AYI","BC","BCO","BDC","BHF","BJ","BLD","BRBR","BRX","BYD","CBT","CC","CELH","CGNX","CHDN","CHE","CHX","CIEN",
    "CLF","CMC","CNO","COKE","COLM","CPRI","CR","CRI","CRS","CUZ","CW","CXT","DAR","DCI","DINO","DKS","DLB","DOCS",
    "DT","DTM","DY","EEFT","EHC","ELF","ENS","EPR","EQH","ESAB","ESNT","EVR","EWBC","EXEL","EXLS","EXP","FAF","FBIN",
    "FCN","FHI","FHN","FIVE","FLR","FLS","FNB","FND","FNF","FOUR","FR","FYBR","G","GAP","GATX","GBCI","GEF","GHC",
    "GME","GNTX","GPK","GT","GTLS","GXO","H","HAE","HGV","HIW","HOG","HOMB","HQY","HRB","HWC","HXL","IBOC","IDA",
    "INGR","IRT","ITT","JAZZ","JEF","JHG","JLL","KBH","KBR","KD","KEX","KNF","KNSL","KNX","KRC","LAD","LANC","LECO",
    "LFUS","LITE","LIVN","LNTH","LOPE","LSTR","M","MAN","MAT","MDU","MIDD","MKSI","MMS","MSA","MSM","MTG","MTN",
    "MTSI","MTZ","MUR","MUSA","NEU","NFG","NJR","NOV","NSA","NSP","NVST","NVT","NWE","NXST","NYT","OGE","OGS","OHI",
    "OLED","OLN","ONB","ORA","ORI","OSK","OVV","OZK","PAG","PB","PBF","PCH","PEN","PII","PK","PLNT","PNFP","PNM",
    "POR","POST","PR","PRGO","PSTG","PVH","QLYS","R","RBC","RGA","RGLD","RH","RIG","RLI","RNR","RPM","RRC","RRX",
    "RYAN","RYN","SAIA","SAIC","SAM","SBRA","SCI","SEE","SF","SFM","SIGI","SITE","SLAB","SLGN","SLM","SMG","SNV",
    "SNX","SON","SPB","SR","SSB","SSD","ST","STAG","STWD","SWX","SYNA","TCBI","TEX","TGNA","THG","THO","TKR","TMHC",
    "TNET","TNL","TPH","TPX","TREX","TTC","TTEK","TXNM","TXRH","UBSI","UFPI","UGI","UMBF","UNM","USFD","UTHR","VAL",
    "VC","VLY","VMI","VNO","VNT","VOYA","VVV","WBS","WCC","WEX","WH","WHR","WING","WLK","WMG","WSO","WTFC","WTRG",
    "WTS","X","XRAY","YETI","ZI","ZION"]

def sp400(): return _idx("SP400", lambda: _wiki("https://en.wikipedia.org/wiki/List_of_S%26P_400_companies", ["symbol", "ticker"], SP400_FALLBACK, 300, key="SP400"))
def sp600(): return _idx("SP600", lambda: _wiki("https://en.wikipedia.org/wiki/List_of_S%26P_600_companies", ["symbol", "ticker"], [], 400, key="SP600"))

LIGHT_TOP = 120            # antal aktier per hel börs som får full analys
LIGHT_MIN_DV = 3_000_000   # lägsta genomsnittliga omsättning per dag (i handelsvaluta) för full analys

# ---- Förinställda börser (kan läggas till från appen med en knapp, eller sättas som standard nedan) ----
PRESETS = {
    "OMXC": {"n": "OMX Köpenhamn", "flag": "🇩🇰", "cur": "kr", "ccy": "DKK", "reg": "EU", "tickers": [
        "NOVO-B.CO","DSV.CO","MAERSK-B.CO","MAERSK-A.CO","VWS.CO","ORSTED.CO","CARL-B.CO","COLO-B.CO","GMAB.CO","DANSKE.CO","PNDORA.CO","TRYG.CO",
        "NSIS-B.CO","DEMANT.CO","GN.CO","FLS.CO","ROCK-B.CO","AMBU-B.CO","ISS.CO","JYSK.CO","NKT.CO","RBREW.CO","BAVA.CO","ZEAL.CO","ALMB.CO","SYDB.CO","NETC.CO"]},   # TOP.CO (Topdanmark) uppköpt av Sampo 2024, borttagen 2026-11-05
    "OSE": {"n": "Oslo Børs", "flag": "🇳🇴", "cur": "kr", "ccy": "NOK", "reg": "EU", "tickers": [
        "EQNR.OL","DNB.OL","MOWI.OL","TEL.OL","ORK.OL","YAR.OL","NHY.OL","AKRBP.OL","SALM.OL","SUBC.OL","STB.OL","GJF.OL","KOG.OL","TOM.OL","NAS.OL",
        "AUTO.OL","FRO.OL","BAKKA.OL","AKER.OL","SCATC.OL","KIT.OL","LSG.OL","ENTRA.OL","HAFNI.OL","VAR.OL","WAWI.OL","ELK.OL","NOD.OL","TGS.OL","BWLPG.OL","AFG.OL"]},
    "DAX": {"n": "Frankfurt (XETRA)", "flag": "🇩🇪", "cur": "€", "ccy": "EUR", "reg": "EU", "tickers": [
        "ADS.DE","AIR.DE","ALV.DE","BAS.DE","BAYN.DE","BEI.DE","BMW.DE","BNR.DE","CBK.DE","CON.DE","1COV.DE","DTG.DE","DBK.DE","DB1.DE","DHL.DE","DTE.DE",
        "EOAN.DE","FRE.DE","FME.DE","HNR1.DE","HEI.DE","HEN3.DE","IFX.DE","MBG.DE","MRK.DE","MTX.DE","MUV2.DE","P911.DE","PAH3.DE","QIA.DE","RHM.DE","RWE.DE",
        "SAP.DE","SRT3.DE","SIE.DE","ENR.DE","SHL.DE","SY1.DE","VOW3.DE","VNA.DE","ZAL.DE","LHA.DE","TUI1.DE","HFG.DE","AFX.DE","G1A.DE","KGX.DE","LEG.DE"]},
    "CAC": {"n": "Paris (Euronext)", "flag": "🇫🇷", "cur": "€", "ccy": "EUR", "reg": "EU", "tickers": [
        "AC.PA","AI.PA","AIR.PA","ALO.PA","CS.PA","BNP.PA","EN.PA","CAP.PA","CA.PA","ACA.PA","BN.PA","DSY.PA","EDEN.PA","ENGI.PA","EL.PA","ERF.PA","RMS.PA",
        "KER.PA","OR.PA","LR.PA","MC.PA","ML.PA","ORA.PA","RI.PA","PUB.PA","RNO.PA","SAF.PA","SGO.PA","SAN.PA","SU.PA","GLE.PA","STLAP.PA","STMPA.PA","TEP.PA",
        "HO.PA","TTE.PA","VIE.PA","DG.PA","WLN.PA","AM.PA","SW.PA","ATO.PA","UBI.PA"]},
    "FTSE": {"n": "London (LSE)", "flag": "🇬🇧", "cur": "p", "ccy": "GBX", "reg": "EU", "tickers": [
        "AZN.L","SHEL.L","HSBA.L","ULVR.L","BP.L","RIO.L","GSK.L","DGE.L","BATS.L","LSEG.L","REL.L","GLEN.L","NG.L","CPG.L","BARC.L","LLOY.L","NWG.L","VOD.L",
        "TSCO.L","RR.L","BA.L","PRU.L","AAL.L","ANTO.L","EXPN.L","IMB.L","SSE.L","STAN.L","III.L","LGEN.L","AV.L","BT-A.L","NXT.L","WPP.L","IAG.L","ABF.L","FLTR.L",
        "RKT.L","HLMA.L","CNA.L","SGE.L","SMT.L","SPX.L","WTB.L","MNG.L","AHT.L","BNZL.L","EDV.L","PSON.L","RMV.L","SDR.L","SMIN.L","SN.L","SVT.L","UU.L","WEIR.L",
        "BKG.L","LAND.L","BLND.L","DPLM.L","ENT.L","HIK.L","ICG.L","INF.L","ITRK.L","JD.L","KGF.L","MKS.L","PHNX.L","TW.L"]},
    "CRYPTO": {"n": "Krypto", "flag": "🪙", "cur": "$", "ccy": "USD", "reg": None, "tickers": [
        "BTC-USD","ETH-USD","BNB-USD","XRP-USD","SOL-USD","DOGE-USD","ADA-USD","AVAX-USD","LINK-USD","DOT-USD","LTC-USD","BCH-USD",
        "XLM-USD","ATOM-USD","NEAR-USD","TRX-USD","SHIB-USD","HBAR-USD","ETC-USD","XMR-USD"]},
    "NIKKEI": {"n": "Tokyo (Nikkei)", "flag": "🇯🇵", "cur": "¥", "ccy": "JPY", "reg": "ASIA", "tickers": [
        "7203.T","6758.T","8306.T","9984.T","6861.T","8035.T","9983.T","6098.T","4063.T","6501.T","7974.T","8058.T",
        "8001.T","6702.T","9433.T","4502.T","6367.T","7267.T","8316.T","4568.T","6954.T","6902.T","7741.T","6273.T",
        "8766.T","4661.T","9432.T","8411.T","6981.T","7751.T","6301.T","4519.T","8031.T","9020.T","5108.T","6594.T"]},
    "TWSE": {"n": "Taiwan", "flag": "🇹🇼", "cur": "NT$", "ccy": "TWD", "reg": "ASIA", "tickers": [
        "2330.TW","2317.TW","2454.TW","2308.TW","2382.TW","2881.TW","2882.TW","3711.TW","2412.TW","2303.TW",
        "1301.TW","2886.TW","2891.TW","3008.TW","2357.TW","2884.TW","5880.TW","2892.TW","1216.TW","2207.TW"]},
    "HSI": {"n": "Hongkong", "flag": "🇭🇰", "cur": "HK$", "ccy": "HKD", "reg": "ASIA", "tickers": [
        "0700.HK","9988.HK","0939.HK","1398.HK","3690.HK","0941.HK","1810.HK","0005.HK","2318.HK","0388.HK",
        "1299.HK","3988.HK","0883.HK","0857.HK","1211.HK","2628.HK","0386.HK","9618.HK","9999.HK","2020.HK",
        "0981.HK","1024.HK","2269.HK","6690.HK","1109.HK"]},
    "NIFTY": {"n": "Indien (NSE)", "flag": "🇮🇳", "cur": "₹", "ccy": "INR", "reg": "ASIA", "tickers": [
        "RELIANCE.NS","TCS.NS","HDFCBANK.NS","INFY.NS","ICICIBANK.NS","HINDUNILVR.NS","BHARTIARTL.NS","SBIN.NS",
        "ITC.NS","LT.NS","KOTAKBANK.NS","AXISBANK.NS","BAJFINANCE.NS","ASIANPAINT.NS","MARUTI.NS","SUNPHARMA.NS",
        "TITAN.NS","ULTRACEMCO.NS","WIPRO.NS","HCLTECH.NS","TATAMOTORS.NS","ADANIENT.NS","NESTLEIND.NS","POWERGRID.NS"]},
    "ASX": {"n": "Australien (ASX)", "flag": "🇦🇺", "cur": "A$", "ccy": "AUD", "reg": None, "tickers": [
        "BHP.AX","CBA.AX","CSL.AX","NAB.AX","WBC.AX","ANZ.AX","WES.AX","MQG.AX","GMG.AX","WOW.AX",
        "TLS.AX","RIO.AX","TCL.AX","FMG.AX","ALL.AX","WDS.AX","COL.AX","REA.AX","QBE.AX","STO.AX"]},
    "KOSPI": {"n": "Sydkorea", "flag": "🇰🇷", "cur": "₩", "ccy": "KRW", "reg": "ASIA", "tickers": [
        "005930.KS","000660.KS","373220.KS","207940.KS","005380.KS","005490.KS","051910.KS","035420.KS",
        "006400.KS","000270.KS","068270.KS","035720.KS","105560.KS","055550.KS","012330.KS","028260.KS"]},
    "TSX": {"n": "Kanada (TSX)", "flag": "🇨🇦", "cur": "C$", "ccy": "CAD", "reg": None, "tickers": [
        "RY.TO","TD.TO","ENB.TO","CNR.TO","BN.TO","BMO.TO","CP.TO","BNS.TO","TRP.TO","CNQ.TO",
        "SU.TO","ATD.TO","MFC.TO","SHOP.TO","CM.TO","WCN.TO","NTR.TO","IFC.TO","FTS.TO","AEM.TO"]},
    # Depåbevis (ADR/GDR) noterade i New York och London. Ger exponering mot Asien och
    # tillväxtmarknader i papper som GÅR ATT HANDLA i Nordea, till skillnad från Tokyo,
    # Taipei och Seoul som banken inte når. Handlas i USD/GBP med vanligt utlandscourtage.
    "ADR": {"n": "Depåbevis (Asien m.fl.)", "flag": "🌏", "cur": "$", "ccy": "USD", "reg": None, "tickers": [
        # --- Noterade på NYSE eller Nasdaq: full likviditet, normal handel ---
        "TSM","SONY","TM","HMC","MUFG","SMFG","MFG","NMR","CAJ","IX",              # Taiwan, Japan
        "BABA","PDD","JD","NTES","BIDU","TCOM","BEKE","YUMC","ZTO","LI","NIO","XPEV","BILI","TME","VIPS",  # Kina
        "INFY","WIT","HDB","IBN","RDY","MMYT",                                      # Indien (AZRE avnoterad 2023, borttagen 2026-11-05)
        "KB","SHG","WF","PKX","KEP",                                                # Sydkorea
        "SE","GRAB","CPNG",                                                         # Sydostasien
        "BHP","RIO","WDS",                                                          # Australien
        "VALE","ITUB","BBD","PBR","ABEV","GGB","BSBR","ERJ",                        # Latinamerika
        "SHEL","BP","AZN","GSK","UL","DEO","NGG","BTI","RELX","LYG","NWG","HSBC",   # Storbritannien
        "SAP","SNY","TTE","BUD","STLA","PHG","ING","ASML","ARM","SPOT","NVO",       # Europa
        # --- Noterade över disk (OTC): ofta tunn handel, likviditetsfiltret sållar ---
        "TOELY","ATEYY","TCEHY","NTDOY","HTHIY","SSNLF","BYDDY","HYMTF","MARUY","FUJIY","DNZOY","KYOCY"]},
    "SMSN": {"n": "Depåbevis London", "flag": "🇬🇧", "cur": "$", "ccy": "USD", "reg": "EU", "tickers": [
        "SMSN.IL","TATA.IL","HDFC.IL","INFY.IL","RIGD.IL"]},
    "STOXX600": {"n": "STOXX Europe 600", "flag": "🇪🇺", "cur": "€", "ccy": "EUR", "reg": "EU", "mixed": True, "tickers": stoxx600},
    "SP400": {"n": "S&P MidCap 400", "flag": "🇺🇸", "cur": "$", "ccy": "USD", "reg": None, "tickers": sp400},
    "SP600": {"n": "S&P SmallCap 600", "flag": "🇺🇸", "cur": "$", "ccy": "USD", "reg": None, "tickers": sp600},
    "NASDAQ_ALL": {"n": "Nasdaq (alla)", "flag": "🇺🇸", "cur": "$", "ccy": "USD", "reg": None, "light": True, "tickers": nasdaq_all},
    "NYSE_ALL": {"n": "NYSE (alla)", "flag": "🇺🇸", "cur": "$", "ccy": "USD", "reg": None, "light": True, "tickers": nyse_all},
    "AEX": {"n": "Euronext Amsterdam", "flag": "🇳🇱", "cur": "€", "ccy": "EUR", "reg": "EU", "tickers": [
        "ASML.AS","PRX.AS","INGA.AS","HEIA.AS","AD.AS","WKL.AS","PHIA.AS","ADYEN.AS","DSFIR.AS","MT.AS","RAND.AS","NN.AS","AKZA.AS","BESI.AS","IMCD.AS","ASM.AS",
        "ABN.AS","KPN.AS","EXO.AS","UMG.AS","BFIT.AS","SBMO.AS","AALB.AS"]},
    "OMXH": {"n": "OMX Helsingfors", "flag": "🇫🇮", "cur": "€", "ccy": "EUR", "reg": "EU", "tickers": [
        "NOKIA.HE","KNEBV.HE","NESTE.HE","FORTUM.HE","UPM.HE","STERV.HE","SAMPO.HE","WRT1V.HE","ELISA.HE","ORNBV.HE","KESKOB.HE","NDA-FI.HE","METSO.HE","HUH1V.HE","KCR.HE","OUT1V.HE","FSKRS.HE"]},
    "SMI": {"n": "Zürich (SMI)", "flag": "🇨🇭", "cur": "CHF", "ccy": "CHF", "reg": "EU", "tickers": [
        "NESN.SW","ROG.SW","NOVN.SW","UBSG.SW","ZURN.SW","ABBN.SW","CFR.SW","SIKA.SW","LONN.SW","ALC.SW","GIVN.SW","HOLN.SW","SREN.SW","SCMN.SW","PGHN.SW","SLHN.SW","GEBN.SW","LOGN.SW"]},
    "IBEX": {"n": "Madrid (IBEX)", "flag": "🇪🇸", "cur": "€", "ccy": "EUR", "reg": "EU", "tickers": [
        "SAN.MC","BBVA.MC","ITX.MC","IBE.MC","TEF.MC","REP.MC","AMS.MC","FER.MC","CABK.MC","SAB.MC","ELE.MC","GRF.MC","ACS.MC","AENA.MC","MAP.MC","IAG.MC","ENG.MC","RED.MC","CLNX.MC","BKT.MC"]},
    "MIB": {"n": "Milano (FTSE MIB)", "flag": "🇮🇹", "cur": "€", "ccy": "EUR", "reg": "EU", "tickers": [
        "ENEL.MI","ISP.MI","UCG.MI","ENI.MI","STLAM.MI","RACE.MI","G.MI","MB.MI","PRY.MI","LDO.MI","TRN.MI","SRG.MI","BAMI.MI","BPE.MI","MONC.MI","CPR.MI","DIA.MI","REC.MI","TIT.MI","AMP.MI"]},
}
DEFAULT_PRESETS = ("OMXC", "OSE", "OMXH", "DAX", "CAC", "FTSE", "AEX", "SMI", "IBEX", "MIB",
                   "SP400", "SP600", "STOXX600", "ADR", "SMSN")   # mellanstora och mindre bolag, symmetriskt USA/Europa
# Breddad 2026-10: backtestet visade att modellen fungerar bäst i Norden och Europa,
# men poolen var starkt USA-tung. Fler europeiska börser jämnar ut urvalet.
GROUP_NAMES = {"EU": ("Europa", "🇪🇺")}

def _preset(k):
    p = PRESETS[k]
    return {"k": k, "n": p["n"], "flag": p["flag"], "cur": p["cur"], "ccy": p["ccy"], "reg": p["reg"], "light": bool(p.get("light")), "source": p["tickers"]}

# ---- BÖRSER. Lägg till en rad för att utöka (k = unik nyckel, source = lista eller funktion) ----
MARKETS = [
    {"k": "OMXS",   "n": "OMX Stockholm", "flag": "🇸🇪", "cur": "kr", "ccy": "SEK", "reg": "EU", "source": lambda: list(dict.fromkeys(OMXS + OMXS_MID))},
    {"k": "SP500",  "n": "S&P 500",       "flag": "🇺🇸", "cur": "$",  "ccy": "USD", "source": sp500},
    {"k": "NASDAQ", "n": "Nasdaq-100",    "flag": "🇺🇸", "cur": "$",  "ccy": "USD", "source": nasdaq100},
    {"k": "DOW",    "n": "Dow Jones",     "flag": "🇺🇸", "cur": "$",  "ccy": "USD", "source": dow30},
    # Exempel på fler börser (ta bort # och lägg till egna tickers):
    # {"k": "OMXH", "n": "OMX Helsinki", "flag": "🇫🇮", "cur": "€", "ccy": "EUR", "source": ["NOKIA.HE", "KNEBV.HE"]},
]
MARKETS += [_preset(k) for k in DEFAULT_PRESETS]
FEEDS = [  # allmänna marknadsnyheter (RSS). Misslyckas en källa hoppas den över.
    ("Bloomberg", "https://feeds.bloomberg.com/markets/news.rss"),
    ("CNBC", "https://www.cnbc.com/id/100003114/device/rss/rss.html"),
    ("MarketWatch", "https://feeds.content.dowjones.io/public/rss/mw_topstories"),
    ("Dagens industri", "https://www.di.se/rss"),
    # --- svenska källor (samma som i iPhones Aktier-app). Direkt RSS där adressen är känd,
    #     annars Google News med site:-filter, som fungerar för varje sajt Google indexerar.
    #     En källa som misslyckas hoppas över och syns med 0 i loggen.
    ("EFN", "https://news.google.com/rss/search?q=site:efn.se+when:1d&hl=sv&gl=SE&ceid=SE:sv"),
    ("Placera", "https://news.google.com/rss/search?q=site:placera.se+when:1d&hl=sv&gl=SE&ceid=SE:sv"),
    ("Privata Affärer", "https://news.google.com/rss/search?q=site:privataaffarer.se+when:1d&hl=sv&gl=SE&ceid=SE:sv"),
    ("Börskollen", "https://news.google.com/rss/search?q=site:borskollen.se+when:1d&hl=sv&gl=SE&ceid=SE:sv"),
    ("Realtid", "https://news.google.com/rss/search?q=site:realtid.se+when:1d&hl=sv&gl=SE&ceid=SE:sv"),
    ("SVT Ekonomi", "https://www.svt.se/nyheter/ekonomi/rss.xml"),
    ("DN Ekonomi", "https://www.dn.se/rss/ekonomi/"),
    ("Nordnet", "https://news.google.com/rss/search?q=site:nordnet.se+when:2d&hl=sv&gl=SE&ceid=SE:sv"),
    ("Investing.com Sverige", "https://se.investing.com/rss/news.rss"),
    ("Investing.com Sverige (sök)", "https://news.google.com/rss/search?q=site:se.investing.com+when:1d&hl=sv&gl=SE&ceid=SE:sv"),
    ("MarketScreener Sverige", "https://news.google.com/rss/search?q=site:se.marketscreener.com+when:1d&hl=sv&gl=SE&ceid=SE:sv"),
    ("Google News – marknaden", "https://news.google.com/rss/search?q=stock+market+when:1d&hl=en-US&gl=US&ceid=US:en"),
    ("Google News – senaste timmen", "https://news.google.com/rss/search?q=stocks+OR+nasdaq+OR+earnings+when:1h&hl=en-US&gl=US&ceid=US:en"),
    ("Google News – börsen idag", "https://news.google.com/rss/search?q=b%C3%B6rsen+OR+aktier+OR+stockholmsb%C3%B6rsen+when:3h&hl=sv&gl=SE&ceid=SE:sv"),
    ("Google News – börsen", "https://news.google.com/rss/search?q=b%C3%B6rsen+aktier+when:1d&hl=sv&gl=SE&ceid=SE:sv"),
    ("Google News – Asia markets", "https://news.google.com/rss/search?q=asia+stock+market+when:1d&hl=en-US&gl=US&ceid=US:en"),
    ("Google News – Europe markets", "https://news.google.com/rss/search?q=europe+stock+market+when:1d&hl=en-US&gl=US&ceid=US:en"),
    ("Google News – Fed rates economy", "https://news.google.com/rss/search?q=federal+reserve+OR+interest+rate+OR+trade+war+when:1d&hl=en-US&gl=US&ceid=US:en"),
    ("Google News – earnings reports", "https://news.google.com/rss/search?q=earnings+report+stock+when:1d&hl=en-US&gl=US&ceid=US:en"),
    ("Google News – Japan", "https://news.google.com/rss/search?q=nikkei+OR+topix+OR+japan+stocks+when:1d&hl=en-US&gl=US&ceid=US:en"),
    ("Google News – Kina/Hongkong", "https://news.google.com/rss/search?q=hang+seng+OR+shanghai+composite+OR+china+stocks+when:1d&hl=en-US&gl=US&ceid=US:en"),
    ("Google News – Taiwan/Korea", "https://news.google.com/rss/search?q=taiwan+stocks+OR+kospi+OR+TSMC+when:1d&hl=en-US&gl=US&ceid=US:en"),
    ("Google News – Indien", "https://news.google.com/rss/search?q=sensex+OR+nifty+OR+india+stocks+when:1d&hl=en-US&gl=US&ceid=US:en"),
    ("Google News – Australien", "https://news.google.com/rss/search?q=ASX+OR+australia+shares+when:1d&hl=en-US&gl=US&ceid=US:en"),
    ("Google News – Latinamerika", "https://news.google.com/rss/search?q=bovespa+OR+latin+america+stocks+OR+mexico+stocks+when:1d&hl=en-US&gl=US&ceid=US:en"),
    ("Google News – Mellanöstern/Afrika", "https://news.google.com/rss/search?q=tadawul+OR+gulf+markets+OR+africa+stocks+when:2d&hl=en-US&gl=US&ceid=US:en"),
    ("Google News – råvaror/valuta", "https://news.google.com/rss/search?q=oil+price+OR+gold+price+OR+dollar+index+when:1d&hl=en-US&gl=US&ceid=US:en"),
]

def read_extra():
    try:
        return [l.split("#")[0].strip() for l in open("extra_tickers.txt", encoding="utf-8") if l.split("#")[0].strip()]
    except OSError:
        return []

# Wikipedias STOXX 600-tabell saknar aktieklass för nordiska bolag (ASSA.ST i stället för
# ASSA-B.ST) och använder en del inaktuella tickers. Bolagen finns redan i OMXS/OMXC/OSE/OMXH
# med rätt stavning, så de "saknade" var dubbletter. Här normaliseras varje ticker mot de
# kända listorna innan universumet byggs.
RENAME = {"AKERBP.OL": "AKRBP.OL", "ASMI.AS": "ASM.AS", "BNPP.PA": "BNP.PA", "AMS.VI": "AMS.SW",
          "ALLFG.MC": "ALM.MC", "BRNW.MI": "BRE.MI", "ARND.DE": "ARL.DE", "ADH.OL": "ADE.OL",
          "AIRP.PA": "AI.PA", "AMBU.CO": "AMBU-B.CO", "ATOS.PA": "ATO.PA", "BEB.SW": "BEAN.SW",
          "BT.A": "BT-A.L", "CAGR.PA": "ACA.PA", "CAPP.PA": "CAP.PA", "CARR.PA": "CA.PA", "DANO.PA": "BN.PA",
          "ESLX.PA": "EL.PA", "FERR.MI": "RACE.MI", "ENX.AS": "ENX.AS", "DSM.SW": "DSFIR.AS", "CASP.ST": "CAST.ST",
          "FALK.CO": "FLS.CO", "EFGI.PA": "EFI.PA", "CCH.SW": "CCH.L", "CTS.DE": "CTEC.L",
          # 2026-11-05 (datakontrollen): namn som gav ingen kursdata
          "NDA.HE": "NDA-FI.HE", "MT.PA": "MT.AS", "CAJ": "CAJPY", "HOLM.ST": "HOLM-B.ST", "INDU.ST": "INDU-C.ST",
          "ALK.CO": "ALK-B.CO", "BEIJ.ST": "BEIJ-B.ST", "ADDT.ST": "ADDT-B.ST", "LAGR.ST": "LAGR-B.ST", "SECT.ST": "SECT-B.ST",
          # 2026-11-11 (diagnos.yml): namnbyten som gav "ingen kursdata"
          "ERJ": "EMBJ",                 # Embraer ADR bytte NYSE-ticker
          "PHNX.L": "SDLF.L",            # Phoenix Group heter Standard Life plc
          "OCTV.ST": "OCTV-SDB.ST",      # Octave Intelligence handlas som svenska depåbevis
          "KYOCY": "KYOAY"}              # Kyocera ADR bytte ticker
# Bolag som inte längre finns att handla (2026-11-11, diagnos.yml). Tas bort ur alla listor innan skanning och datakontroll.
GONE = {"HLX": "uppköpt av Hornbeck Offshore 2026-09-01 (ny ticker HOS)",
        "LEG": "uppköpt av Somnigroup 2026-08",
        "AHT.L": "Ashtead blev Sunbelt Rentals med huvudnotering NYSE (SUNB); LSE-raden tom",
        "FLTR.L": "Flutter avnoterad från LSE; FLUT (NYSE) ingår i S&P 500",
        "CWEN-A": "klass A saknas hos EODHD; CWEN (klass C) ingår",
        "HYMTF": "Hyundai OTC – ingen data hos EODHD",
        "HDFC.IL": "LSE-GDR utan data (HDB ingår som ADR)",
        "INFY.IL": "LSE-GDR utan data (INFY ingår som ADR)",
        "TATA.IL": "LSE-GDR utan data"}
# Bolag vars kod hos EODHD skiljer sig från Yahoos (2026-11-11). Yahoo-tickern behålls i appen.
EODHD_ALIAS = {"ROG.SW": "ROP.SW",        # Roche Genussschein
               "SYDB.CO": "ALSYDB.CO"}    # Sydbank
def collapse_share_classes(tickers):
    """2026-11-05 (datakontrollen): "ADDT.ST" från en Wikipedia-lista och "ADDT-B.ST" från en handkurerad är samma bolag.
    Returnerar {råticker: klassticker} för alla fall där en klassvariant (-A/-B/-C) finns bland tickers."""
    have = set(tickers); m = {}
    for t in tickers:
        if "." not in t: continue
        base, suf = t.rsplit(".", 1)
        if "-" in base: continue
        for cls in ("A", "B", "C"):
            c = f"{base}-{cls}.{suf}"
            if c in have: m[t] = c; break
    return m

_KNOWN = None
def known_tickers():
    """Alla tickers ur de handkurerade listorna (inte Wikipedia-skrapningarna)."""
    global _KNOWN
    if _KNOWN is None:
        _KNOWN = set(OMXS)
        for k in ("OMXC", "OSE", "OMXH", "DAX", "CAC", "FTSE", "AEX", "SMI", "IBEX", "MIB"):
            p = PRESETS.get(k) or {}
            t = p.get("tickers") or []
            try: _KNOWN |= set(t() if callable(t) else t)
            except Exception: pass
    return _KNOWN
def normalize_ticker(t):
    """Översätter en osäker ticker till den kända formen om en sådan finns."""
    if t in RENAME: return RENAME[t]
    if t.endswith("-.L"): t = t[:-3] + ".L"          # 2026-11-05: "AV." i STOXX-listan blev "AV-.L"; Yahoo heter AV.L
    if t in RENAME: return RENAME[t]
    K = known_tickers()
    if t in K or "." not in t: return t
    base, suf = t.rsplit(".", 1)
    # ASSA.ST → ASSA-B.ST, ATCO.ST → ATCO-A.ST (föredra A-aktien när båda finns)
    for cls in ("A", "B", "C"):
        c = f"{base}-{cls}.{suf}"
        if c in K: return c
    # HMB.ST → HM-B.ST (Wikipedia skriver ibland klassen utan bindestreck)
    if len(base) > 2 and base[-1] in "ABC":
        c = f"{base[:-1]}-{base[-1]}.{suf}"
        if c in K: return c
    return t

def get_tickers(m):
    src = m["source"]
    raw = src() if callable(src) else src
    return [t for t in dict.fromkeys(normalize_ticker(t) for t in raw) if t not in GONE]

# ----------------------------------------------------------------------------------
# HÄMTNING
# ----------------------------------------------------------------------------------
def retry(fn, tries=3, wait=2):
    for i in range(tries):
        try: return fn()
        except Exception:
            if i == tries - 1: raise
            time.sleep(wait * (i + 1))

def split_frames(df, tickers):
    out = {}
    if df is None or df.empty: return out
    if isinstance(df.columns, pd.MultiIndex):
        lv0 = set(df.columns.get_level_values(0))
        for t in tickers:
            if t in lv0:
                x = df[t].dropna(how="all")
                if len(x): out[t] = x
    else:
        out[tickers[0]] = df.dropna(how="all")
    return out

# ----------------------------------------------------------------------------------
# EODHD – betald kursdata utan strypning. Används när EODHD_KEY finns i miljön,
# annars Yahoo som förut. Varje aktie som saknas hos EODHD hämtas från Yahoo i stället.
# ----------------------------------------------------------------------------------
EODHD_KEY = (os.environ.get("EODHD_KEY") or "").strip()
EODHD_URL = "https://eodhd.com/api"
EODHD_STAT = {"ok": 0, "miss": 0, "err": 0, "fallback": 0}

# Yahoo-suffix → EODHD-börskod. Saknas suffixet är aktien amerikansk (.US).
EODHD_EXCH = {".ST": "ST", ".CO": "CO", ".OL": "OL", ".HE": "HE", ".DE": "XETRA", ".PA": "PA",
              ".L": "LSE", ".IL": "LSE", ".AS": "AS", ".SW": "SW", ".MC": "MC", ".MI": "MI",
              ".BR": "BR", ".LS": "LS", ".IR": "IR", ".WA": "WAR", ".VI": "VI", ".AT": "AT",
              ".TO": "TO", ".AX": "AU", ".T": "TSE", ".HK": "HK", ".KS": "KO", ".NS": "NSE", ".TW": "TW"}

def eodhd_symbol(t):
    """Översätter en Yahoo-ticker till EODHD:s format."""
    if t in EODHD_ALIAS: return EODHD_ALIAS[t]
    for suf, ex in EODHD_EXCH.items():
        if t.endswith(suf): return t[:-len(suf)] + "." + ex
    return t.replace("-", "-") + ".US"          # BRK-B.US fungerar hos EODHD

# Hastighetsspärr: EODHD tillåter 1 000 anrop per minut. Åtta trådar utan spärr gav
# 1 239 × "429 Too Many Requests" i en körning. Nu högst ~12 anrop per sekund (720/min)
# fördelat över alla trådar, och omförsök med väntetid när 429 ändå kommer.
import threading as _th
_RL = {"lock": _th.Lock(), "next": 0.0, "min_gap": 1 / 12.0}

def _rate_wait():
    with _RL["lock"]:
        now = time.time()
        if now < _RL["next"]: time.sleep(_RL["next"] - now); now = time.time()
        _RL["next"] = now + _RL["min_gap"]

def eodhd_get(path, **params):
    params["api_token"] = EODHD_KEY; params["fmt"] = "json"
    for attempt in range(4):
        _rate_wait()
        r = requests.get(f"{EODHD_URL}/{path}", params=params, timeout=30)
        if r.status_code == 404: return None
        if r.status_code == 429:
            time.sleep(3 * (attempt + 1))               # 3, 6, 9 s – låt kvoten återhämta sig
            continue
        r.raise_for_status()
        return r.json()
    r.raise_for_status()

def eodhd_eod(t, period="5y"):
    """Daglig kurshistorik för en aktie som en DataFrame i Yahoo-form (Open/High/Low/Close/Volume)."""
    m = re.fullmatch(r"(\d+)(y|mo)", str(period))
    yrs = (int(m.group(1)) * (1 if m.group(2) == "y" else 1 / 12)) if m else 5
    start = (dt.date.today() - dt.timedelta(days=int(365 * yrs) + 7)).isoformat()
    j = eodhd_get(f"eod/{eodhd_symbol(t)}", **{"from": start, "period": "d"})
    if not j: return None
    df = pd.DataFrame(j)
    if df.empty or "close" not in df: return None
    df["date"] = pd.to_datetime(df["date"]); df = df.set_index("date").sort_index()
    # EODHD justerar bara "adjusted_close" för splittar och utdelningar. Open/High/Low
    # måste skalas med samma faktor, annars blir ATR, toppkurser och stödnivåer fel
    # efter en split (Close en tiondel, High det gamla värdet).
    close = df["close"].astype(float)
    adj = df["adjusted_close"].astype(float) if "adjusted_close" in df else close
    factor = (adj / close.replace(0, np.nan)).fillna(1.0)
    out = pd.DataFrame({"Open": df["open"].astype(float) * factor,
                        "High": df["high"].astype(float) * factor,
                        "Low": df["low"].astype(float) * factor,
                        "Close": adj,
                        "Volume": df["volume"].astype(float) / factor})   # fler aktier efter split
    return out.dropna(how="all")

def dl_eodhd(tickers, period="5y"):
    """Hämtar alla tickers från EODHD parallellt. Returnerar {ticker: DataFrame}."""
    from concurrent.futures import ThreadPoolExecutor, as_completed
    out = {}
    def one(t):
        try:
            df = eodhd_eod(t, period)
            if df is not None and len(df) >= 20: return t, df, None
            return t, None, "tom serie"
        except Exception as e:
            m = re.sub(r"for url: \S+", "", str(e))[:70].strip()   # korta ned, ta bort URL med nyckel
            EODHD_STAT.setdefault("errs", []).append(m)
            return t, None, m
    with ThreadPoolExecutor(max_workers=6) as ex:                   # spärren ovan håller takten under 1 000/min
        futs = [ex.submit(one, t) for t in tickers]
        for i, f in enumerate(as_completed(futs), 1):
            t, df, err = f.result()
            if df is not None: out[t] = df; EODHD_STAT["ok"] += 1
            else:
                EODHD_STAT["miss" if err == "tom serie" else "err"] += 1
                DL_DIAG["chunk_fail"].append(t); DL_DIAG["chunk_err"][t] = "eodhd: " + (err or "?")
            if i % 200 == 0: print(f"  EODHD {i}/{len(tickers)}", flush=True)
    return out

DL_DIAG = {"chunk_fail": [], "chunk_err": {}}

# ----------------------------------------------------------------------------------
# HANDELSVALUTA PER AKTIE (2026-11-11)
# Tidigare sattes valutan av listan aktien kom från; aktier som bara fanns i STOXX 600 ("mixed") fick EUR när Yahoo inte
# svarade – 64 Londonaktier, 43 schweiziska, 18 polska, 6 svenska m.fl. stod i fel valuta. Nu hämtas valutan från EODHD:s
# symbollista per börs (en fråga per börs, cachad en vecka i lists_cache.json), i andra hand från bolagsinfon, i tredje hand
# från ticker-suffixet. Listmarknadens valuta används bara om allt annat saknas.
# ----------------------------------------------------------------------------------
SUFFIX_CCY = {".ST": "SEK", ".CO": "DKK", ".OL": "NOK", ".HE": "EUR", ".DE": "EUR", ".PA": "EUR", ".L": "GBX", ".IL": "USD",
              ".AS": "EUR", ".SW": "CHF", ".MC": "EUR", ".MI": "EUR", ".BR": "EUR", ".LS": "EUR", ".IR": "EUR", ".WA": "PLN",
              ".VI": "EUR", ".AT": "EUR", ".TO": "CAD", ".AX": "AUD", ".T": "JPY", ".HK": "HKD", ".KS": "KRW", ".NS": "INR", ".TW": "TWD"}
def suffix_ccy(t):
    for suf, c in SUFFIX_CCY.items():
        if t.endswith(suf): return c
    return "USD"

def eodhd_currencies(tickers):
    """{ticker: valuta} enligt EODHD:s symbollista för de börser som förekommer. Tom dict utan nyckel eller vid fel."""
    if not EODHD_KEY: return {}
    cache = _CACHE.get("_ccy") or {}
    if cache.get("m") and cache.get("ts") and _CACHE.get("_isin") and (dt.date.today() - dt.date.fromisoformat(cache["ts"])).days < 7:
        return cache["m"]
    exch = {}
    for t in tickers:
        for suf, ex in EODHD_EXCH.items():
            if t.endswith(suf): exch.setdefault(ex, suf); break
        else: exch.setdefault("US", "")
    out, isin = {}, {}
    for ex, suf in exch.items():
        try:
            j = eodhd_get(f"exchange-symbol-list/{ex}") or []
            for r in j:
                code, c = r.get("Code"), norm_ccy(r.get("Currency"))
                if not code or not c: continue
                out[code + suf] = c
                if r.get("Isin"): isin.setdefault(r["Isin"], code + suf)     # ISIN → ticker (radarn: FI:s insynsregister)
        except Exception as e:
            print(f"  valutalista {ex} misslyckades: {str(e)[:60]}")
    if out:
        _CACHE["_ccy"] = {"ts": _today(), "m": out}
        if isin: _CACHE["_isin"] = {"ts": _today(), "m": isin}
        try: json.dump(_CACHE, open(CACHE_FILE, "w", encoding="utf-8"))
        except Exception: pass
    return out

def ccy_for(t, info, fallback, ccymap):
    c = ccymap.get(t) if ccymap else None
    if not c and info: c = norm_ccy(info.get("currency"))
    if not c: c = suffix_ccy(t)
    return c or fallback

def dl(tickers, **kw):
    """Hämtar kursdata. Med EODHD_KEY satt hämtas dagsdata därifrån, och det som
    saknas kompletteras från Yahoo. Intradag (5m) går alltid via Yahoo."""
    out = {}
    if EODHD_KEY and kw.get("interval", "1d") == "1d" and not kw.get("prepost"):
        out = dl_eodhd(list(tickers), kw.get("period", "5y"))
        rest = [t for t in tickers if t not in out]
        if rest:
            print(f"  EODHD gav {len(out)} av {len(tickers)} – {len(rest)} hämtas från Yahoo i stället")
            EODHD_STAT["fallback"] += len(rest)
            # rensa EODHD-felen för dem som Yahoo kanske löser
            for t in rest: DL_DIAG["chunk_err"].pop(t, None)
            DL_DIAG["chunk_fail"] = [t for t in DL_DIAG["chunk_fail"] if t not in rest]
            tickers = rest
        else:
            return out
    for i in range(0, len(tickers), CHUNK):
        ch = tickers[i:i + CHUNK]
        try:
            # auto_adjust=True sedan 2026-11-05 (SPEC § 18): split- och utdelningsjusterade kurser, samma som EODHD-vägen (adjusted_close)
            # och backtestet. Med ojusterade kurser såg en split ut som en krasch och lagningen i repair_closes kunde "rätta" fel.
            df = retry(lambda: yf.download(ch, group_by="ticker", auto_adjust=True, progress=False, threads=True, timeout=45, **kw))
            got = split_frames(df, ch)
            out.update(got)
            miss = [t for t in ch if t not in got]
            if miss:
                DL_DIAG["chunk_fail"].extend(miss)
                for t in miss: DL_DIAG["chunk_err"][t] = "tom serie"
        except Exception as e:
            print("Varning: nedladdning misslyckades för", ch[:2], "…", e)
            DL_DIAG["chunk_fail"].extend(ch)
            for t in ch: DL_DIAG["chunk_err"][t] = str(e)[:60]
        print(f"  nedladdat {min(i + CHUNK, len(tickers))}/{len(tickers)}", flush=True)
    return out

def fib_zone(close, px, min_move=0.30):
    """Rekylzon (information, 2026-11-23): Fibonacci-rekyl av senaste stora uppgången inom ett år.
    Toppen = högsta stängning senaste 252 dagarna; botten = lägsta stängning FÖRE toppen i samma fönster.
    Kräver en uppgång på minst min_move (30 %). Zonen är 61,8–78,6 % rekyl; 50 % visas som början på rekylen,
    under 78,6 % räknas zonen som ogiltig (uppgången är i stort sett utraderad). Styr inga signaler (SPEC § 12)."""
    try:
        c = close.dropna()
        if len(c) < 60 or not px: return None
        ih = int(c.values.argmax())
        if ih < 10: return None
        hi = float(c.iloc[ih]); pre = c.iloc[:ih]
        il = int(pre.values.argmin()); lo = float(pre.iloc[il])
        if lo <= 0 or hi / lo - 1 < min_move: return None
        rng = hi - lo
        z50, z618, z786 = hi - .5 * rng, hi - .618 * rng, hi - .786 * rng
        st = "över" if px > z618 else ("i zonen" if px >= z786 else "under")
        return {"lo": round(lo, 2), "lod": str(pre.index[il].date()), "hi": round(hi, 2), "hid": str(c.index[ih].date()),
                "z50": round(z50, 2), "z618": round(z618, 2), "z786": round(z786, 2), "st": st,
                "dist": round((z618 / px - 1) * 100, 1), "ret": round((hi - px) / rng * 100, 1)}
    except Exception:
        return None

def sr_levels(close, px, win=5, tol=0.02, max_lv=7):
    """Stöd/motståndszoner ur lokala extrempunkter.

    win  – en punkt är lokal topp/botten om den är högst/lägst inom ±win dagar
    tol  – punkter inom tol (2 %) av varandra slås ihop till en zon
    Zonens styrka = antal träffar, med nyare träffar viktade högre.
    Returnerar nivåer sorterade efter styrka, med avstånd till aktuell kurs.
    """
    try:
        v = [float(x) for x in close]
        n = len(v)
        if n < win * 4 or not px: return []
        pts = []
        for i in range(win, n - win):
            seg = v[i - win:i + win + 1]
            if v[i] == max(seg): pts.append((v[i], i, "hi"))
            elif v[i] == min(seg): pts.append((v[i], i, "lo"))
        # senaste dagarna kan inte bekräftas som extrempunkt men räknas som färska nivåer
        if n >= 3:
            pts.append((max(v[-win:]), n - 1, "hi")); pts.append((min(v[-win:]), n - 1, "lo"))
        zones = []
        for p, i, kind in sorted(pts, key=lambda x: x[0]):
            for z in zones:
                if abs(p / z["lvl"] - 1) <= tol:
                    z["pts"].append((p, i, kind)); z["lvl"] = sum(q for q, _, _ in z["pts"]) / len(z["pts"])
                    break
            else:
                zones.append({"lvl": p, "pts": [(p, i, kind)]})
        out = []
        for z in zones:
            touches = len(z["pts"])
            if touches < 2 and abs(z["lvl"] / px - 1) > 0.15: continue   # enstaka gamla punkter långt bort
            rec = max(i for _, i, _ in z["pts"]) / max(1, n - 1)            # 1.0 = idag, 0 = för 6 mån sedan
            kinds = {k for _, _, k in z["pts"]}
            lo = min(q for q, _, _ in z["pts"]); hi = max(q for q, _, _ in z["pts"])
            out.append({"lvl": round(z["lvl"], 2), "lo": round(lo, 2), "hi": round(hi, 2),
                        "n": touches, "str": round(touches * (0.5 + 0.5 * rec), 2),
                        "role": "stöd" if z["lvl"] < px else "motstånd",
                        "both": len(kinds) > 1,                              # både tak och golv = extra stark
                        "dist": round((z["lvl"] / px - 1) * 100, 1)})
        out.sort(key=lambda z: -z["str"])
        return out[:max_lv]
    except Exception:
        return []

def structure(close, win=5):
    """Marknadsstruktur: gör aktien högre toppar OCH högre bottnar (upptrend),
    lägre toppar OCH lägre bottnar (nedtrend), eller något däremellan?

    Jämför de två–tre senaste bekräftade svängtopparna och svängbottnarna
    (extrempunkter inom ±win dagar) de senaste ~3 månaderna.
    Returnerar 'upp', 'ned', 'sidled' eller None, plus antal toppar/bottnar som jämförts.
    """
    try:
        v = [float(x) for x in close]
        n = len(v)
        if n < 30: return None
        his, los = [], []
        for i in range(win, n - win):
            if v[i] == v[i - 1]: continue              # platå – räkna vändpunkten en gång
            seg = v[i - win:i + win + 1]
            if v[i] == max(seg): his.append(v[i])
            elif v[i] == min(seg): los.append(v[i])
        his, los = his[-3:], los[-3:]
        if len(his) < 2 or len(los) < 2: return {"k": "sidled", "hi": len(his), "lo": len(los), "note": "för få svängpunkter"}
        hh = all(his[i] > his[i - 1] for i in range(1, len(his)))
        hl = all(los[i] > los[i - 1] for i in range(1, len(los)))
        lh = all(his[i] < his[i - 1] for i in range(1, len(his)))
        ll = all(los[i] < los[i - 1] for i in range(1, len(los)))
        if hh and hl: k = "upp"
        elif lh and ll: k = "ned"
        elif hh and ll: k = "vidgande"     # större svängar åt båda håll – osäkert
        elif lh and hl: k = "kil"          # smalnande intervall – utbrott väntas
        else: k = "sidled"
        return {"k": k, "hi": len(his), "lo": len(los)}
    except Exception:
        return None

def coverage_report(want, got, recs=None):
    """Jämför önskat mot hämtat universum, och mot föregående körning."""
    want_s, got_s = set(want), set(got)
    miss = sorted(want_s - got_s)
    def grp(t):
        if any(t.endswith(x) for x in (".ST", ".CO", ".OL", ".HE")): return "Norden"
        return "Europa/övrigt" if "." in t else "USA"
    from collections import Counter
    cm, cw = Counter(grp(t) for t in miss), Counter(grp(t) for t in want_s)
    print(f"\n=== TÄCKNING: {len(got_s)} av {len(want_s)} aktier ({len(got_s)/max(1,len(want_s))*100:.0f} %) ===")
    for g in sorted(cw):
        print(f"   {g:<16}{cw[g]-cm[g]:>5} av {cw[g]:<5} ({(cw[g]-cm[g])/cw[g]*100:>3.0f} %)   saknas {cm[g]}")
    # jämför med föregående körning
    prev = _CACHE.get("_coverage") or {}
    pset = set(prev.get("got", []))
    if pset:
        nya = got_s - pset; borta = pset - got_s
        print(f"   Mot föregående körning ({prev.get('ts','?')[:16]}): {len(nya)} tillkom, {len(borta)} föll bort")
        stabil = len(pset & got_s) / max(1, len(pset | got_s)) * 100
        print(f"   Överlapp mellan körningarna: {stabil:.0f} %")
        if borta:
            print(f"   Exempel på bortfallna: {', '.join(sorted(borta)[:12])}")
    if miss:
        print(f"   Exempel på aktier som saknas: {', '.join(miss[:15])}")
    _CACHE["_coverage"] = {"ts": dt.datetime.now(dt.timezone.utc).isoformat(), "got": sorted(got_s)}
    try: json.dump(_CACHE, open(CACHE_FILE, "w", encoding="utf-8"))
    except Exception: pass
    return {"want": len(want_s), "got": len(got_s), "miss_by_group": dict(cm),
            "missing": miss[:400]}

CUR_SYM = {"USD": "$", "EUR": "€", "SEK": "kr", "DKK": "kr", "NOK": "kr", "GBP": "£", "GBX": "p", "CHF": "CHF", "CAD": "$", "PLN": "zł"}
def norm_ccy(c): return {"GBp": "GBX", "GBX": "GBX"}.get(c, c)
def is_crypto(t): return t.endswith("-USD")
def is_us(t): return "." not in t and not is_crypto(t)
SESS = {".L": ("Europe/London", 480), ".SW": ("Europe/Zurich", 540), ".HE": ("Europe/Helsinki", 600), ".CO": ("Europe/Copenhagen", 540),
        ".OL": ("Europe/Oslo", 540), ".ST": ("Europe/Stockholm", 540), ".DE": ("Europe/Berlin", 540), ".PA": ("Europe/Paris", 540),
        ".AS": ("Europe/Amsterdam", 540), ".MC": ("Europe/Madrid", 540), ".MI": ("Europe/Rome", 540)}
def session(t):
    """(tidszon, öppningsminut) för tickerns börs. USA: New York 09:30."""
    if is_us(t): return "America/New_York", 570
    for suf, v in SESS.items():
        if t.endswith(suf): return v
    return "Europe/Stockholm", 540

NAMES = {}
# Bolag vars kod hos EODHD skiljer sig från Yahoos, eller som handlas över disk. Läggs alltid
# ovanpå katalogen, oavsett om den hämtades nu eller kom ur cachen.
MANUAL_NAMES = {"ROG.SW": "Roche Holding", "HELN.SW": "Helvetia Holding", "BALN.SW": "Baloise Holding",
                "SMDS.L": "DS Smith", "PHNX.L": "Phoenix Group", "EVR.L": "Evraz", "DLG.L": "Direct Line",
                "ICP.L": "Intermediate Capital", "INDV.L": "Indivior", "ROL.L": "Rotork", "SXS.L": "Spectris",
                "TPG.L": "TP ICAP", "HYMTF": "Hyundai Motor (OTC)", "KYOCY": "Kyocera (ADR)", "AZRE": "Azure Power",
                "CAJ": "Canon (ADR)", "ERJ": "Embraer (ADR)", "RH": "RH (Restoration Hardware)", "CWEN-A": "Clearway Energy A",
                "SYDB.CO": "Sydbank", "TOP.CO": "Topdanmark", "SCHA.OL": "Schibsted A", "ADE.OL": "Adevinta",
                "MOR.DE": "MorphoSys", "ARL.DE": "Aareal Bank", "SOW.DE": "Software AG", "VAR1.DE": "Varta",
                "NEOEN.PA": "Neoen", "FLTR.IR": "Flutter Entertainment", "AHT.L": "Ashtead Group"}
def load_names():
    """Fyller NAMES {yahoo-ticker: bolagsnamn} från EODHD:s börslistor, med cache."""
    global NAMES
    cached = _CACHE.get("_names") or {}
    if cached.get("v") == 2 and cached.get("ts") and (dt.date.today() - dt.date.fromisoformat(cached["ts"])).days < 14 and cached.get("m"):
        NAMES = dict(cached["m"]); NAMES.update(MANUAL_NAMES); return
    if not EODHD_KEY: NAMES = dict(cached.get("m") or {}); NAMES.update(MANUAL_NAMES); return
    out = dict(cached.get("m") or {})
    # EODHD-börskod → alla Yahoo-suffix som pekar dit (LSE → .L och .IL)
    inv = {}
    for suf, ex in EODHD_EXCH.items(): inv.setdefault(ex, []).append(suf)
    for ex in ["US"] + sorted(set(EODHD_EXCH.values())):
        try:
            j = eodhd_get(f"exchange-symbol-list/{ex}")
            if not j: continue
            sufs = [""] if ex == "US" else inv.get(ex, [])
            for row in j:
                code, name = (row.get("Code") or "").strip(), (row.get("Name") or "").strip()
                if not code or not name: continue
                for suf in sufs: out[code + suf] = name
                if ex == "US" and "-" in code: out[code.replace("-", ".")] = name   # CWEN-A ↔ CWEN.A
        except Exception as e:
            print(f"  namnlista {ex}: {str(e)[:50]}")
    out.update(MANUAL_NAMES)
    if out:
        NAMES = out
        _CACHE["_names"] = {"v": 2, "ts": _today(), "m": out}
        try: json.dump(_CACHE, open(CACHE_FILE, "w", encoding="utf-8"))
        except Exception: pass
        print(f"  Namnkatalog: {len(out)} bolag från EODHD")

def eodhd_quotes(tickers, batch=15):
    """Fördröjda kurser (15–20 min) för många aktier via EODHD:s real-time-ändpunkt.
    Batchar flera symboler per anrop. Returnerar {ticker: {px, chg, ts}}."""
    out = {}
    if not EODHD_KEY or not tickers: return out
    tk = list(dict.fromkeys(tickers))
    for i in range(0, len(tk), batch):
        chunk = tk[i:i + batch]
        syms = [eodhd_symbol(t) for t in chunk]
        back = dict(zip(syms, chunk))
        try:
            j = eodhd_get(f"real-time/{syms[0]}", s=",".join(syms[1:])) if len(syms) > 1 else eodhd_get(f"real-time/{syms[0]}")
            rows = j if isinstance(j, list) else ([j] if j else [])
            for r in rows:
                code = r.get("code"); t = back.get(code)
                px = _num(r.get("close")); prev = _num(r.get("previousClose"))
                if not t or not px or px <= 0: continue
                chg = _num(r.get("change_p"))
                if chg is None and prev: chg = (px / prev - 1) * 100
                out[t] = {"px": round(px, 2), "chg": round(chg or 0, 2), "ts": int(r.get("timestamp") or 0)}
        except Exception as e:
            print(f"  kurser {i}–{i+len(chunk)}: {str(e)[:50]}")
    return out

def _num(x):
    try: return float(x) if x not in (None, "", "NA") else None
    except Exception: return None

def eodhd_info(t):
    """Bolagsinfo från EODHD, översatt till samma nycklar som Yahoo så att resten av
    skannern inte behöver ändras. Returnerar {} om nyckel saknas eller bolaget inte finns."""
    if not EODHD_KEY or globals().get("_EODHD_NO_FUND"): return {}
    try:
        j = eodhd_get(f"fundamentals/{eodhd_symbol(t)}")
        if not j: return {}
        g = j.get("General") or {}; hl = j.get("Highlights") or {}; v = j.get("Valuation") or {}
        f = j.get("Financials") or {}
        # kassalikviditet och skuldsättning ur senaste balansräkningen
        bs = ((f.get("Balance_Sheet") or {}).get("yearly") or {})
        last = next(iter(bs.values()), {}) if bs else {}
        ca, cl = _num(last.get("totalCurrentAssets")), _num(last.get("totalCurrentLiabilities"))
        debt, eq = _num(last.get("totalLiab")), _num(last.get("totalStockholderEquity"))
        pm = _num(hl.get("ProfitMargin")); roe = _num(hl.get("ReturnOnEquityTTM")); roa = _num(hl.get("ReturnOnAssetsTTM"))
        return {
            "longName": g.get("Name"), "shortName": g.get("Name"), "sector": g.get("Sector"),
            "industry": g.get("Industry"), "country": g.get("CountryName"),
            "currency": g.get("CurrencyCode"), "exchange": g.get("Exchange"), "fullExchangeName": g.get("Exchange"),
            "quoteType": "EQUITY" if (g.get("Type") or "").lower().startswith("common") else g.get("Type"),
            "longBusinessSummary": g.get("Description"), "fullTimeEmployees": g.get("FullTimeEmployees"),
            "marketCap": _num(hl.get("MarketCapitalization")), "enterpriseValue": _num(v.get("EnterpriseValue")),
            "ebitda": _num(hl.get("EBITDA")), "trailingPE": _num(hl.get("PERatio")), "priceToBook": _num(v.get("PriceBookMRQ")),
            "profitMargins": pm, "returnOnEquity": roe, "returnOnAssets": roa,
            "earningsGrowth": _num(hl.get("QuarterlyEarningsGrowthYOY")),
            "revenueGrowth": _num(hl.get("QuarterlyRevenueGrowthYOY")),
            "trailingAnnualDividendYield": _num(hl.get("DividendYield")),
            "debtToEquity": (debt / eq * 100) if (debt and eq) else None,
            "currentRatio": (ca / cl) if (ca and cl) else None,
            "_src": "eodhd"}
    except Exception:
        return {}

INFO_KEEP = ("longName", "shortName", "sector", "industry", "country", "longBusinessSummary",
             "fullTimeEmployees", "marketCap", "currency", "exchange", "quoteType")
def info_cache_get(t):
    c = (_CACHE.get("_info") or {}).get(t)
    return dict(c["d"]) if c and c.get("d") else None
def info_cache_put(t, info):
    if not info or not (info.get("longName") or info.get("shortName")): return
    _CACHE.setdefault("_info", {})[t] = {"ts": _today(), "d": {k: info.get(k) for k in INFO_KEEP if info.get(k) is not None}}
def info_cache_save():
    try: json.dump(_CACHE, open(CACHE_FILE, "w", encoding="utf-8"))
    except Exception: pass
def get_info(t, tries=2, wait=2):
    """Bolagsinfo: EODHD först (ingen strypning), Yahoo som reserv. Det som hämtas sparas
    i cachen så att beskrivning, sektor och land finns kvar även när aktien inte är bland
    de 850 som hämtas i en viss körning."""
    i = eodhd_info(t)
    if i.get("longName"): info_cache_put(t, i); return i
    try:
        i = retry(lambda: yf.Ticker(t).info or {}, tries=tries, wait=wait)
        if i: info_cache_put(t, i)
        return i
    except Exception: return {}

def _norm_name(x):
    """Normaliserar bolagsnamn för matchning mot FI:s register: gemener, utan bolagsform och serie."""
    x = (x or "").lower()
    x = re.sub(r"\(publ\)|\bpubl\b|\bab\b|\basa\b|\boyj\b|\ba/s\b|\bser\.?\s*[abc]\b|\bclass\s*[abc]\b|\b[a-z]\b|\bholding\b|\bgroup\b|\bsdb\b", " ", x)
    x = re.sub(r"[^a-z0-9åäö]+", " ", x)
    return " ".join(x.split())

def apply_fi_short(recs):
    """Finansinspektionens blankningsregister: summan av nettokorta positioner >= 0,5 % per svensk emittent.
    Dagsfärsk, offentlig. Matchas på bolagsnamn eftersom registret saknar ticker; bara entydiga träffar används."""
    url = "https://www.fi.se/sv/vara-register/blankningsregistret/GetAktuellFile/"
    r = requests.get(url, timeout=40, headers={"User-Agent": "Mozilla/5.0"})
    r.raise_for_status()
    # FI levererar filen som OpenDocument (.ods); xlsx prövas först ifall formatet ändras
    try: df = pd.read_excel(io.BytesIO(r.content), engine="odf")
    except Exception: df = pd.read_excel(io.BytesIO(r.content))
    cols = {c: str(c).lower() for c in df.columns}
    cn = next((c for c, l in cols.items() if "emittent" in l or "namn" in l), None)
    cp = next((c for c, l in cols.items() if "procent" in l or "%" in l or "position" in l), None)
    cd = next((c for c, l in cols.items() if "datum" in l), None)
    if cn is None or cp is None:
        raise RuntimeError(f"okänt filformat, kolumner: {list(df.columns)[:6]}")
    fi = {}
    for _, row in df.iterrows():
        n = _norm_name(row[cn]); 
        try: p = float(str(row[cp]).replace(",", ".").replace("%", ""))
        except Exception: continue
        if n: fi[n] = (p, str(row[cd])[:10] if cd is not None else "")
    sv = {t: _norm_name(rr.get("n")) for t, rr in recs.items() if t.endswith(".ST")}
    hits = 0
    for t, n in sv.items():
        if not n: continue
        cands = [k for k in fi if k == n or k.startswith(n + " ") or n.startswith(k + " ")]
        if len(cands) != 1: continue
        p, d = fi[cands[0]]
        recs[t]["shp"] = round(p, 1); recs[t]["shs"] = "FI"; recs[t]["shd"] = d; hits += 1
    print(f"  Blankningsregistret (FI): {len(fi)} emittenter, {hits} svenska aktier matchade", flush=True)

def _ts(s):
    try: return dt.datetime.fromisoformat(str(s).replace("Z", "+00:00")).timestamp()
    except Exception: return 0

def _clean(s, n=170):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", s or "")).strip()[:n]

NEWS_DIAG = {"err": 0, "last": ""}
FEED_STATS = {}

# Yahoos aktienyheter slutade fungera hösten 2026: 0 träffar av 1876 aktier och
# hundratals strypta anrop per körning. Benzinga och Google News täcker behovet.
# Sätt YF_NEWS=1 som miljövariabel för att prova Yahoo igen.
YF_NEWS = os.environ.get("YF_NEWS") == "1"

def get_news(t):
    items = []
    if not YF_NEWS:
        return items
    try:
        for n in (yf.Ticker(t).news or [])[:8]:
            c = n.get("content") or n
            title = c.get("title") or ""
            if not title: continue
            url = ((c.get("canonicalUrl") or {}).get("url") or (c.get("clickThroughUrl") or {}).get("url") or c.get("link") or "")
            src = (c.get("provider") or {}).get("displayName") or c.get("publisher") or "Yahoo Finance"
            ts = _ts(c["pubDate"]) if c.get("pubDate") else int(c.get("providerPublishTime") or 0)
            items.append({"h": title, "s": _clean(c.get("summary") or c.get("description")), "src": src, "u": url, "ts": int(ts)})
    except Exception as e:
        NEWS_DIAG["err"] += 1; NEWS_DIAG["last"] = f"{type(e).__name__}: {e}"[:140]
    seen, out = set(), []
    for it in sorted(items, key=lambda x: -x["ts"]):
        k = it["u"] or it["h"]
        if it["h"] and k not in seen:
            seen.add(k); out.append(it)
    return out[:NEWS_KEEP]

def merge_news(*lists):
    seen, out = set(), []
    for it in sorted([x for l in lists for x in l], key=lambda x: -x["ts"]):
        k = it["u"] or it["h"]
        if it["h"] and k not in seen:
            seen.add(k); out.append(it)
    return out[:NEWS_KEEP]

def benzinga_news(t):
    if not BENZ: return []
    try:
        r = requests.get("https://api.benzinga.com/api/v2/news", timeout=10, headers={"accept": "application/json"},
                         params={"token": BENZ, "tickers": t.replace("-", "."), "pageSize": 5, "displayOutput": "abstract"}).json()
        out = []
        for n in r:
            try: ts = int(parsedate_to_datetime(n["created"]).timestamp())
            except Exception: ts = 0
            out.append({"h": n.get("title", ""), "s": _clean(n.get("teaser") or n.get("body")), "src": "Benzinga", "u": n.get("url", ""), "ts": ts})
        return out
    except Exception:
        return []

def fill_benzinga(recs, news, rank):
    """Benzinga hämtas bara för rankade amerikanska aktier (sparar API-anrop)."""
    if not BENZ: return 0, 0
    ids = []
    for k, r in rank.items():
        ids += (r["cand"][:30] + r["near"][:30]) if k == "DT" else r["mom"]
    ids = [t for t in dict.fromkeys(ids) if t in recs and is_us(t)][:200]
    ok = 0
    with ThreadPoolExecutor(max_workers=3) as ex:
        for t, items in ex.map(lambda x: (x, benzinga_news(x)), ids):
            if items: news[t] = merge_news(items, news.get(t, [])); ok += 1
    return len(ids), ok

def enrich(t):
    return t, get_info(t), get_news(t)

def google_rss(url):
    """Google News RSS (gratis, ingen nyckel). Titeln har formen 'Rubrik - Källa'."""
    r = requests.get(url, headers=UA, timeout=12); r.raise_for_status()
    out = []
    for it in ET.fromstring(r.content).iter("item"):
        title = (it.findtext("title") or "").strip()
        if not title: continue
        src = (it.findtext("source") or "").strip()
        if " - " in title:
            head, tail = title.rsplit(" - ", 1)
            title, src = head, (src or tail)
        try: ts = int(parsedate_to_datetime(it.findtext("pubDate")).timestamp())
        except Exception: ts = 0
        out.append({"h": title, "s": "", "src": src or "Google News", "u": (it.findtext("link") or "").strip(), "ts": ts})
    return out

def google_news(q, hl="en-US", gl="US", ceid="US:en"):
    from urllib.parse import quote_plus
    return google_rss(f"https://news.google.com/rss/search?q={quote_plus(q)}&hl={hl}&gl={gl}&ceid={ceid}")[:NEWS_KEEP]

def fill_news(recs, news, rank):
    """Reservkälla: hämtar Google News för rankade aktier som saknar nyheter från Yahoo."""
    ids = []
    for k, r in rank.items():
        ids += (r["cand"][:30] + r["near"][:30]) if k == "DT" else r["mom"]
    ids = [t for t in dict.fromkeys(ids) if t in recs and not news.get(t)][:250]
    def one(t):
        name = re.sub(r"\b(Inc|Corp|Corporation|Ltd|plc|AB|ASA|SE|NV|AG|SA|Holdings?|Company)\b\.?", "", recs[t]["n"]).strip(" ,.")
        sv = t.endswith(".ST")
        try:
            return t, (google_news(name + " aktie", "sv", "SE", "SE:sv") if sv else google_news(name + " stock"))
        except Exception:
            return t, []
    ok = 0
    with ThreadPoolExecutor(max_workers=4) as ex:
        for t, items in ex.map(one, ids):
            if items: news[t] = items; ok += 1
    return len(ids), ok

def fetch_feeds():
    out = []; FEED_STATS.clear()
    for name, url in FEEDS:
        n0 = len(out)
        try:
            if url.startswith("https://news.google.com/"):
                out += [dict(x, src=x["src"] if x["src"] != "Google News" else name) for x in google_rss(url)]
            else:
                r = requests.get(url, headers=UA, timeout=10); r.raise_for_status()
                root = ET.fromstring(r.content)
                A = "{http://www.w3.org/2005/Atom}"
                items = list(root.iter("item")) or list(root.iter(A + "entry"))
                for it in items:
                    title = (it.findtext("title") or it.findtext(A + "title") or "").strip()
                    if not title: continue
                    ts = 0
                    for tag in ("pubDate", "dc:date", A + "updated", A + "published"):
                        v = it.findtext(tag)
                        if v:
                            try: ts = int(parsedate_to_datetime(v).timestamp()); break
                            except Exception:
                                try: ts = int(dt.datetime.fromisoformat(v.replace("Z", "+00:00")).timestamp()); break
                                except Exception: pass
                    link = (it.findtext("link") or "").strip()
                    if not link:
                        le = it.find(A + "link"); link = (le.get("href") if le is not None else "") or ""
                    desc = it.findtext("description") or it.findtext(A + "summary") or ""
                    out.append({"h": title, "s": _clean(desc), "src": name, "u": link, "ts": ts})
            FEED_STATS[name] = len(out) - n0
        except Exception as e:
            FEED_STATS[name] = 0
            print("Varning: RSS-källa misslyckades:", name, e)
    seen, res = set(), []
    for x in sorted(out, key=lambda x: -x["ts"]):
        k = x["u"] or x["h"]
        if k not in seen: seen.add(k); res.append(x)
    return sv_quota(res, 120, 40)

SV_SOURCES = {"Dagens industri", "DI", "EFN", "Placera", "Privata Affärer", "Börskollen", "Realtid",
              "SVT Ekonomi", "DN Ekonomi", "Nordnet", "Investing.com Sverige", "Investing.com Sverige (sök)",
              "MarketScreener Sverige", "Google News – börsen idag", "Google News – börsen"}

def sv_quota(res, n, n_sv):
    """Svenska källor garanteras n_sv av n platser; resten fylls i tidsordning (2026-12-29: användes bara i
    skanningen – det snabba nyhetsjobbet skar sedan till de 80 nyaste och tappade de svenska på kvällen)."""
    res = sorted(res, key=lambda x: -x["ts"])
    sv = [x for x in res if x["src"] in SV_SOURCES][:n_sv]
    svk = {x["u"] or x["h"] for x in sv}
    rest = [x for x in res if (x["u"] or x["h"]) not in svk][:n - len(sv)]
    return sorted(sv + rest, key=lambda x: -x["ts"])

def index_series():
    """Jämförelseindex för transaktionsloggen (SPEC § 17, 2026-11-11): OMXSPI, MSCI World (via ETF:en URTH, USD) och USD/SEK,
    fem års dagliga stängningar. EODHD först, Yahoo som reserv, förra skanningens serie i sista hand. Information – styr inget."""
    try: prev = (json.load(open("data.json", encoding="utf-8")).get("idx") or {})
    except Exception: prev = {}
    spec = {"OMXSPI": ("OMXSPI.INDX", "^OMXSPI"), "WORLD": ("URTH.US", "URTH"), "USDSEK": ("USDSEK.FOREX", "USDSEK=X")}
    start = (dt.date.today() - dt.timedelta(days=5 * 365 + 7)).isoformat()
    out = {}
    for k, (es, ys) in spec.items():
        ser = None
        if EODHD_KEY:
            try:
                j = eodhd_get(f"eod/{es}", **{"from": start, "period": "d"}) or []
                rows = [(r["date"], float(r.get("adjusted_close") or r["close"])) for r in j if r.get("close")]
                if len(rows) > 100: ser = {"d": [r[0] for r in rows], "p": [round(r[1], 2) for r in rows]}
            except Exception as e: print(f"  index {k}: EODHD {str(e)[:50]}")
        if ser is None:
            try:
                h = yf.Ticker(ys).history(period="5y")["Close"].dropna()
                if len(h) > 100: ser = {"d": [i.strftime("%Y-%m-%d") for i in h.index], "p": [round(float(v), 2) for v in h.values]}
            except Exception: pass
        if ser is None and k in prev: ser = prev[k]; print(f"  index {k}: förra skanningens serie")
        if ser: out[k] = ser
    desc = ", ".join(k + " t.o.m. " + v["d"][-1] for k, v in out.items()) or "inga"
    print("  jämförelseindex: " + desc)
    return out

def fx_rates(ccys):
    """Växelkurser till SEK. Yahoo först; EODHD:s valutakurser som reserv; i sista hand förra skanningens kurs (2026-11-11:
    PLN saknades helt när Yahoo inte svarade, och appen räknade då 1 zł = 1 kr)."""
    out = {"SEK": 1.0}
    try: prev = (json.load(open("data.json", encoding="utf-8")).get("fx") or {})
    except Exception: prev = {}
    for c in ccys:
        if c == "SEK": continue
        base = "GBP" if c == "GBX" else c                         # London handlas i pence (GBX)
        v = None
        try:
            h = yf.Ticker(f"{base}SEK=X").history(period="5d")
            v = float(h["Close"].dropna().iloc[-1])
        except Exception: pass
        if not v and EODHD_KEY:
            try:
                j = eodhd_get(f"eod/{base}SEK.FOREX", **{"from": (dt.date.today() - dt.timedelta(days=10)).isoformat(), "period": "d"})
                if j: v = float(j[-1]["close"])
            except Exception: pass
        if v: out[c] = round(v / 100 if c == "GBX" else v, 4)
        elif c in prev: out[c] = prev[c]; print(f"  växelkurs {c}: förra skanningens värde {prev[c]} (ingen källa svarade)")
        else: print(f"  VARNING: ingen växelkurs för {c}")
    return out

# ----------------------------------------------------------------------------------
# ANALYS
# ----------------------------------------------------------------------------------
POS = ("beat", "upgrade", "raises", "surge", "record", "growth", "strong", "buy", "höjer", "rekord")
NEG = ("miss", "downgrade", "cuts", "falls", "probe", "lawsuit", "weak", "sell", "sänker", "varning")

def sentiment(news):
    s = 0
    for n in news:
        h = n["h"].lower()
        s += any(w in h for w in POS) - any(w in h for w in NEG)
    return max(-1, min(1, s / 3)) if news else 0

def rsi(c, n=14):
    d = c.diff(); u = d.clip(lower=0).rolling(n).mean(); l = (-d.clip(upper=0)).rolling(n).mean()
    uv, lv = u.iloc[-1], l.iloc[-1]
    if pd.isna(uv) or pd.isna(lv): return 50.0
    if lv == 0: return 100.0 if uv > 0 else 50.0
    return float(100 - 100 / (1 + uv / lv))

def intraday_stats(df):
    """Pre-market high/volym, öppning och senaste kurs för en amerikansk aktie (tider i New York)."""
    try:
        df = df.dropna(subset=["Close"])
        if df.empty: return None
        idx = df.index
        idx = idx.tz_localize("UTC") if idx.tz is None else idx
        df = df.copy(); df.index = idx.tz_convert("America/New_York")
        day = df.index[-1].date()
        td = df[df.index.date == day]
        mins = td.index.hour * 60 + td.index.minute
        pre = td[mins < 570]; reg = td[(mins >= 570) & (mins < 960)]
        # efter 16:00 New York: senaste kurs = sista stapeln i ordinarie handel, inte efterhandeln (2026-11-23)
        last = float(reg["Close"].iloc[-1]) if len(reg) and (mins[-1] >= 960) else float(td["Close"].iloc[-1])
        return {"day": day, "last": last,
                "pre_high": float(pre["High"].max()) if len(pre) else None,
                "pre_vol": int(pre["Volume"].sum()) if len(pre) else 0,
                "open": float(reg["Open"].iloc[0]) if len(reg) else None}
    except Exception:
        return None

def num(x, d=1):
    try:
        if x is None or (isinstance(x, float) and math.isnan(x)): return None
        return round(float(x), d)
    except Exception: return None

def _fin_row(df, *names):
    """Hämtar en rad ur ett Yahoo-bokslut. Radnamnen skiljer sig mellan yfinance-versioner,
    därför provas flera stavningar. Returnerar en lista med år, nyaste först."""
    try:
        if df is None or df.empty: return None
        idx = {str(i).lower().replace(" ", ""): i for i in df.index}
        for n in names:
            k = n.lower().replace(" ", "")
            if k in idx:
                ser = df.loc[idx[k]].dropna()
                if len(ser): return [float(x) for x in ser.tolist()]
    except Exception:
        pass
    return None

def piotroski(tk):
    """Piotroski F-score (0–9). Delar som kräver jämförelse mot föregående år hoppas över
    när Yahoo saknar historiken. Returnerar (poäng, antal bedömda delar)."""
    try:
        bs, cf, fin = tk.balance_sheet, tk.cashflow, tk.financials
    except Exception:
        return None, 0
    ta  = _fin_row(bs, "Total Assets")
    ni  = _fin_row(fin, "Net Income", "Net Income Common Stockholders", "Net Income From Continuing Operations")
    ocf = _fin_row(cf, "Operating Cash Flow", "Total Cash From Operating Activities")
    ltd = _fin_row(bs, "Long Term Debt", "Long Term Debt And Capital Lease Obligation")
    ca  = _fin_row(bs, "Current Assets", "Total Current Assets")
    cl  = _fin_row(bs, "Current Liabilities", "Total Current Liabilities")
    sh  = _fin_row(bs, "Ordinary Shares Number", "Share Issued")
    gp  = _fin_row(fin, "Gross Profit")
    rev = _fin_row(fin, "Total Revenue", "Operating Revenue")
    pts = [0]; n = [0]
    def add(cond):
        n[0] += 1
        if cond: pts[0] += 1
    two = lambda *xs: all(x and len(x) > 1 for x in xs)
    roa = None
    if ni and ta:
        roa = [ni[i] / ta[i] for i in range(min(len(ni), len(ta))) if ta[i]]
    # Lönsamhet
    if roa: add(roa[0] > 0)                                   # 1 positiv ROA
    if ocf: add(ocf[0] > 0)                                   # 2 positivt kassaflöde
    if roa and len(roa) > 1: add(roa[0] > roa[1])             # 3 stigande ROA
    if ocf and ni: add(ocf[0] > ni[0])                        # 4 kassaflöde över vinst (låga periodiseringar)
    # Skuld och likviditet
    if two(ltd, ta): add(ltd[0] / ta[0] <= ltd[1] / ta[1])    # 5 minskad långfristig skuld
    if two(ca, cl): add(ca[0] / cl[0] > ca[1] / cl[1])        # 6 bättre kassalikviditet
    if two(sh): add(sh[0] <= sh[1] * 1.01)                    # 7 inga nya aktier
    # Effektivitet
    if two(gp, rev): add(gp[0] / rev[0] > gp[1] / rev[1])     # 8 bättre bruttomarginal
    if two(rev, ta): add(rev[0] / ta[0] > rev[1] / ta[1])     # 9 bättre kapitalomsättning
    return (pts[0], n[0]) if n[0] >= 5 else (None, n[0])

def rel_liquidity(recs):
    """Beräknar omsättning JÄMFÖRT MED SIN EGEN BÖRS (information, styr inget sedan 2026-11-05).

    En absolut dollargräns straffar nordiska och europeiska bolag systematiskt, eftersom
    deras börser omsätter mindre än de amerikanska. Relativt mått gör urvalet rättvist.
    """
    import statistics as _st
    by = {}
    for t, r in recs.items():
        if r.get("adv"): by.setdefault(r["m"][0], []).append(r["adv"])
    med = {k: _st.median(v) for k, v in by.items() if len(v) >= 8}
    n = 0
    # 2026-11-05 (paritet): avdraget −4/−10/−18 togs bort. Det fanns bara i appen – inte i backtestet och inte i SPEC –
    # och flyttade aktier ut ur toppens liketgrupp på ett sätt som aldrig validerats. Kvoten mot börsens median
    # sparas som information ("liq"); det enda likviditetsvillkoret som styr är golvet LIGHT_MIN_DV i handelsvalutan.
    for t, r in recs.items():
        m0, adv = r["m"][0], r.get("adv")
        if not adv or m0 not in med: continue
        r["liq"] = round(adv / med[m0], 2); n += 1
    info_cache_save()
    _nn = sorted(t for t, r in recs.items() if not r.get("n") or r["n"] == t)
    if _nn: print(f"NAMN SAKNAS för {len(_nn)} aktier: {', '.join(_nn)}")
    print(f"Likviditet: kvot mot börsens median beräknad för {n} aktier ({len(med)} börser); inget avdrag (paritet 2026-11-05)")
    return recs

def earn_date(info):
    """Nästa rapportdatum från Yahoo Finance (earningsDate)."""
    if not info or not isinstance(info, dict):
        return None
    import datetime as _dt
    for key in ("earningsDate", "earningsDates"):
        v = info.get(key)
        if not v: continue
        if isinstance(v, list):
            now = _dt.datetime.now(_dt.timezone.utc)
            future = sorted([x for x in v if isinstance(x, (int, float)) and _dt.datetime.fromtimestamp(x, _dt.timezone.utc) >= now - _dt.timedelta(days=1)])
            if future: return _dt.datetime.fromtimestamp(future[0], _dt.timezone.utc).strftime("%Y-%m-%d")
            nums = [x for x in v if isinstance(x, (int, float))]
            if nums: return _dt.datetime.fromtimestamp(max(nums), _dt.timezone.utc).strftime("%Y-%m-%d")
        elif isinstance(v, (int, float)):
            return _dt.datetime.fromtimestamp(v, _dt.timezone.utc).strftime("%Y-%m-%d")
    return None

def short_about(txt, n=240):
    """Kortar Yahoos företagsbeskrivning till ~2 meningar."""
    t = re.sub(r"\s+", " ", (txt or "")).strip()
    if not t: return None
    if len(t) <= n: return t
    out = ""
    for sent in re.split(r"(?<=[.!?])\s+", t):
        if len(out) + len(sent) + 1 > n: break
        out = (out + " " + sent).strip()
    return out or (t[:n - 1].rsplit(" ", 1)[0] + "…")

def repair_closes(d, up=3.0, dn=-0.8, back_days=5):
    """Laga i stället för kasta (SPEC § 16, 2026-11-05) – samma regel som backtest.repair_glitches: en dagsrörelse över +up /
    under dn som är tillbaka inom ±50 % inom back_days handelsdagar ersätts med föregående stängning. Felet som består lämnas."""
    try:
        c = d["Close"].astype(float).values.copy(); n_fix = 0
        for i0 in range(1, len(c)):
            b = c[i0 - 1]
            if not (b == b and b > 0) or c[i0] != c[i0] or (c[i0] / b - 1 <= up and c[i0] / b - 1 >= dn): continue
            j = next((k for k in range(i0, min(len(c), i0 + back_days + 1)) if c[k] == c[k] and 0.5 <= c[k] / b <= 2.0), None)
            if j is None: continue
            c[i0:j] = b; n_fix += j - i0
        if n_fix:
            d = d.copy(); d["Close"] = c
    except Exception:
        pass
    return d

_AN_CACHE = None
def an_dates(t):
    """Rapportdatum ur analysts.json (analysts.yml hämtar dem från Yahoo, 2026-11-23): (nästa, [tidigare])."""
    global _AN_CACHE
    if _AN_CACHE is None:
        try: _AN_CACHE = json.load(open("analysts.json", encoding="utf-8")).get("stocks") or {}
        except Exception: _AN_CACHE = {}
    a = _AN_CACHE.get(t) or {}
    return a.get("ed"), list(a.get("eds") or [])

def earn_react(cd, eds, n=8):
    """Kursreaktion på de senaste n rapporterna: stängning sista dagen före rapportdagen → första stängningen efter den.
    Fångar både rapporter före börsens öppning och efter stängning. Information (rapportkalendern, 2026-11-23)."""
    out = []
    try:
        for d in sorted(eds, reverse=True):
            ts = pd.Timestamp(d)
            b, a = cd[cd.index < ts], cd[cd.index > ts]
            if len(b) and len(a) and b.iloc[-1] > 0 and (a.index[0] - ts).days <= 5:
                out.append([d, round((a.iloc[0] / b.iloc[-1] - 1) * 100, 1)])
            if len(out) >= n: break
    except Exception:
        pass
    if not out: return None
    mv = [x[1] for x in out]
    return {"mv": out, "avg": round(sum(abs(x) for x in mv) / len(mv), 1), "up": sum(1 for x in mv if x > 0), "max": max(mv, key=abs)}

def build(t, d, intr, info, news, mk0, sent=None, nf=None):
    """Räknar fram en aktiepost. Ren funktion – inget nätverk."""
    d = repair_closes(d.dropna(subset=["Close"]))
    # 2026-12-31 (ägarens beslut, ANT/Anthropic noterad 19 nov): golvet sänkt 61 → MIN_DAYS handelsdagar. En nynoterad aktie
    # kommer med i universumet (kurs, graf, innehav, sök) men får poäng 0 tills Clenow/SMA finns och är NYNOTERAD enligt
    # SPEC § 9 tills tolv månaders historik finns – den kan aldrig rankas eller köpas. Appen tolererar null i måtten (nb/sh).
    if len(d) < MIN_DAYS: return None
    us = is_us(t)
    # 2026-11-23: finns redan en dagsstängning för intradagsdagen (skanning efter börsens stängning) används den officiella
    # stängningen – inte senaste 5-minutersstapeln, som med prepost=True är efterhandelns kurs (fel i ~400 USA-aktier, t.ex. ZS +16 %).
    # SPEC § 2: signaler räknas på stängningen. Förmarknadens high/volym och öppningen behålls för daghandelsfälten.
    if intr and len(d) and d.index[-1].date() >= intr["day"]:
        prev = d.iloc[-2]; px = float(d["Close"].iloc[-1]); closes = d["Close"].tolist()
        cdates = list(d.index)
        opn = intr["open"] if intr.get("open") else (float(d["Open"].iloc[-1]) if "Open" in d else None)
        pre_high, pre_vol = intr["pre_high"], intr["pre_vol"]
        vols = d["Volume"].iloc[:-1]; past = d.iloc[:-1]
    elif intr:
        past = d[d.index.date < intr["day"]]
        if len(past) < MIN_DAYS - 1: return None
        prev = past.iloc[-1]; px = intr["last"]; closes = past["Close"].tolist() + [px]
        cdates = list(past.index) + [pd.Timestamp(intr["day"])]
        opn, pre_high, pre_vol = intr["open"], intr["pre_high"], intr["pre_vol"]
        vols = past["Volume"]
    else:
        prev = d.iloc[-2]; px = float(d["Close"].iloc[-1]); closes = d["Close"].tolist()
        cdates = list(d.index)
        opn = float(d["Open"].iloc[-1]) if "Open" in d else None
        pre_high, pre_vol = None, 0
        vols = d["Volume"].iloc[:-1]
    c = pd.Series(closes, dtype="float64")
    try:
        cd = pd.Series(closes, index=pd.DatetimeIndex(cdates).tz_localize(None), dtype="float64")   # daterad kopia för kalender-12-1
    except Exception:
        cd = None
    s50, s200 = c.rolling(50).mean(), c.rolling(200).mean()
    sma50, sma200, sma200_prev, sma50_prev = float(s50.iloc[-1]), float(s200.iloc[-1]), float(s200.iloc[-2]), float(s50.iloc[-2])
    ema12, ema26 = float(c.ewm(span=12).mean().iloc[-1]), float(c.ewm(span=26).mean().iloc[-1])
    pc = float(prev["Close"]); chg = (px / pc - 1) * 100
    def ret(n): return (px / float(c.iloc[-n - 1]) - 1) * 100 if len(c) > n else 0.0
    r1, r3, r6 = ret(21), ret(63), ret(126)

    # --- 12-1-momentum: 12 månaders avkastning EXKLUSIVE den senaste månaden.
    # Senaste månaden utelämnas för att den statistiskt tenderar att vända (kortsiktig reversal).
    # 2026-11-05 (SPEC 2.0 § 3, paritetstest P2): 12-1 räknas i KALENDERMÅNADER – senaste stängning på eller före samma
    # datum en respektive tolv månader tillbaka – inte 21/252 egna handelsdagar. Samma definition som backtestets m121_cal.
    m121, m_short = None, False
    cl_ = None
    if cd is not None:
        _d = cd.index[-1]
        _p1 = cd.asof(_d - pd.DateOffset(months=1)); _p12 = cd.asof(_d - pd.DateOffset(months=12))
        if cd.index[0] <= _d - pd.DateOffset(months=12) and _p1 == _p1 and _p12 == _p12 and _p12 > 0:
            m121 = (float(_p1) / float(_p12) - 1) * 100
        elif len(c) > 127:
            m121 = (float(c.iloc[-22]) / float(c.iloc[-127]) - 1) * 100   # 6-1 som reserv
            m_short = True
    elif len(c) > 253:
        m121 = (float(c.iloc[-22]) / float(c.iloc[-253]) - 1) * 100       # reserv utan datum (ska inte inträffa)
    elif len(c) > 127:
        m121 = (float(c.iloc[-22]) / float(c.iloc[-127]) - 1) * 100; m_short = True
    # Clenow-momentum (SPEC 2.0 § 3): årstaktad lutning i regression av log-kurs mot tid över CLENOW_N dagar, gånger R², i procent.
    # Samma formel som backtest.py clenow_panel (validerad #76/#79, 2026-11-05).
    if len(c) >= CLENOW_N:
        try:
            _y = np.log(c.iloc[-CLENOW_N:].astype(float).values); _x = np.arange(CLENOW_N, dtype=float)
            _slope, _icpt = np.polyfit(_x, _y, 1)
            _fit = _slope * _x + _icpt; _ss = ((_y - _y.mean()) ** 2).sum()
            _r2 = 1 - ((_y - _fit) ** 2).sum() / _ss if _ss > 0 else 0.0
            cl_ = float((math.exp(_slope * 252) - 1) * 100 * max(0.0, float(_r2)))
        except Exception:
            cl_ = None

    # --- volatilitet: årlig standardavvikelse på dagsavkastning (126 dagar) ---
    vol = None
    try:
        rr = c.pct_change().dropna()
        if len(rr) >= 60:
            vol = float(rr.iloc[-126:].std() * (252 ** 0.5) * 100)
    except Exception:
        vol = None

    # --- stöd- och motståndsnivåer (information: ritas i grafen, flaggas vid närhet) ---
    # Lokala toppar/bottnar de senaste 6 månaderna, klustrade till zoner, viktade efter
    # antal träffar och närhet i tid. Rollbyte: en bruten topp räknas som stöd.
    sr = sr_levels(c.iloc[-250:], px)        # 12 månader; nyare träffar väger tyngre
    # rekylzon, rapportkalender, sektorrotation och 13F-inköpskurs (2026-11-23, information) – kräver datumindex
    ed_an, eds = an_dates(t)
    fz = er = qavg = r3ly = lt3 = None
    try:
        cd = pd.Series(closes, index=pd.DatetimeIndex([pd.Timestamp(x).tz_localize(None) if getattr(pd.Timestamp(x), "tzinfo", None) else pd.Timestamp(x) for x in cdates]).normalize(), dtype="float64")
        fz = fib_zone(cd.iloc[-252:], px)    # rekylzon 61,8–78,6 % av senaste stora uppgången
        if eds: er = earn_react(cd, eds)
        # långsiktig stabilitet (Börsdeskens flik Value, 2026-11-23): 3 år – årstakt, jämnhet (R² på veckokurser), största ras, antal positiva år
        if len(cd) >= 700:
            w = cd.iloc[-757:].dropna(); yrs = (len(w) - 1) / 252   # 757 punkter = tre hela år (positiva år räknas på alla tre)
            if len(w) >= 700 and w.iloc[0] > 0:
                cagr = (w.iloc[-1] / w.iloc[0]) ** (1 / yrs) - 1
                wk = np.log(w.iloc[::5].values); xx = np.arange(len(wk)); r2 = float(np.corrcoef(xx, wk)[0, 1] ** 2) if len(wk) > 10 else None
                mdd = float((w / w.cummax() - 1).min())
                yp = int(sum(1 for k in range(3) if len(w) > 252 * (k + 1) and w.iloc[-1 - 252 * k] > w.iloc[-1 - 252 * (k + 1)]))
                lt3 = {"cagr": round(cagr * 100, 1), "r2": round(r2, 2) if r2 is not None else None, "mdd": round(mdd * 100, 1), "yp": yp}
        q = cd.iloc[-400:].groupby(cd.index[-400:].to_period("Q")).mean().iloc[-5:]
        qavg = {str(k.end_time.date()): round(float(v), 2) for k, v in q.items()}
    except Exception:
        pass
    try:
        if len(c) >= 253 and c.iloc[-253] > 0: r3ly = num((c.iloc[-190] / c.iloc[-253] - 1) * 100)   # 3-mån-avkastning för ett år sedan
    except Exception:
        r3ly = None
    strc = structure(c.iloc[-70:])

    # --- försämringsmått (visas som information i appen, styr inga signaler) ---
    obvs = ath_gap = ath_chg = ltops = None
    try:
        # c har heltalsindex medan vols har datumindex – de måste riktas in mot varandra,
        # annars ger multiplikationen bara tomma värden.
        vv = pd.Series(vols.astype(float).tolist(), dtype="float64")
        if len(vv) < len(c): vv = pd.concat([vv, pd.Series([float(vv.iloc[-1])] * (len(c) - len(vv)))], ignore_index=True)
        vv = vv.iloc[:len(c)].reset_index(drop=True)
        sgn = c.diff().apply(lambda x: 0.0 if x != x else (1.0 if x > 0 else (-1.0 if x < 0 else 0.0)))
        obv = (sgn * vv.fillna(0)).cumsum()
        sd = float(obv.iloc[-60:].std()) if len(obv) >= 60 else 0.0
        if sd > 0 and len(obv) > 21:
            obvs = float(obv.iloc[-1] - obv.iloc[-21]) / sd      # volymbalansens riktning
    except Exception:
        obvs = None
    try:
        ath = float(c.max())
        if ath > 0:
            ath_gap = (ath - px) / ath * 100                      # procent under högsta notering
            if len(c) > 22:
                px_m = float(c.iloc[-22]); ath_m = float(c.iloc[:-21].max())
                if ath_m > 0:
                    ath_chg = ath_gap - (ath_m - px_m) / ath_m * 100   # förändring senaste månaden
    except Exception:
        pass
    try:
        # Räkna veckor med lägre topp I RAD, räknat BAKÅT FRÅN SENASTE VECKAN.
        # Tidigare version hoppade över den senaste veckan helt och räknade dessutom
        # antal negativa jämförelser var som helst i fönstret, inte antal i följd.
        # En aktie som fallit i fem veckor men vänt upp den senaste får nu 0, inte 4.
        if len(c) > 40:
            w = [float(c.iloc[-(i + 1) * 5:len(c) - i * 5].max()) if i else float(c.iloc[-5:].max())
                 for i in range(7)]                      # veckotoppar, nyast först
            n = 0
            for i in range(6):
                if w[i] == w[i] and w[i + 1] == w[i + 1] and w[i] < w[i + 1]: n += 1
                else: break                              # bryt så fort en vecka gör högre topp
            ltops = n
    except Exception:
        ltops = None

    # --- likviditet: snittomsättning per dag (20 dagar), omräknad till USD ---
    FXU = {"USD": 1.0, "SEK": 0.10, "NOK": 0.096, "DKK": 0.147, "EUR": 1.08, "GBp": 0.0127,
           "GBX": 0.0127, "GBP": 1.27, "CHF": 1.12, "JPY": 0.0066, "HKD": 0.128, "CAD": 0.73,
           "TWD": 0.031, "INR": 0.0119, "AUD": 0.65, "KRW": 0.00072, "NZD": 0.60, "BRL": 0.18}
    adv = adv_loc = None
    try:
        v20s = vols.iloc[-20:].astype(float)
        p20s = c.iloc[-len(v20s) - 1:-1].astype(float)
        adv_loc = float((v20s.values * p20s.values).mean())                    # i handelsvalutan – samma mått som backtestet
        adv = adv_loc * FXU.get((mk0 or {}).get("ccy", "USD"), 1.0)            # i USD – visas i appen
    except Exception:
        adv = adv_loc = None
    v20 = float(vols.iloc[-20:].mean()) if len(vols) else 0
    volx = float(vols.iloc[-1]) / v20 if v20 else 1.0
    rs = rsi(c)

    # --- grundvärden ---
    pe, pb = info.get("trailingPE"), info.get("priceToBook")
    eg = (info.get("earningsGrowth") or 0) * 100; rg = (info.get("revenueGrowth") or 0) * 100
    pm = (info.get("profitMargins") or 0) * 100
    de, cr = info.get("debtToEquity"), info.get("currentRatio")
    dy = (info.get("trailingAnnualDividendYield") or 0) * 100
    ev, ebitda, roa = info.get("enterpriseValue"), info.get("ebitda"), info.get("returnOnAssets")

    sent = sentiment(news) if sent is None else sent
    nf = (any(n["ts"] > time.time() - 86400 for n in news) if nf is None else nf)
    hist = past if intr else d.iloc[:-1]
    pdh, pdl = float(prev["High"]), float(prev["Low"])
    try:
        h_, l_, c_ = hist["High"].astype(float), hist["Low"].astype(float), hist["Close"].astype(float)
        tr = pd.concat([h_ - l_, (h_ - c_.shift()).abs(), (l_ - c_.shift()).abs()], axis=1).max(axis=1)
        atr = float(tr.iloc[-14:].mean())
    except Exception:
        atr = px * 0.02
    last20 = c.iloc[-21:-1]
    rng = (float(last20.max()) - float(last20.min())) / float(last20.mean()) * 100
    bo = bool(px > float(last20.max()) and volx >= 1.2 and px > sma50)      # breakout över 20-dagarshögsta på volym
    rng20 = rng                                                              # 20-dagarsintervall i % (variabeln rng skrivs över längre ned)
    stag = bool(rng < 8 and abs(r1) < 3)                                    # stagnation: smalt intervall, ingen rörelse
    # ===================== POÄNGMODELL v2 =====================
    # Kärnan är 12-1-momentum: tolv månaders avkastning utan den senaste månaden.
    # Volatilitetsjusteringen testades i backtestet och togs bort: den kostade 4,7
    # procentenheter per år (10,6 % mot 15,3 %). Ren 12-1-avkastning fungerar bättre.
    # Taket höjt 80 → 150 % och lika poäng avgörs av 12-1 (backtest --tie 2026-11-04): med tak 80 delade
    # 36 aktier poängen 100 och ordningen mellan dem avgjordes av skanningsordningen. Att låta 12-1 avgöra
    # gav 36 mot 20 % per år, vann alla tolv delprov och höll vid dubbla kostnader. Tak 150 (X4) hade
    # grundaste nedgången och bäst resultat vid förskjutet kvartal.
    if m121 is not None:
        mom = min(max(m121, 0), MOM_CAP) / MOM_CAP * 100
        if m_short: mom *= 0.85                            # 6-1 som reserv är mindre tillförlitlig
    else:
        mom = min(max(r3, 0), 60) / 60 * 100               # reserv när historiken är kort

    # Trendkvalitet: rätt ordning på glidande medelvärden och stigande långtidstrend
    trend = ((px > sma50) * 30 + (px > sma200) * 30 + (sma50 > sma200) * 20 + (sma200 > sma200_prev) * 20)

    volconf = min(volx, 2.5) / 2.5 * 100                   # volymbekräftelse

    # Överhettning: extrem uppgång senaste månaden och extremt RSI vänder oftare ned
    # Samma formel som backtestet (paritet 2026-11-05): månadsavdraget utan eget tak, RSI-avdraget fullt vid 100, summan högst 25.
    # Paritetstestet P4 visade att den gamla formeln (tak 15 vid +50 %, RSI fullt vid 95) gav identiskt resultat; vi följer den validerade.
    heat = 0.0
    if r1 > 25: heat += (r1 - 25) / 25 * 15
    if rs > 80: heat += (rs - 80) / 20 * 10
    heat = min(heat, 25.0)

    # Vikter efter backtest 2026-10-16 (1 481 aktier, 10 år): mom 80 / trend 20 gav 16,00 %
    # mot 15,56 % för 65/35 och 13,73 % när volymbekräftelsen vägdes in med 15 %.
    # Volymbekräftelsen är borttagen ur poängen men sparas och visas i appen.
    tech = max(0.0, min(100.0, mom * .80 + trend * .20 - heat))

    # Fundamenta: tillväxt + kvalitet (marginal och avkastning på eget kapital)
    roe = info.get("returnOnEquity")
    # Nyckeltalen sparas och visas på aktiesidan men styr ingenting.
    score = tech
    # Modell 2.0 (2026-11-05): Clenow-måttet ersätter 12-1 i momentumpoängen, samma tak 150, samma trend och överhettning.
    mom2 = min(max(cl_, 0), MOM_CAP) / MOM_CAP * 100 if cl_ is not None else mom
    score2 = max(0.0, min(100.0, mom2 * .80 + trend * .20 - heat))

    # Likviditetsgolv (paritet med backtestet, 2026-11-05): backtestet ger ingen poäng alls under LIGHT_MIN_DV i
    # handelsvalutan (minturnover=3e6 i backtest.py), och har aldrig fått äga en sådan aktie. Appen gjorde tidigare
    # bara ett avdrag på 20 poäng under 150 000 USD, vilket lät den föreslå aktier backtestet aldrig prövat.
    # Nu: poäng 0 under golvet → aktien rankas inte som köpkandidat. Hållregeln (§ 6) påverkas inte; den läser m121 och a200.
    liq = not (adv_loc is not None and adv_loc < LIGHT_MIN_DV)          # sparas som "liqok" i posten
    if not liq: score = score2 = 0.0
    # Trendfilter (SPEC § 3, paritet med backtestet 2026-12-16, 3.0 steg 0): bara aktier över SMA200 rankas som köpkandidater.
    # Backtestet ger ingen poäng alls under SMA200 (trendfilter=True → sc.where(close > s200)); skannern gav tidigare poäng
    # även under SMA200 (608 aktier 16 dec, högst plats 107). Hållregeln (§ 6) påverkas inte; den läser m121 och a200.
    if not (sma200 == sma200 and px > sma200): score2 = 0.0
    score = round(max(0.0, min(100.0, float(score))), 1); score2 = round(max(0.0, min(100.0, float(score2))), 1)

    hit = bool(chg >= 5 or (us and px - pc >= 3) or pre_vol >= 50_000)
    c1 = bool(px > float(prev["High"])); c2 = bool(pc > sma200_prev) if sma200_prev == sma200_prev else None
    c3 = bool(px > pre_high) if pre_high is not None else None
    c4 = bool(px > opn) if opn is not None else None
    c5 = bool(pre_vol >= 50_000) if (us and intr) else None
    dtl = [c1, c2, c3, c4, c5]

    # --- tekniska larm ---
    al = []
    if pc < sma50_prev <= px: al.append({"k": "sma50", "t": "Bröt upp genom SMA50"})
    elif pc > sma50_prev >= px: al.append({"k": "sma50", "t": "Bröt ner genom SMA50"})
    if rs < 30: al.append({"k": "rsi", "t": f"RSI översåld ({rs:.0f})"})
    elif rs > 70: al.append({"k": "rsi", "t": f"RSI överköpt ({rs:.0f})"})
    seg = c.iloc[-126:]; hi, lo = float(seg.max()), float(seg.min()); rng = (hi - lo) or 1
    for r in (0.236, 0.382, 0.5, 0.618, 0.786):
        lvl = hi - rng * r
        if lvl and abs(px / lvl - 1) <= 0.012:
            al.append({"k": "fib", "t": f"Pris vid Fibonacci {r * 100:.1f}%".replace(".0%", "%")}); break

    dte = sum(1 for x in dtl if x is not None); dtn = sum(1 for x in dtl if x is True)
    atrp = atr / px * 100 if px else 0
    dts = round(max(0, min(max(chg, 0), 10) / 10 * 35 + min(math.log10((pre_vol or 0) + 1) / 6, 1) * 25 + min(volx, 4) / 4 * 20
                  + min(atrp, 6) / 6 * 10 + (10 if nf else 0) + (5 if sent > 0 else -5 if sent < 0 else 0)), 1)
    m = mk0
    return {"t": t, "d": t.replace(".ST", ""), "n": info.get("shortName") or info.get("longName") or NAMES.get(t) or NAMES.get(t.replace(".IL", ".L")) or t,
            "m": [m["k"]], "cur": m["cur"], "ccy": m["ccy"],
            "px": round(px, 2), "chg": round(chg, 2), "sc": score, "rsi": round(rs), "r1m": num(r1), "r3m": num(r3), "r6m": num(r6), "m121": num(m121), "vol": num(vol), "obv": num(obvs), "athg": num(ath_gap), "athc": num(ath_chg), "ltop": ltops, "sr": sr, "fz": fz, "strc": strc, "adv": (round(adv) if adv else None), "liqok": liq, "sc2": score2, "cl": (round(cl_, 1) if cl_ is not None else None), "tq": round(trend), "heat": round(heat, 1), "d200": num((px / sma200 - 1) * 100, 1) if sma200 else None,   # förklaring per rad (2026-11-16)
            "vx": num(volx), "a50": bool(px > sma50), "a200": bool(px > sma200), "macd": 1 if ema12 > ema26 else -1,
            "pe": num(pe), "pb": num(pb, 2), "eg": num(eg, 0), "rg": num(rg, 0), "pm": num(pm, 0), "dy": num(dy),
            "roe": num((roe or 0) * 100, 0) if roe is not None else None,
            # Blankning (2026-11-02): andel av float enligt Yahoo, i procent. Bara information – styr inget.
            "shp": (num(float(info.get("shortPercentOfFloat")) * 100, 1) if info.get("shortPercentOfFloat") not in (None, "") else None),
            "shs": ("Yahoo" if info.get("shortPercentOfFloat") not in (None, "") else None),
            
            "hi": round(float(max(closes[-252:])), 2), "lo": round(float(min(closes[-252:])), 2),

            "al": al, "dt": dtl, "dok": all(x is True for x in dtl), "hit": hit, "sent": sent,
            "sp": [round(x, 2) for x in closes[-45:]],
            "ab": short_about(info.get("longBusinessSummary")), "sec": info.get("sector"), "ind": info.get("industry"), "ct": info.get("country"),
            "abx": bool(info.get("longBusinessSummary")), "ed": (ed_an or (earn_date(info) if info else None)), "er": er, "r3ly": r3ly, "qavg": qavg, "lt3": lt3,
            "emp": info.get("fullTimeEmployees"), "mc": info.get("marketCap"),
            "inf": bool(info), "sh": bool(len(d) < 201), "nb": int(len(d)), "lt": str(d.index[-1].date()), "bo": bo, "stag": stag, "rng": num(rng20), "atr": round(atr, 2), "pdh": round(pdh, 2), "pdl": round(pdl, 2), "pdc": round(pc, 2),
            "pmv": int(pre_vol or 0), "pmh": round(pre_high, 2) if pre_high else None, "nf": bool(nf), "dts": dts, "dtn": dtn, "dte": dte}

# ----------------------------------------------------------------------------------
# HORISONT, MAGIC FORMULA, RANKNING
# ----------------------------------------------------------------------------------
def horizon(s):
    r1, r3, r6 = s["r1m"] or 0, s["r3m"] or 0, s["r6m"] or 0
    eg, rg = s["eg"] or 0, s["rg"] or 0
    if s["sc"] >= 60 and r1 > 5 and s["a50"] and s["macd"] > 0 and r3 > 10:
        return "1-3", "Starkt kortsiktigt momentum: stark 1–3 mån-avkastning, över SMA50 och MACD uppåt."
    if s["a200"] and s["a50"] and r3 > 0 and r6 > 0 and s["sc"] >= 45:
        return "3-6", "Etablerad uppåttrend över SMA50 och SMA200 med positiv 3–6 mån-avkastning."
    if s["a200"] and eg > 10 and rg > 5:
        return "6-12", "Trenden håller och vinst/omsättning växer – case som byggs över 6–12 mån."
    if s["a200"] and r6 > 0:
        return "12-24", "Långsiktig trend intakt över SMA200 med positiv halvårsavkastning."
    return "none", "Ingen tydlig trend just nu – avvakta."

MOM_CAP = 150   # 12-1 i procent som ger full momentumpoäng (var 80; backtest --tie 2026-11-04). Samma tak för Clenow-måttet (2.0).
CLENOW_N = 120  # fönster i handelsdagar för Clenow lutning × R² (SPEC 2.0 § 3; backtest --smooth2 #76/#79 2026-11-05: 90–180 vann, 120 = mitten)

STALE_DAYS = 7   # kalenderdagar utan ny stängning innan en aktie slutar rankas (2026-11-23)

def finalize(recs, markets):
    keys = [m["k"] for m in markets]
    groups = {}
    for m in markets:
        if m.get("reg"): groups.setdefault(m["reg"], set()).add(m["k"])
    def member(k, r): return (k == "ALL" and any(x != "CRYPTO" for x in r["m"])) or k in r["m"] or (k in groups and bool(groups[k] & set(r["m"])))
    # 2026-11-23: aktier utan ny stängning på mer än STALE_DAYS kalenderdagar jämfört med senaste stängningen på samma börs
    # (avnoterade, uppköpta, handelsstopp) får poäng 0 och rankas inte. Backtestet kan inte köpa en aktie som saknar kurs (SPEC § 16/§ 18);
    # utan detta rankades t.ex. BLFS som nr 9 med en kurs från 7 oktober och demoportföljens köporder kunde aldrig utföras.
    import datetime as _dt
    _suf = lambda t: t.rsplit(".", 1)[1] if "." in t else ""
    _last = {}
    for t, r in recs.items():
        if r.get("lt"): _last[_suf(t)] = max(_last.get(_suf(t), ""), r["lt"])
    for t, r in recs.items():
        lt, ref = r.get("lt"), _last.get(_suf(t))
        if lt and ref and (_dt.date.fromisoformat(ref) - _dt.date.fromisoformat(lt)).days > STALE_DAYS:
            r["stale"] = True; r["sc2"] = 0.0; r["sc"] = 0
    for t, r in recs.items():
        r["h"], r["hr"] = horizon(r)
        if r.get("stale"): r["hr"] = f"Ingen ny stängning sedan {r['lt']} – avnoterad, uppköpt eller handelsstopp? Rankas inte."
        if r.get("sh"): r["hr"] += f" Kort kurshistorik ({r['nb']} handelsdagar) – SMA200 saknas."
    rank = {}
    for k in keys + list(groups) + ["ALL"]:
        members = [t for t, r in recs.items() if member(k, r)]
        if not members: continue
        # Lika poäng avgörs av högre 12-1 (backtest --tie 2026-11-04) – inte av skanningsordningen.
        # Modell 2.0 (2026-11-05): listorna sorteras på sc2 med Clenow-värdet som avgörare, samma ordning som appens förslagsmotor.
        _sc = lambda r: r.get("sc2") if isinstance(r.get("sc2"), (int, float)) else r["sc"]
        _tie = lambda r: r.get("cl") if isinstance(r.get("cl"), (int, float)) else (r.get("m121") if isinstance(r.get("m121"), (int, float)) else -1e9)
        by_sc = sorted(members, key=lambda t: (-_sc(recs[t]), -_tie(recs[t])))
        mom = by_sc[:25]          # poängordning, 12-1 bryter lika – samma ordning som fliken Alla
        rank[k] = {"mom": mom, "all": by_sc}
    dt_quality(recs)
    rank["DT"] = rank_dt(recs)
    return rank

def dt_quality(recs, today=None):
    """Sammanvägt daghandelsmått 0–100 (2026-11-24, information – styr inget). Ersätter dts som ordning för daghandeln.
    Relativ volym 35 · katalysator 20 (rapport i dag/i går 20, nyhet 10) · egen rörelse 20 (dagens rörelse minus börsens median, 0–6 pe)
    · rörlighet 15 (ATR i % av kursen, 1,5–4 %) · likviditet 10 (20-dagars omsättning, 3 M–300 M i handelsvalutan, log)."""
    today = today or dt.date.today().isoformat()
    yday = (dt.date.fromisoformat(today) - dt.timedelta(days=4)).isoformat()   # "i går" = senaste handelsdagen, max fyra dagar bakåt
    suf = lambda t: t.rsplit(".", 1)[1] if "." in t else ""
    grp = {}
    for t, r in recs.items():
        if isinstance(r.get("chg"), (int, float)): grp.setdefault(suf(t), []).append(r["chg"])
    med = {k: sorted(v)[len(v) // 2] for k, v in grp.items() if v}
    for t, r in recs.items():
        try:
            px = r.get("px") or 0
            rv = min(max(float(r.get("vx") or 0), 0), 5) / 5 * 35
            ed, eds = an_dates(t)
            rep_ = (ed == today) or any(yday <= x < today for x in (eds or []))
            cat = 20 if rep_ else (10 if r.get("nf") else 0)
            own = min(max((r.get("chg") or 0) - med.get(suf(t), 0), 0), 6) / 6 * 20
            atrp = (r.get("atr") or 0) / px * 100 if px else 0
            mob = min(max((atrp - 1.5) / 2.5, 0), 1) * 15
            adv = r.get("adv") or 0
            liq = min(max(math.log10(adv / 3e6) / 2, 0), 1) * 10 if adv > 0 else 0
            r["dtq"] = round(rv + cat + own + mob + liq, 1)
            r["dtqc"] = [round(rv, 1), cat, round(own, 1), round(mob, 1), round(liq, 1)]
        except Exception:
            r["dtq"] = r.get("dts") or 0
    return recs

def rank_dt(recs, ids=None):
    ids = list(ids if ids is not None else recs)
    ids = [t for t in ids if not is_crypto(t)]
    key = lambda t: (-(recs[t].get("dtq") if recs[t].get("dtq") is not None else recs[t]["dts"]), -recs[t]["dts"])   # 2026-11-24: sammanvägt mått först
    cand = sorted([t for t in ids if recs[t]["dok"]], key=key)[:300]
    def near_ok(r):
        miss = r["dte"] - r["dtn"]
        return (not r["dok"]) and ((miss == 0 and 3 <= r["dte"] < 5) or (miss == 1 and r["dte"] == 5))
    near = sorted([t for t in ids if near_ok(recs[t])], key=key)[:300]
    return {"cand": cand, "near": near}

def clean(o):
    if isinstance(o, dict): return {k: clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)): return [clean(v) for v in o]
    if isinstance(o, float): return None if (math.isnan(o) or math.isinf(o)) else o
    if hasattr(o, "item"):
        try: return clean(o.item())
        except Exception: return None
    return o

# ----------------------------------------------------------------------------------
# DAGHANDEL: intradag, VWAP, entry/stop/mål och köp/sälj-flaggor
# ----------------------------------------------------------------------------------
def make_dtx(t, df, rec):
    """Bygger underlag för daghandelsdiagrammet. Regler (vedertagna): trigger = över PM-high och gårdagens high,
    stop under närmaste struktur (VWAP/PM-high/gårdagens high/öppning/svinglow) minus 0,25×ATR(5 min), begränsad till
    0,6×daglig ATR, +25 % bredare vid nyhetskatalysator; mål 1R och 2R."""
    try:
        tz, open_m = session(t)
        df = df.dropna(subset=["Close"])
        if df.empty: return None
        idx = df.index
        idx = idx.tz_localize("UTC") if idx.tz is None else idx
        df = df.copy(); df.index = idx.tz_convert(tz)
        day = df.index[-1].date(); td = df[df.index.date == day]
        if len(td) < 3: return None
        mins = list(td.index.hour * 60 + td.index.minute)
        o, h, l, c, v = (td[k].astype(float).tolist() for k in ("Open", "High", "Low", "Close", "Volume"))
        n = len(c)
        cum_v = pd.Series(v).cumsum(); cum_tp = (pd.Series([(h[i] + l[i] + c[i]) / 3 * v[i] for i in range(n)])).cumsum()
        vwap = [float(cum_tp[i] / cum_v[i]) if cum_v[i] > 0 else c[i] for i in range(n)]
        cs = pd.Series(c); ema9 = cs.ewm(span=9).mean().tolist(); rs5 = [None] * n
        try:
            d_ = cs.diff(); u_ = d_.clip(lower=0).rolling(14).mean(); lo_ = (-d_.clip(upper=0)).rolling(14).mean()
            rs5 = (100 - 100 / (1 + u_ / lo_.replace(0, float("nan")))).tolist()
        except Exception: pass
        pm_i = [i for i in range(n) if mins[i] < open_m]
        pm_h = max(h[i] for i in pm_i) if pm_i else None; pm_l = min(l[i] for i in pm_i) if pm_i else None
        pm_v = int(sum(v[i] for i in pm_i)) if pm_i else 0
        fr = next((i for i in range(n) if mins[i] >= open_m), None)
        open_px = o[fr] if fr is not None else None
        pdh, pdl, pdc = rec["pdh"], rec["pdl"], rec["pdc"]; atr_d = rec.get("atr") or c[-1] * 0.02
        trs = [max(h[i] - l[i], abs(h[i] - c[i - 1]), abs(l[i] - c[i - 1])) for i in range(1, n)]
        atr5 = float(sum(trs[-14:]) / len(trs[-14:])) if trs else c[-1] * 0.003
        trig = max(x for x in (pm_h, pdh) if x)
        last = c[-1]

        def levels(i, entry):
            """Entry/stop/mål utifrån vad som var känt vid stapel i."""
            sup = {"VWAP": vwap[i], "PM-high": pm_h, "gårdagens high": pdh,
                   "dagens öppning": open_px if (fr is not None and i >= fr) else None, "senaste svinglow": min(l[max(0, i - 5):i + 1])}
            below = {k: x for k, x in sup.items() if x and x < entry * 0.998}
            name, struct = max(below.items(), key=lambda kv: kv[1]) if below else ("ATR", entry - 0.5 * atr_d)
            risk = entry - (struct - 0.25 * atr5)
            why = f"Stop under {name} ({struct:.2f}) minus 0,25×ATR(5 min)."
            mx, mn = 0.6 * atr_d, 0.15 * atr_d
            if risk > mx: risk = mx; why = f"Närmaste struktur ({name}) ligger för långt bort – stop begränsad till 0,6× daglig ATR ({atr_d:.2f})."
            if risk < mn: risk = mn; why += " Breddad till minst 0,15× daglig ATR för att undvika brus."
            if rec.get("nf"): risk *= 1.25; why += " +25 % bredare stop p.g.a. nyhetskatalysator senaste dygnet."
            risk = max(risk, 0.01)
            return {"entry": round(entry, 2), "stop": round(entry - risk, 2), "t1": round(entry + risk, 2), "t2": round(entry + 2 * risk, 2), "risk": risk, "why": why}

        pl = levels(n - 1, round(trig * 1.001, 2) if last <= trig * 1.002 else last)
        entry, stop, t1, t2, risk, why = pl["entry"], pl["stop"], pl["t1"], pl["t2"], pl["risk"], pl["why"]

        flags, tr_, cool = [], None, 0
        for i in range(max(fr or 0, 3), n):
            av = sum(v[max(0, i - 10):i]) / max(1, len(v[max(0, i - 10):i]))
            if tr_ is None:
                if cool > 0: cool -= 1; continue
                if c[i] > trig and v[i] >= 1.2 * av and c[i] > vwap[i]:
                    tr_ = levels(i, c[i]); flags.append({"i": i, "k": "BUY", "t": f"Breakout över {trig:.2f} på volym"})
                elif l[i - 1] <= vwap[i - 1] * 1.001 and c[i] > o[i] and c[i] > vwap[i] and ema9[i] > vwap[i] and c[i] > (pm_h or 0) * 0.995:
                    tr_ = levels(i, c[i]); flags.append({"i": i, "k": "BUY", "t": "Återtest av VWAP"})
            else:
                body = abs(c[i] - o[i]) or 0.001; wick = h[i] - max(c[i], o[i]); why_s = None
                if c[i] <= tr_["stop"]: why_s = "Stop loss nådd"
                elif c[i] >= tr_["t2"]: why_s = "Mål 2 nått"
                elif c[i] < vwap[i] and c[i - 1] < vwap[i - 1]: why_s = "Två stängningar under VWAP"
                elif rs5[i] is not None and rs5[i] == rs5[i] and rs5[i] > 80 and wick > 2 * body and c[i] < o[i]: why_s = "Överköpt + avvisning (lång överskugga)"
                if why_s: flags.append({"i": i, "k": "SELL", "t": why_s}); tr_ = None; cool = 3
            if len(flags) >= 8: break
        in_pos = tr_ is not None
        if in_pos: stop, t1, t2 = tr_["stop"], tr_["t1"], tr_["t2"]; entry = tr_["entry"]; why = tr_["why"]; risk = tr_["risk"]
        hhmm = lambda i: f"{mins[i] // 60:02d}:{mins[i] % 60:02d}"
        if flags and flags[-1]["i"] == n - 1 and flags[-1]["k"] == "BUY": st = {"k": "BUY", "t": f"KÖP-signal nu ({flags[-1]['t']}). Entry ≈ {last:.2f}, stop {stop:.2f}."}
        elif flags and flags[-1]["i"] == n - 1 and flags[-1]["k"] == "SELL": st = {"k": "SELL", "t": f"SÄLJ-signal nu ({flags[-1]['t']})."}
        elif in_pos: st = {"k": "HOLD", "t": f"Modellen är i position sedan {hhmm(flags[-1]['i'])}. Behåll tills stop {stop:.2f} eller mål {t1:.2f}/{t2:.2f}."}
        elif last <= trig: st = {"k": "WAIT", "t": f"Vänta – köp först vid break över {trig:.2f} (PM-high/gårdagens high) med ökad volym."}
        else: st = {"k": "WAIT", "t": f"Kursen ligger redan över {trig:.2f} – jaga inte. Vänta på återtest av VWAP eller {trig:.2f}."}
        notes = []
        gap = (last / pdc - 1) * 100
        notes.append(f"Gap/rörelse: {gap:+.1f}% mot gårdagens stängning ({pdc:.2f}).")
        notes.append(f"Pre-market: volym {pm_v:,}".replace(",", " ") + (f", high {pm_h:.2f}, low {pm_l:.2f}." if pm_i else " (ingen pre-market-data)."))
        notes.append(f"Gårdagens intervall: {pdl:.2f}–{pdh:.2f}. Dagens trigger = över {trig:.2f} (högsta av PM-high och gårdagens high).")
        notes.append(f"Kursen är {'över' if last > vwap[-1] else 'under'} VWAP ({vwap[-1]:.2f}); relativ volym i går {rec.get('vx')}× snitt.")
        notes.append(f"Daglig ATR ≈ {atr_d:.2f} ({atr_d / last * 100:.1f}% av kursen), ATR(5 min) ≈ {atr5:.2f}.")
        notes.append("Nyheter: " + ("katalysator senaste dygnet – räkna med högre volatilitet (stop breddad)." if rec.get("nf") else "ingen tydlig nyhetskatalysator senaste dygnet.")
                     + (" Nyhetsbilden är negativ – högre risk." if (rec.get("sent") or 0) < 0 else ""))
        return {"tz": tz, "open": open_m, "bars": [[int(td.index[i].timestamp()), round(o[i], 2), round(h[i], 2), round(l[i], 2), round(c[i], 2), int(v[i])] for i in range(n)],
                "vwap": [round(x, 2) for x in vwap], "pm": {"h": round(pm_h, 2) if pm_h else None, "l": round(pm_l, 2) if pm_l else None, "v": pm_v},
                "pd": {"h": pdh, "l": pdl, "c": pdc},
                "lv": {"trig": round(trig, 2), "entry": entry, "stop": stop, "t1": t1, "t2": t2, "risk": round(risk, 2), "atr": round(atr_d, 2), "atr5": round(atr5, 3)},
                "flags": flags, "st": st, "notes": notes, "stopWhy": why}
    except Exception as e:
        print("make_dtx misslyckades för", t, "–", e)
        return None

def dtx_targets(rk, recs):
    """Vilka aktier som får intradagsdiagram: topp 25 totalt + topp 8 per börs (så att börsfiltret i appen har diagram)."""
    top = list(rk["cand"][:25]); top += [t for t in rk["near"] if t not in top][:max(0, 25 - len(top))]
    by_m = {}
    for t in rk["cand"] + rk["near"]:
        for m in recs[t]["m"]: by_m.setdefault(m, []).append(t)
    for lst in by_m.values():
        top += [t for t in lst[:8] if t not in top]
    return top[:130]

LIVE_KEYS = ("px", "chg", "dt", "dok", "pmv", "pmh", "dts", "vx", "rsi", "a50", "a200", "macd", "bo", "pdh", "pdl", "pdc", "atr", "dtn", "dte", "hit", "dtq", "dtqc")

def live():
    """Snabb uppdatering (var 15:e minut under börstid): bara kandidater/toppaktier. Skriver daytrade.json."""
    base = json.load(open("data.json", encoding="utf-8")); recs = base["stocks"]
    pool = []
    for k, r in base["rank"].items():
        pool += (r["cand"] + r["near"]) if k == "DT" else r["mom"]
    pool = [t for t in dict.fromkeys(pool) if t in recs]
    # 2026-11-16: dagens 5-minutersstaplar även för egna innehav/bevakning (holdings.txt, markets_extra) och topp 20 i 2.0 –
    # appens 1D/1V-graf visar dem när de är färskare än skanningens (Finnhubs staplar är betalfunktion, EODHD:s intraday ingår inte i planen).
    extra = []
    try: extra += [l.split("#")[0].strip() for l in open("holdings.txt", encoding="utf-8") if l.split("#")[0].strip()]
    except Exception: pass
    try: extra += [t for m in json.load(open("markets_extra.json", encoding="utf-8")).get("markets", []) for t in m.get("tickers", [])]
    except Exception: pass
    # 2026-11-18: appens portföljinnehav (alla portföljer inkl. demo) – appen skriver live_watch.json när den startar live-jobbet
    extra += live_watch()[:150]
    extra += [t for t, _ in sorted(((t, r.get("sc2") or 0) for t, r in recs.items() if (r.get("sc2") or 0) > 0 and r.get("liqok", True)), key=lambda x: -x[1])[:20]]
    intra_pool = [t for t in dict.fromkeys(pool + extra) if t in recs]
    print(f"Live-uppdatering av {len(pool)} aktier, intradag för {len(intra_pool)}")
    daily = dl(pool, period="1y", interval="1d"); intra = dl(intra_pool, period="5d", interval="5m", prepost=True)
    mk_by = {m["k"]: m for m in base["markets"]}
    upd = {}
    for t in pool:
        if t not in daily: continue
        old = recs[t]
        try:
            stats = intraday_stats(intra[t]) if (is_us(t) and t in intra) else None
            new = build(t, daily[t], stats, {}, [], mk_by[old["m"][0]], sent=old.get("sent", 0), nf=old.get("nf", False))
            if new:
                upd[t] = {k: new[k] for k in LIVE_KEYS if k in new}
                for k in LIVE_KEYS:
                    if k in new: old[k] = new[k]
        except Exception as e:
            print("Hoppar över", t, "–", e)
    dt_quality(recs)
    for t in upd: upd[t]["dtq"], upd[t]["dtqc"] = recs[t].get("dtq"), recs[t].get("dtqc")
    rk = rank_dt(recs, list(upd))
    dtx = {}
    for t in dtx_targets(rk, recs):
        if t in intra:
            x = make_dtx(t, intra[t], recs[t])
            if x: dtx[t] = x
    # Fördröjda kurser för hela universumet, så att portföljsidan får färska kurser
    # utan Finnhub. ~2 000 aktier i batchar om 15 = ~140 anrop, under 15 s med spärren.
    quotes = {}
    if EODHD_KEY:
        quotes = eodhd_quotes(list(recs))
        print(f"EODHD-kurser: {len(quotes)} av {len(recs)} aktier")
    # dagens session som kompakta staplar: t = sekunder sedan epoch, p/o/hi/lo avrundade, v heltal
    intra_out = {}
    keep = [t for t in dict.fromkeys(extra + list(rk.get("cand", []))) if t in recs]   # innehav + bevakning + topp 20 + kandidater (~30–60); alla 490 gav 1,8 MB
    for t in keep:
        df = intra.get(t)
        if df is None or df.empty: continue
        try:
            tz, open_m = session(t)
            d = df.dropna(subset=["Close"]).copy()
            idx = d.index.tz_localize("UTC") if d.index.tz is None else d.index
            d.index = idx.tz_convert(tz)
            day = d.index[-1].date(); d = d[d.index.date == day]
            mins = d.index.hour * 60 + d.index.minute
            d = d[(mins >= open_m) & (mins < open_m + (390 if is_us(t) else 510))]     # ordinarie session (USA 6,5 h, Europa 8,5 h)
            if len(d) < 3: continue
            r_ = lambda k, nd=2: [round(float(x), nd) for x in d[k].astype(float)]
            intra_out[t] = {"t": [int(x.timestamp()) for x in d.index], "p": r_("Close"), "o": r_("Open"), "hi": r_("High"), "lo": r_("Low"),
                            "v": [int(x) for x in d["Volume"].fillna(0).astype(float)]}
        except Exception as e:
            print("  intradag hoppar över", t, "–", str(e)[:60])
    print(f"Intradag: {len(intra_out)} aktier")
    out = {"v": 2, "updated": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ"), "stocks": upd, "dt": rk, "dtx": dtx,
           "quotes": quotes, "quotes_src": "EODHD (fördröjd 15–20 min)" if quotes else None, "intra": intra_out}
    with open("daytrade.json", "w", encoding="utf-8") as f:
        json.dump(clean(out), f, ensure_ascii=False, separators=(",", ":"))
    print(f"Klart: {len(upd)} uppdaterade, {len(rk['cand'])} kandidater, {len(dtx)} diagram")

CCY_FLAG = {"SEK": "🇸🇪", "USD": "🇺🇸", "EUR": "🇪🇺", "DKK": "🇩🇰", "NOK": "🇳🇴", "GBP": "🇬🇧", "CHF": "🇨🇭", "CAD": "🇨🇦"}

def analyze_one(sym):
    """Fullständig analys av en enskild ticker (används vid uppslag). Returnerar (post, nyheter)."""
    try:
        d = dl([sym], period="1y", interval="1d").get(sym)
        if d is None or len(d) < 201: return None, []
        info = get_info(sym)
        news = merge_news(get_news(sym), benzinga_news(sym))
        if not news:
            try: news = google_news(re.sub(r"\b(Inc|Corp|Corporation|Ltd|plc|AB|ASA|SE|NV|AG|SA|Holdings?|Company)\b\.?", "", info.get("shortName") or sym).strip(" ,.") + " stock")
            except Exception: news = []
        cc = norm_ccy(info.get("currency")) or "USD"
        intr = None
        if is_us(sym):
            i5 = dl([sym], period="5d", interval="5m", prepost=True).get(sym)
            intr = intraday_stats(i5) if i5 is not None else None
        rec = build(sym, d, intr, info, news, {"k": "WATCH", "cur": CUR_SYM.get(cc, cc), "ccy": cc})
        if not rec: return None, news
        rec["m"] = ["WATCH"]
        rec["h"], rec["hr"] = horizon(rec); rec.pop("_ex", None); rec["prov"] = True
        return rec, news
    except Exception as e:
        print("Analys misslyckades för", sym, "–", e)
        return None, []

def lookup(q):
    """Slår upp en aktie (namn eller ticker) hos Yahoo och sparar lookup.json."""
    q = q.strip(); syms = []
    qs = [q]
    mm = re.fullmatch(r"([A-Za-z0-9.]{1,10})-USDT?", q, re.I)
    if mm: qs.append(mm.group(1))                       # "NBIS-USD" -> sök även aktien NBIS
    for qq in qs:
        try:
            for r in (yf.Search(qq, max_results=20, news_count=0).quotes or []):
                if r.get("quoteType") in ("EQUITY", "ETF") and r.get("symbol"): syms.append(r)
        except Exception as e:
            print("Yahoo-sökning misslyckades:", e)
    # 2026-11-11: "Plejd" gav bara tyska andrahandsnoteringar (3CA.F …) – Yahoo-sökningen tar inte med PLEJD.ST.
    # Därför prövas alltid namnet som ticker på hemmabörserna, och hemmanoteringar sorteras före andrahandsnoteringar.
    SECOND = (".F", ".SG", ".MU", ".DU", ".BE", ".HM", ".HA", ".DE") if not q.upper().endswith(".DE") else ()
    base = re.sub(r"[^A-Za-z0-9\-]", "", q).upper()
    if base and "." not in q and not mm:
        have = {x["symbol"] for x in syms}
        for suf in (".ST", ".CO", ".OL", ".HE", ""):
            cand = base + suf
            if cand in have: continue
            try:
                inf = get_info(cand, tries=1)
                if inf and (inf.get("longName") or inf.get("shortName")):
                    syms.append({"symbol": cand, "longname": inf.get("longName"), "shortname": inf.get("shortName"),
                                 "quoteType": inf.get("quoteType") or "EQUITY", "exchDisp": inf.get("fullExchangeName") or inf.get("exchange")})
            except Exception: pass
    if not syms:
        for qq in qs:
            if re.fullmatch(r"[A-Za-z0-9.\-]{1,15}", qq): syms.append({"symbol": qq.upper()})
    syms = list({x["symbol"]: x for x in syms}.values())
    def rank(x):
        sym = x["symbol"]
        if any(sym.endswith(sf) for sf in SECOND): return 2
        if sym.startswith(base) and base: return 0
        return 1
    syms.sort(key=rank)
    items = []
    for r in syms[:6]:
        sym = r["symbol"]; info = get_info(sym)
        if not info: continue
        items.append({"t": sym, "n": r.get("longname") or r.get("shortname") or info.get("longName") or info.get("shortName") or sym,
                      "exch": r.get("exchDisp") or info.get("fullExchangeName") or info.get("exchange"), "type": r.get("quoteType") or info.get("quoteType"),
                      "ccy": info.get("currency"), "px": info.get("currentPrice") or info.get("regularMarketPrice"),
                      "chg": info.get("regularMarketChangePercent"), "pe": info.get("trailingPE"), "mcap": info.get("marketCap"),
                      "sector": info.get("sector"), "flag": CCY_FLAG.get(info.get("currency"), "🌐")})
        if len(items) <= 3:
            rec, nw = analyze_one(sym)
            items[-1]["rec"] = rec; items[-1]["news"] = nw
    with open("lookup.json", "w", encoding="utf-8") as f:
        json.dump(clean({"q": q, "ts": int(time.time()), "items": items}), f, ensure_ascii=False)
    print(f"Slog upp '{q}': {len(items)} träffar")

def probe(tickers):
    """Diagnos (2026-11-11): vad EODHD och Yahoo säger om varje ticker – senaste datum, och EODHD:s sökförslag när serien är tom."""
    for t in [x.strip() for x in tickers.split(",") if x.strip()]:
        print(f"\n=== {t}  (EODHD-symbol {eodhd_symbol(t)})")
        try:
            j = eodhd_get(f"eod/{eodhd_symbol(t)}", **{"from": (dt.date.today() - dt.timedelta(days=60)).isoformat(), "period": "d"})
            print(f"  EODHD eod 60 d: {len(j) if j else 0} rader" + (f", senaste {j[-1]['date']} close {j[-1]['close']}" if j else ""))
        except Exception as e: print("  EODHD eod fel:", str(e)[:80])
        try:
            name = (NAMES.get(t) or NAMES.get(t.replace(".IL", ".L")) or t.split(".")[0])
            j = eodhd_get(f"search/{name}", limit=8) or []
            print(f"  EODHD sök '{name}': " + "; ".join(f"{r.get('Code')}.{r.get('Exchange')} {r.get('Name')} ({r.get('Currency')}, {r.get('Type')})" for r in j[:8]))
        except Exception as e: print("  EODHD sök fel:", str(e)[:80])
        try:
            h = yf.Ticker(t).history(period="1mo")
            print(f"  Yahoo 1 mån: {len(h)} rader" + (f", senaste {h.index[-1].date()} close {float(h['Close'].iloc[-1]):.2f}" if len(h) else ""))
        except Exception as e: print("  Yahoo fel:", str(e)[:80])
        # intradag (2026-11-16): EODHD:s intraday-API (ingår i vissa planer) och Yahoo 5 min
        try:
            now = int(time.time())
            j = eodhd_get(f"intraday/{eodhd_symbol(t)}", interval="5m", **{"from": now - 3 * 86400, "to": now})
            print(f"  EODHD intraday 5m: {len(j) if j else 0} rader" + (f", senaste {j[-1].get('datetime')} close {j[-1].get('close')}" if j else ""))
        except Exception as e: print("  EODHD intraday fel:", str(e)[:100])
        try:
            h = yf.download(t, period="2d", interval="5m", prepost=True, progress=False, auto_adjust=True)
            print(f"  Yahoo 5m: {len(h)} rader" + (f", senaste {h.index[-1]}" if len(h) else ""))
        except Exception as e: print("  Yahoo 5m fel:", str(e)[:80])

def read_extra_markets():
    try:
        return json.load(open("markets_extra.json", encoding="utf-8")).get("markets", [])
    except Exception:
        return []

# ----------------------------------------------------------------------------------
# KURSHISTORIK FÖR GRAFEN (en liten fil per aktie, publiceras på grenen "hist")
# ----------------------------------------------------------------------------------
def hist_name(t): return re.sub(r"[^A-Za-z0-9._=-]", "_", t)

def _series(idx, vals):
    return {"t": [int(i.timestamp()) for i in idx], "p": [round(float(v), 2) for v in vals]}

def _ohlcv(df):
    """Serie med stängning plus öppning/högsta/lägsta/volym – ljusstakar och volym i 1D/1V-grafen."""
    o = _series(df.index, df["Close"])
    try:
        has = all(c in df.columns for c in ("Open", "High", "Low"))
        if has:
            o["o"]  = [round(float(x), 2) if x == x else None for x in df["Open"]]
            o["hi"] = [round(float(x), 2) if x == x else None for x in df["High"]]
            o["lo"] = [round(float(x), 2) if x == x else None for x in df["Low"]]
        if "Volume" in df.columns:
            o["v"] = [int(x) if x == x else 0 for x in df["Volume"]]
    except Exception:
        pass
    return o

def write_hist(recs, daily, intra_a, intra_b):
    """1D/1V från intradata, 1M–2Å från daglig stängning (2 år), 5Å veckovis."""
    os.makedirs("hist/h", exist_ok=True); n = 0
    for t in recs:
        d = daily.get(t)
        if d is None or "Close" not in d: continue
        try:
            c = d["Close"].dropna()
            h = {"u": int(time.time()), "2y": _series(c.index[-504:], c.iloc[-504:])}
            # OHLC och volym för helsidesgrafen (ljusstakar och volymstaplar), 2 år
            try:
                seg = d.loc[c.index[-504:]]
                h["o"] = [round(float(x), 2) for x in seg["Open"]]
                h["hi"] = [round(float(x), 2) for x in seg["High"]]
                h["lo"] = [round(float(x), 2) for x in seg["Low"]]
                h["v"] = [int(x) if x == x else 0 for x in seg["Volume"]]
            except Exception:
                pass
            wk = c.resample("W").last().dropna()
            h["5y"] = _series(wk.index[-262:], wk.iloc[-262:])
            idf = intra_a.get(t) if t in intra_a else intra_b.get(t)
            if idf is not None and len(idf):
                # Hela OHLCV-ramen behålls så att dagsgrafen kan rita ljusstakar och volym (sedan 2026-11-02)
                df = idf.dropna(subset=["Close"]).copy()
                ix = df.index
                ix = ix.tz_localize("UTC") if ix.tz is None else ix
                tz, _ = session(t)
                df.index = ix.tz_convert(tz)
                if is_us(t):
                    mins = df.index.hour * 60 + df.index.minute
                    df = df[(mins >= 570) & (mins < 960)]
                if len(df):
                    days = sorted(set(df.index.date)); keep = set(days[-5:])
                    last = df[[x.date() == days[-1] for x in df.index]]
                    # Skanningen 14:15 UTC tas minuter efter USA-öppningen: dagens session har då 1–2 staplar och grafen blev "Graf saknas"
                    # (2026-11-18). Färre än sex staplar (30 min) → behåll föregående hela session som 1D; live-jobbet fyller på dagens.
                    if len(last) < 6 and len(days) > 1:
                        last = df[[x.date() == days[-2] for x in df.index]]
                    h["1d"] = _ohlcv(last)
                    w5 = df[[x.date() in keep for x in df.index]].resample("30min").agg(
                        {"Open": "first", "High": "max", "Low": "min", "Close": "last", "Volume": "sum"}).dropna(subset=["Close"])
                    h["1w"] = _ohlcv(w5)
            with open(f"hist/h/{hist_name(t)}.json", "w", encoding="utf-8") as f:
                json.dump(h, f, separators=(",", ":"))
            n += 1
        except Exception as e:
            print("hist misslyckades för", t, "–", e)
    print(f"  kurshistorik skriven för {n} aktier")

# ----------------------------------------------------------------------------------
def main():
    t0 = time.time()
    uni = {}                                    # ticker -> marknad(er)
    for m in MARKETS:
        for t in get_tickers(m): uni.setdefault(t, []).append(m["k"])
    markets_used = list(MARKETS)
    for e in read_extra_markets():                       # börser/aktier tillagda via appen (markets_extra.json)
        k = e.get("k"); base = PRESETS.get(k, {})
        tickers = e.get("tickers") or base.get("tickers") or []
        if callable(tickers): tickers = tickers()
        if not k or not tickers: continue
        if k not in {m["k"] for m in markets_used}:
            markets_used.append({"k": k, "n": e.get("n") or base.get("n", k), "flag": e.get("flag") or base.get("flag", "🌐"),
                                 "cur": e["cur"] if e.get("cur") is not None else base.get("cur", ""), "ccy": e.get("ccy") or base.get("ccy", "USD"),
                                 "reg": e.get("reg") or base.get("reg"), "mixed": bool(e.get("mixed")), "light": bool(base.get("light")), "source": []})
        for t in tickers:
            if k not in uni.setdefault(t, []): uni[t].append(k)
    # Universumet definieras av börslistorna. holdings.txt lägger till enskilda aktier som
    # inte fångas av något index (t.ex. TSM och Samsungs GDS, som är utländska bolag och
    # därför saknas i S&P 500 respektive FTSE). De analyseras och rankas EXAKT som alla
    # andra aktier – de får varken bonus eller avdrag för att de står i filen.
    owned = []
    try:
        owned = [l.split("#")[0].strip() for l in open("holdings.txt", encoding="utf-8")]
        owned = [t for t in owned if t and t not in uni]
    except OSError:
        pass
    if owned:
        print(f"Aktier från holdings.txt (rankas som alla andra): {len(owned)} st")
    extra = owned
    if extra:
        markets_used.append({"k": "EXTRA", "n": "Egna tickers", "flag": "⭐", "cur": "$", "ccy": "USD", "hidden": True, "mixed": True, "source": extra})
        for t in extra: uni[t] = ["OWNED"]   # bara en etikett för var de kom ifrån, ingen särbehandling
    # 2026-11-05: samma bolag från två listor med och utan aktieklass slås ihop (ADDT.ST → ADDT-B.ST)
    for raw, cls in collapse_share_classes(list(uni)).items():
        for k in uni.pop(raw, []):
            if k not in uni.setdefault(cls, []): uni[cls].append(k)
    tickers = list(uni)
    print(f"Universum: {len(tickers)} aktier i {len(markets_used)} marknader")

    mk_by = {m["k"]: m for m in markets_used}
    # holdings.txt-aktierna tillhör ingen börslista. De behöver ändå en marknadspost,
    # annars kastas de när kursdata ska tolkas (valuta, flagga, tidszon).
    mk_by["OWNED"] = {"k": "OWNED", "n": "Övriga innehav", "flag": "🏳", "cur": "$", "ccy": "USD", "reg": None}
    light_keys = {m["k"] for m in markets_used if m.get("light")}
    light_only = {t for t in tickers if uni[t] and all(k in light_keys for k in uni[t])}
    core = [t for t in tickers if t not in light_only]
    if EODHD_KEY:
        print(f"Datakälla kurser/nyckeltal: EODHD (nyckel hittad, {len(EODHD_KEY)} tecken), Yahoo som reserv")
        load_names()
    elif "EODHD_KEY" in os.environ:
        print("Datakälla kurser/nyckeltal: Yahoo – EODHD_KEY skickas in av arbetsflödet men är TOM. "
              "Hemligheten saknas eller är felstavad under Settings → Secrets → Actions (måste heta exakt EODHD_KEY).")
    else:
        print("Datakälla kurser/nyckeltal: Yahoo – EODHD_KEY finns inte i miljön alls. "
              "scan.yml på GitHub saknar raden 'EODHD_KEY: ${{ secrets.EODHD_KEY }}' under env.")
    print("Hämtar kurshistorik (5 år)…");   daily = dl(core, period="5y", interval="1d")
    selected, light_stats = set(), {}
    if light_only:
        print(f"Lätt läge: skannar kurser för {len(light_only)} aktier på hela börser…")
        ld = dl(sorted(light_only), period="1y", interval="1d")
        selected, light_stats = select_light(light_only, ld, uni, mk_by)
        print(f"  {len(selected)} aktier valda för full analys {light_stats}")
        daily.update(dl(sorted(selected), period="5y", interval="1d"))
    # Mät bortfallet: hur mycket av universumet som faktiskt kom ned, och om det är
    # samma aktier som förra körningen. Bortfallet har varierat 1 190–1 950 av 2 317.
    COV = coverage_report(core if not light_only else sorted(set(core) | set(selected)), list(daily))
    if EODHD_KEY:
        print(f"   EODHD: {EODHD_STAT['ok']} lyckade, {EODHD_STAT['miss']} tomma, {EODHD_STAT['err']} fel, "
              f"{EODHD_STAT['fallback']} hämtades från Yahoo i stället")
        if EODHD_STAT.get("errs"):
            from collections import Counter
            top = Counter(EODHD_STAT["errs"]).most_common(3)
            print("   EODHD vanligaste fel: " + "; ".join(f"{n}× {m}" for m, n in top))
    if DL_DIAG["chunk_fail"]:
        from collections import Counter
        why = Counter(DL_DIAG["chunk_err"].get(t, "okänt") for t in DL_DIAG["chunk_fail"])
        print(f"   Orsaker till bortfall: {dict(list(why.most_common(4)))}")

    deep = [t for t in tickers if t in selected or t not in light_only]
    us = [t for t in deep if is_us(t) and t in daily]
    print("Hämtar pre-market/intradag…"); intra = dl(us, period="5d", interval="5m", prepost=True)
    # Förurval på ren teknik: 12-1-momentum och trend. Nyckeltal hämtas bara för dessa,
    # eftersom Yahoo börjar neka anrop långt före 1600 aktier (942 saknade info i förra körningen).
    cand = [t for t in deep if t in daily]
    INFO_CAP = 850
    if len(cand) > INFO_CAP:
        def pre(t):
            try:
                c = daily[t]["Close"].dropna()
                if len(c) < 260: return -9e9
                m = (float(c.iloc[-22]) / float(c.iloc[-253]) - 1) * 100
                s50 = float(c.iloc[-50:].mean()); s200 = float(c.iloc[-200:].mean())
                return m + (10 if float(c.iloc[-1]) > s200 else -10) + (5 if s50 > s200 else -5)
            except Exception:
                return -9e9
        # Aktier som redan har cachad bolagsinfo behöver inte hämtas igen – prioritera de
        # som saknar den, så att alla får beskrivning inom några körningar.
        cached = set((_CACHE.get("_info") or {}).keys())
        order = sorted(cand, key=lambda t: (t in cached, -pre(t)))
        keep = set(order[:INFO_CAP])
        keep |= {t for t in cand if "OWNED" in uni.get(t, [])}      # egna innehav alltid med
        print(f"  bolagsinfo i cache: {len(cached & set(cand))} av {len(cand)} – hämtar {len(keep - cached)} nya")
        skipped = len(cand) - len(keep)
        cand = [t for t in cand if t in keep]
        print(f"  nyckeltal hämtas för {len(cand)} aktier med bäst teknik ({skipped} svagare hoppas över)")
    print("Hämtar nyckeltal och nyheter…")
    info, news = {}, {}
    with ThreadPoolExecutor(max_workers=WORKERS) as ex:
        for i, (t, inf, nw) in enumerate(ex.map(enrich, cand)):
            info[t], news[t] = inf, nw
            if (i + 1) % 100 == 0: print(f"  {i + 1} klara", flush=True)

    miss = [t for t in info if not info[t]]
    if miss:
        print(f"  hämtar om bolagsinfo för {len(miss)} aktier (långsamt, efter kort paus)…", flush=True)
        time.sleep(25)                                                       # låt Yahoos gräns för anrop nollställas
        for t in miss[:500]:
            time.sleep(1.0); inf = get_info(t, tries=3, wait=4)
            if inf: info[t] = inf
        print(f"  bolagsinfo saknas fortfarande för {sum(1 for t in miss if not info.get(t))} aktier", flush=True)
    recs, dropped = {}, []
    ccymap = eodhd_currencies(deep)
    print(f"  handelsvaluta från EODHD för {sum(1 for t in deep if t in ccymap)} av {len(deep)} aktier")
    for t in deep:
        if t not in daily:
            dropped.append([t, "ingen kursdata hos Yahoo", uni[t]]); continue
        try:
            m0 = mk_by[uni[t][0]]
            cc = ccy_for(t, info.get(t) or info_cache_get(t), m0["ccy"], ccymap)
            if cc != m0["ccy"]: m0 = dict(m0, ccy=cc, cur=CUR_SYM.get(cc, cc))
            inf0 = info.get(t) or info_cache_get(t) or {}
            r = build(t, daily[t], intr_of(intra, t), inf0, news.get(t, []), m0)
            if r:
                r["m"] = uni[t]; recs[t] = r
            else:
                dropped.append([t, f"för kort kurshistorik (under {MIN_DAYS} handelsdagar)", uni[t]])
        except Exception as e:
            dropped.append([t, "analysfel: " + str(e)[:60], uni[t]])
            print("Hoppar över", t, "–", e)
    rel_liquidity(recs)
    print(f"Analys: {len(recs)} aktier klara, {len(dropped)} saknas (Yahoo saknar data eller för kort historik).")

    # Piotroski F-score hämtas bara för de bäst rankade – varje aktie kostar tre extra anrop
    try:
        apply_fi_short(recs)
    except Exception as ex:
        print(f"  Blankningsregistret (FI) hoppades över: {str(ex)[:80]}", flush=True)
    try:
        FS_TOP = 70
        cand = sorted(recs.values(), key=lambda r: -r["sc"])[:FS_TOP]
        print(f"Hämtar Piotroski F-score för {len(cand)} toppkandidater…", flush=True)
        def _fs(r):
            try:
                p, n = piotroski(yf.Ticker(r["t"]))
                return r["t"], p, n
            except Exception:
                return r["t"], None, 0
        done = 0
        with ThreadPoolExecutor(max_workers=4) as ex:
            for t, p, n in ex.map(_fs, cand):
                if p is not None:
                    recs[t]["fs"], recs[t]["fsn"] = p, n; done += 1
        print(f"  F-score klart för {done} av {len(cand)} aktier", flush=True)
    except Exception as e:
        print("  F-score hoppades över:", str(e)[:80])
    if len(recs) < max(10, 0.3 * len(deep)):
        print(f"FEL: bara {len(recs)} av {len(deep)} aktier kunde analyseras. Behåller gamla data.json.")
        sys.exit(1)

    rank = finalize(recs, markets_used)
    n_yahoo = sum(1 for t in recs if news.get(t))
    bz_try, bz_ok = fill_benzinga(recs, news, rank)
    fb_try, fb_ok = fill_news(recs, news, rank)
    feed = fetch_feeds()
    print(f"Nyheter: Yahoo {'avstängt' if not YF_NEWS else f'{n_yahoo}/{len(recs)} aktier'} (fel: {NEWS_DIAG['err']}, senast: {NEWS_DIAG['last'] or '–'}); "
          f"Benzinga: {bz_ok}/{bz_try}; reserv Google News: {fb_ok}/{fb_try}; marknadsflöde: {len(feed)} artiklar {dict(FEED_STATS)}")
    dtx = {}
    dt_ids = dtx_targets(rank["DT"], recs)
    need = [t for t in dt_ids if t not in intra]
    if need: intra.update(dl(need, period="5d", interval="5m", prepost=False))
    for t in dt_ids:
        if t in intra:
            x = make_dtx(t, intra[t], recs[t])
            if x: dtx[t] = x
    out = {"v": 2, "updated": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ"),
           "noname": sorted(t for t, r in recs.items() if not r.get("n") or r["n"] == t),
           "source": {"prices": "EODHD + Yahoo" if EODHD_KEY else "Yahoo",
                      "eodhd": dict(EODHD_STAT) if EODHD_KEY else None,
                      "coverage": {"got": COV["got"], "want": COV["want"]} if "COV" in dir() else None},
           "fx": fx_rates({m["ccy"] for m in markets_used} | {r["ccy"] for r in recs.values()}),
           "idx": index_series(),
           "markets": [{"k": "ALL", "n": "Alla marknader", "flag": "🌍", "cur": "", "ccy": ""}] +
                      [{"k": g, "n": GROUP_NAMES.get(g, (g, "🌐"))[0], "flag": GROUP_NAMES.get(g, (g, "🌐"))[1], "cur": "", "ccy": "", "group": True}
                       for g in sorted({m["reg"] for m in markets_used if m.get("reg")})] +
                      [{k: m[k] for k in ("k", "n", "flag", "cur", "ccy", "reg") if k in m} | ({"hidden": True} if m.get("hidden") else {}) | ({"light": True} if m.get("light") else {}) for m in markets_used],
           "fail": [d_[0] for d_ in dropped][:400],
           "stocks": recs, "rank": rank, "dtx": dtx,
           "news": {t: n for t, n in news.items() if n and t in recs},
           "feed": feed,
           "stats": {"extra_list": [], "universe": len(tickers), "ok": len(recs), "list_fallback": dict(LIST_WARN), "lists": LISTS_META,
                     "list_changes": {k: v["changes"][0] for k, v in _CACHE.items() if v.get("changes") and v["changes"][0]["ts"] >= (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=30)).strftime("%Y-%m-%d")}, "dropped": dropped[:600], "light": light_stats, "news_yahoo": n_yahoo, "news_benzinga": bz_ok, "news_fallback": fb_ok, "info_ok": sum(1 for t in recs if info.get(t)),
                     "news_tickers": sum(1 for t in recs if news.get(t)), "feed_items": len(feed), "feed_src": dict(FEED_STATS),
                     "news_err": NEWS_DIAG["err"], "news_last_err": NEWS_DIAG["last"]}}
    save_cache()
    print("Bygger kurshistorik för grafen…")
    try:
        intra_o = dl([t for t in recs if t not in intra], period="5d", interval="15m")
        write_hist(recs, daily, intra, intra_o)
        out["hist"] = True
    except Exception as e:
        print("Varning: kurshistoriken kunde inte byggas:", e)
    with open("data.json", "w", encoding="utf-8") as f:
        json.dump(clean(out), f, ensure_ascii=False, separators=(",", ":"))
    print(f"Klart: {len(recs)} aktier, {sum(len(v['mom']) for v in rank.values() if 'mom' in v)} i momentumlistor – {time.time() - t0:.0f} s")
    try:
        import dtlog; dtlog.update(recs, rank.get("DT"), daily)     # daghandelslogg (2026-11-24, information)
    except Exception as ex:
        print(f"  Daghandelsloggen hoppades över: {str(ex)[:80]}")

def select_light(light_only, ld, uni, mk_by):
    """Lätt läge för hela börser: kurser för alla, full analys (info, nyheter, fundamenta) för de LIGHT_TOP starkaste likvida."""
    scored = {}
    for t in light_only:
        d = ld.get(t)
        if d is None or len(d) < MIN_DAYS: continue
        try:
            px = float(d["Close"].iloc[-1]); dv = float((d["Close"] * d["Volume"]).iloc[-20:].mean())
            if px < 1 or dv < LIGHT_MIN_DV: continue
            r = build(t, d, None, {}, [], mk_by[uni[t][0]], sent=0, nf=False)
            if r: scored[t] = r["sc"]
        except Exception:
            pass
    sel, stats = set(), {}
    for k in {k for t in light_only for k in uni[t]}:
        members = [t for t in light_only if k in uni[t]]
        top = sorted((t for t in members if t in scored), key=lambda t: -scored[t])[:LIGHT_TOP]
        sel.update(top)
        stats[k] = {"universe": len(members), "scanned": sum(1 for t in members if t in ld), "liquid": sum(1 for t in members if t in scored), "deep": len(top)}
    return sel, stats

def news_live():
    """Frekvent nyhetsflöde (körs var 15:e minut av news.yml): marknadsflöden + Google News för viktiga aktier. Skriver news.json."""
    try: D = json.load(open("data.json", encoding="utf-8"))
    except Exception: D = {}
    stocks, rank = D.get("stocks", {}), D.get("rank", {})
    want = []
    want += rank.get("ALL", {}).get("mom", [])[:15]
    for k, r in rank.items():
        if k not in ("ALL", "DT"): want += r.get("mom", [])[:3]
    want += rank.get("DT", {}).get("cand", [])[:10]
    # Nyheterna följer rankningen, inte någon personlig lista: de högst rankade aktierna
    # på varje marknad får färska nyheter, oavsett vilken börs de tillhör.
    for k, r in rank.items():
        if k not in ("ALL", "DT"): want += r.get("mom", [])[3:8]
    want = [t for t in dict.fromkeys(w for w in want if w)][:100]
    feed = fetch_feeds()
    def one(t):
        name = re.sub(r"\b(Inc|Corp|Corporation|Ltd|plc|AB|ASA|SE|NV|AG|SA|Holdings?|Company)\b\.?", "", (stocks.get(t) or {}).get("n") or t).strip(" ,.")
        try:
            return t, (google_news(name + " aktie when:2d", "sv", "SE", "SE:sv") if t.endswith(".ST") else google_news(name + " stock when:2d"))
        except Exception:
            return t, []
    news = {}
    with ThreadPoolExecutor(max_workers=4) as ex_:
        for t, items in ex_.map(one, want):
            if items: news[t] = sorted(items, key=lambda x: -x["ts"])[:8]
    out = {"updated": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "feed": sv_quota(feed, 80, 30), "news": news}
    with open("news.json", "w", encoding="utf-8") as f: json.dump(out, f, ensure_ascii=False, separators=(",", ":"))
    print(f"Nyheter: {len(feed)} marknadsartiklar {dict(FEED_STATS)}; aktienyheter för {len(news)} av {len(want)} aktier")

def intr_of(intra, t):
    return intraday_stats(intra[t]) if t in intra else None

if __name__ == "__main__":
    if "--news" in sys.argv: news_live()
    elif "--daytrade" in sys.argv: live()
    elif "--lookup" in sys.argv: lookup(sys.argv[sys.argv.index("--lookup") + 1])
    elif "--probe" in sys.argv: probe(sys.argv[sys.argv.index("--probe") + 1])
    else: main()
