#!/usr/bin/env python3
"""
radar.py – institutionell radar (SPEC § 12: information som visas men inte styr; arbetslista 8, 2026-11-11).

Samlar vad utvalda institutioner gör och skriver radar.json som appen visar i fliken Radar. Fyra källor:

  13F     SEC Edgar, kvartalsvisa innehavsrapporter för förvaltarna i radar_watch.json (standardlista nedan).
          Senaste rapporten jämförs med den föregående: nya innehav, ökningar/minskningar > 20 %, avslutade. CUSIP → ticker via
          OpenFIGI, sparat i cusip_map.json så att varje CUSIP bara slås upp en gång. Rapporterna släpar upp till 45 dagar.
  13D/13G SEC Edgar, flaggningar ≥ 5 % i bolag i vårt universum (USA), senaste 30 dagarna, via varje bolags filingslista.
  ARK     ARK Invests dagliga innehavsfiler; dagens fil jämförs med gårdagens (sparad i radar.json) → köp/sälj per fond.
  INSYN   Finansinspektionens insynsregister (Norden/Sverige), transaktioner senaste 14 dagarna; ISIN → ticker via EODHD:s
          symbollista (lists_cache.json "_isin"), annars namnmatchning.

Allt är information. Ingen rad i förslaget ändras av radarn. Misslyckas en källa skrivs felet i radar.json och de andra körs ändå.
"""
import json, os, re, sys, time, io, csv, datetime as dt, unicodedata
import requests

OUT = "radar.json"
CUSIP_CACHE = "cusip_map.json"
# SEC kräver en User-Agent på formen "Namn Namn e-post" (prövat 2026-11-11: ett enda ord före adressen ger 403 "Undeclared Automated
# Tool"). Ägaren kan ange en egen kontaktadress som Actions-hemligheten RADAR_CONTACT – annars används repots noreply-adress.
# SEC avvisar GitHubs noreply-adress (prövat 2026-11-11). Tills ägaren lagt in RADAR_CONTACT används en platshållare – lägg in en riktig adress.
CONTACT = os.environ.get("RADAR_CONTACT") or "momentummate@example.com"
UA = {"User-Agent": f"Momentum Mate Radar {CONTACT}", "Accept-Encoding": "gzip, deflate", "Accept": "application/json, text/html, */*"}
def sec_headers(url): return dict(UA)
TODAY = dt.date.today()

# Standardlista. Namnet används för att verifiera att CIK:n hos SEC verkligen är rätt bolag (SEC:s namn måste innehålla nyckelordet).
DEFAULT_MANAGERS = [
    {"n": "Berkshire Hathaway", "cik": 1067983, "key": "BERKSHIRE"},
    {"n": "Baillie Gifford", "cik": 1088875, "key": "BAILLIE"},
    {"n": "ARK Investment Management", "cik": 1697748, "key": "ARK"},
    {"n": "Renaissance Technologies", "cik": 1037389, "key": "RENAISSANCE"},
    {"n": "Tiger Global", "cik": 1167483, "key": "TIGER"},
    {"n": "Coatue Management", "cik": 1135730, "key": "COATUE"},
    {"n": "Lone Pine Capital", "key": "LONE PINE"},
    {"n": "Baupost Group", "cik": 1061768, "key": "BAUPOST"},
    {"n": "Viking Global", "cik": 1103804, "key": "VIKING"},
    {"n": "Pershing Square", "cik": 1336528, "key": "PERSHING"},
    {"n": "Third Point", "cik": 1040273, "key": "THIRD POINT"},
    {"n": "Scion Asset Management", "cik": 1649339, "key": "SCION"},
    {"n": "Duquesne Family Office", "cik": 1536411, "key": "DUQUESNE"},
    {"n": "Appaloosa", "cik": 1656456, "key": "APPALOOSA"},
    {"n": "Altimeter Capital", "cik": 1541617, "key": "ALTIMETER"},
    {"n": "Whale Rock Capital", "key": "WHALE ROCK"},
    {"n": "D1 Capital Partners", "cik": 1747057, "key": "D1 CAPITAL"},
    {"n": "Bridgewater Associates", "cik": 1350694, "key": "BRIDGEWATER"},
    {"n": "Soros Fund Management", "cik": 1029160, "key": "SOROS"},
    # ägarens lista 2026-11-09 (Institutionell radar.pdf) – CIK slås upp via Edgars sök
    {"n": "TCI Fund Management", "key": "TCI FUND"},
    {"n": "Elliott Investment Management", "key": "ELLIOTT"},
    {"n": "Greenlight Capital", "key": "GREENLIGHT"},
    {"n": "Fundsmith", "key": "FUNDSMITH"},
]
ARK_FUNDS = {"ARKK": "ARK_INNOVATION_ETF_ARKK_HOLDINGS.csv", "ARKW": "ARK_NEXT_GENERATION_INTERNET_ETF_ARKW_HOLDINGS.csv",
             "ARKG": "ARK_GENOMIC_REVOLUTION_ETF_ARKG_HOLDINGS.csv", "ARKQ": "ARK_AUTONOMOUS_TECH._&_ROBOTICS_ETF_ARKQ_HOLDINGS.csv",
             "ARKF": "ARK_FINTECH_INNOVATION_ETF_ARKF_HOLDINGS.csv", "ARKX": "ARK_SPACE_EXPLORATION_&_INNOVATION_ETF_ARKX_HOLDINGS.csv"}
ARK_HOSTS = ["https://assets.ark-funds.com/fund-documents/funds-etf-csv/", "https://ark-funds.com/wp-content/uploads/funds-etf-csv/"]

def log(*a): print(*a, flush=True)
def jload(p, default):
    try: return json.load(open(p, encoding="utf-8"))
    except Exception: return default
def norm_name(s):
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().upper()
    s = re.sub(r"[^A-Z0-9 ]", " ", s)
    s = re.sub(r"\b(AB|PUBL|PLC|INC|CORP|CORPORATION|CO|LTD|LIMITED|SA|ASA|OYJ|AS|A S|NV|SE|AG|HOLDING|HOLDINGS|GROUP|CLASS|CL|COM|ORD|SHS|SER|SERIES|NEW|THE|OF)\b", " ", s)
    return re.sub(r"\s+", " ", s).strip()

_last = {"t": 0.0}
def sec_get(url, tries=3):
    """SEC tillåter 10 anrop/s. Vi håller ~8."""
    for i in range(tries):
        wait = 0.125 - (time.time() - _last["t"])
        if wait > 0: time.sleep(wait)
        _last["t"] = time.time()
        try:
            r = requests.get(url, headers=sec_headers(url), timeout=30)
            if r.status_code == 429 or r.status_code >= 500: time.sleep(2 * (i + 1)); continue
            if r.status_code == 404: return None
            if r.status_code == 403:
                if not _last.get("dbg"): _last["dbg"] = 1; log("  SEC 403, svar: " + re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", r.text))[:300])
                time.sleep(3); continue
            r.raise_for_status(); return r
        except requests.RequestException:
            if i == tries - 1: raise
            time.sleep(2 * (i + 1))
    return None

# ---------------------------------------------------------------- universum
def load_universe():
    d = jload("data.json", {})
    S = d.get("stocks") or {}
    by_name = {}
    for t, x in S.items():
        if isinstance(x, dict) and x.get("n"): by_name.setdefault(norm_name(x["n"]), t)
    isin = (jload("lists_cache.json", {}).get("_isin") or {}).get("m") or {}
    return S, by_name, isin

def own_tickers():
    own = set()
    try:
        for line in open("holdings.txt", encoding="utf-8"):
            t = line.split("#")[0].strip()
            if t: own.add(t)
    except Exception: pass
    return own

# ---------------------------------------------------------------- 13F
def cusip_to_ticker(cusips, cache):
    """OpenFIGI utan nyckel: 10 CUSIP per anrop, 25 anrop per minut. Allt sparas i cusip_map.json (även misslyckade = '')."""
    todo = [c for c in dict.fromkeys(cusips) if c and c not in cache]
    if not todo: return 0
    log(f"  OpenFIGI: {len(todo)} nya CUSIP att slå upp (högst 240 per körning)")
    todo = todo[:240]; n = 0
    for i in range(0, len(todo), 10):
        chunk = todo[i:i + 10]
        try:
            r = requests.post("https://api.openfigi.com/v3/mapping", json=[{"idType": "ID_CUSIP", "idValue": c, "exchCode": "US"} for c in chunk],
                              headers={"Content-Type": "application/json"}, timeout=30)
            if r.status_code == 429: time.sleep(65); continue
            r.raise_for_status()
            for c, res in zip(chunk, r.json()):
                data = (res or {}).get("data") or []
                tick = ""
                for d_ in data:
                    if d_.get("ticker") and (d_.get("securityType") in ("Common Stock", "ADR", "REIT", "Ltd Part", "MLP") or not tick):
                        tick = d_["ticker"].replace("/", "-")
                        if d_.get("securityType") in ("Common Stock", "ADR", "REIT"): break
                cache[c] = tick; n += 1
        except Exception as e:
            log(f"  OpenFIGI fel: {str(e)[:60]}"); time.sleep(5)
        time.sleep(2.6)      # 25 anrop/min
    return n

def isin_to_ticker(isins, cache):
    """OpenFIGI på ISIN (icke-amerikanska papper i FI-fonderna). Cachas som 'ISIN:<isin>' i cusip_map.json; tickern i Yahoo-form när börsen är känd."""
    EXCH = {"SS": ".ST", "SF": ".ST", "DC": ".CO", "NO": ".OL", "FH": ".HE", "GY": ".DE", "GR": ".DE", "NA": ".AS", "FP": ".PA", "LN": ".L", "SW": ".SW", "SE": ".SW", "IM": ".MI", "SM": ".MC", "BB": ".BR", "ID": ".IR", "PL": ".LS", "AV": ".VI", "PW": ".WA", "US": "", "UN": "", "UW": "", "UQ": ""}
    todo = [i for i in dict.fromkeys(isins) if i and ("ISIN:" + i) not in cache][:200]
    if not todo: return 0
    log(f"  OpenFIGI: {len(todo)} ISIN att slå upp")
    for i in range(0, len(todo), 10):
        chunk = todo[i:i + 10]
        try:
            r = requests.post("https://api.openfigi.com/v3/mapping", json=[{"idType": "ID_ISIN", "idValue": c} for c in chunk],
                              headers={"Content-Type": "application/json"}, timeout=30)
            if r.status_code == 429: time.sleep(65); continue
            r.raise_for_status()
            for c, res in zip(chunk, r.json()):
                data = [d_ for d_ in ((res or {}).get("data") or []) if d_.get("ticker") and d_.get("exchCode") in EXCH]
                data.sort(key=lambda d_: (d_.get("securityType") not in ("Common Stock", "ADR", "REIT"), d_.get("exchCode") not in ("US", "UN", "UW", "UQ", "SS", "LN", "GY", "NA", "FP")))
                cache["ISIN:" + c] = (data[0]["ticker"].replace(" ", "-").replace("/", "-") + EXCH[data[0]["exchCode"]]) if data else ""
        except Exception as e:
            log(f"  OpenFIGI ISIN fel: {str(e)[:60]}"); time.sleep(5)
        time.sleep(2.6)
    return len(todo)

def parse_infotable(xml):
    rows = {}
    for m in re.finditer(r"<(?:\w+:)?infoTable>(.*?)</(?:\w+:)?infoTable>", xml, re.S):
        b = m.group(1)
        g = lambda tag: (re.search(rf"<(?:\w+:)?{tag}>\s*([^<]*?)\s*<", b) or [None, ""])[1]
        if (g("putCall") or "").strip(): continue
        cusip = g("cusip").strip().upper()
        if not cusip: continue
        try: val = float(g("value") or 0); sh = float(g("sshPrnamt") or 0)
        except ValueError: continue
        r = rows.setdefault(cusip, {"n": g("nameOfIssuer").strip(), "v": 0.0, "s": 0.0})
        r["v"] += val; r["s"] += sh
    return rows

def resolve_cik(name, key):
    """Edgars fulltextsök (efts) efter 13F-HR-lämnare med namnet; reserv: företagssök (atom)."""
    try:
        r = sec_get(f"https://efts.sec.gov/LATEST/search-index?q={requests.utils.quote(chr(34) + name + chr(34))}&forms=13F-HR")
        if r:
            # flera enheter kan heta nästan lika (Fundsmith Equity Fund L.P. 2018 mot Fundsmith LLP i dag) – ta den som lämnat senast
            best = None
            for h in r.json().get("hits", {}).get("hits", []):
                src = h.get("_source", {})
                for dn in (src.get("display_names") or []):
                    m = re.search(r"\(CIK (\d+)\)", dn)
                    if m and (not key or key.upper() in dn.upper()):
                        fd = src.get("file_date") or ""
                        if best is None or fd > best[0]: best = (fd, int(m.group(1)), dn)
            if best: log(f"  CIK för {name}: {best[2]} (senast {best[0]})"); return best[1]
    except Exception as e: log(f"  efts {name}: {str(e)[:60]}")
    q = requests.utils.quote(name)
    r = sec_get(f"https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&company={q}&type=13F-HR&output=atom")
    if not r: return None
    for m in re.finditer(r"<entry>(.*?)</entry>", r.text, re.S):
        b = m.group(1); nm = (re.search(r"<title>(.*?)</title>", b) or [None, ""])[1]; ck = re.search(r"CIK=(\d+)", b) or re.search(r"<id>[^<]*?(\d{10})", b)
        if ck and (not key or key.upper() in nm.upper()): return int(ck.group(1))
    return None

def manager_13f(m, cache):
    cik = m.get("cik"); secname = ""
    if cik:
        r = sec_get(f"https://data.sec.gov/submissions/CIK{int(cik):010d}.json")
        if r:
            secname = r.json().get("name", "")
            if m.get("key") and m["key"].upper() not in secname.upper(): log(f"  13F {m['n']}: CIK {cik} är '{secname}' – söker rätt CIK"); cik = None; r = None
    if not cik:
        cik = resolve_cik(m["n"], m.get("key"))
        if not cik: return {"n": m["n"], "cik": None, "err": "hittar ingen 13F-lämnare med det namnet hos SEC"}
        r = sec_get(f"https://data.sec.gov/submissions/CIK{int(cik):010d}.json")
        if not r: return {"n": m["n"], "cik": cik, "err": "finns inte hos SEC"}
    cik = int(cik); j = r.json(); secname = j.get("name", "") or secname
    rec = j.get("filings", {}).get("recent", {})
    filings = [(rec["accessionNumber"][i], rec["filingDate"][i], rec.get("reportDate", [""] * 999)[i], rec["primaryDocument"][i])
               for i in range(len(rec.get("form", []))) if rec["form"][i] == "13F-HR"]
    if not filings: return {"n": secname or m["n"], "cik": cik, "err": "inga 13F-HR"}
    out = {"n": secname or m["n"], "cik": cik, "filed": filings[0][1], "period": filings[0][2]}
    # 13F-NT = förvaltaren har begärt att innehaven hemlighålls (Pershing Square Q2 2026); visa det i stället för att låtsas att Q1 är senaste
    nts = [rec.get("reportDate", [""] * 999)[i] for i in range(len(rec.get("form", []))) if rec["form"][i] == "13F-NT"]
    if nts and max(nts) > out["period"]: out["note"] = f"Kvartalet per {max(nts)} lämnat som 13F-NT – innehaven hemlighålls; visar senaste öppna rapport"
    # Ingen rapport på över 200 dagar (minst ett missat kvartal) = lämnar inte längre (Scion stängde 2025, Greenlight sedan 2023). Kortet visas men signalerna räknar inte med dem.
    if (TODAY - dt.date.fromisoformat(filings[0][1])).days > 200: out["stale"] = True      # mer än ett missat kvartal
    tables = []
    for acc, fdate, rdate, prim in filings[:2]:
        nod = acc.replace("-", "")
        # hela inlämningen som text ({acc}.txt) innehåller innehavstabellens xml oavsett filnamn
        x = sec_get(f"https://www.sec.gov/Archives/edgar/data/{cik}/{nod}/{acc}.txt")
        tb = parse_infotable(x.text) if x else None
        if x and not tb: log(f"  13F {secname}: inga infoTable-rader i {acc}.txt ({len(x.text)} tecken)")
        tables.append(tb)
    cur, prev = tables[0], (tables[1] if len(tables) > 1 else None)
    if not cur: out["err"] = "kunde inte läsa innehavstabellen"; return out
    cusip_to_ticker(list(cur.keys()) + (list(prev.keys()) if prev else []), cache)
    tot = sum(r["v"] for r in cur.values()) or 1.0
    if tot < 20e6 and len(cur) >= 5: tot *= 1000; out["unit"] = "tusental"      # Baupost, Duquesne m.fl. rapporterar fortfarande i tusental
    out["n_pos"] = len(cur); out["value_musd"] = round(tot / 1e6)       # value anges i hela USD sedan 2023
    unit = 1000 if out.get("unit") == "tusental" else 1
    ev, hold = [], []
    for c, r in cur.items():
        t = cache.get(c) or ""
        w = r["v"] * unit / tot * 100
        p = prev.get(c) if prev else None
        if prev is None: kind = "innehav"
        elif p is None or p["s"] < r["s"] * 0.05: kind = "ny"        # fanns inte, eller var försumbar (under 5 % av dagens antal)
        elif p["s"] > 0 and r["s"] > p["s"] * 1.2: kind = "ökat"
        elif p["s"] > 0 and r["s"] < p["s"] * 0.8: kind = "minskat"
        else: kind = "oförändrat"
        row = {"t": t, "n": r["n"], "kind": kind, "w": round(w, 2), "v": round(r["v"] * unit / 1e6, 1), "sh": r["s"], "psh": (p["s"] if p else None)}
        hold.append(row)
        if kind in ("ny", "ökat", "minskat"): ev.append(row)
    if prev:
        for c, p in prev.items():
            if c not in cur: ev.append({"t": cache.get(c) or "", "n": p["n"], "kind": "ut", "w": 0, "v": 0, "sh": 0, "psh": p["s"]})
    order = {"ny": 0, "ökat": 1, "ut": 2, "minskat": 3}
    ev.sort(key=lambda e: (order.get(e["kind"], 9), -e["w"]))
    hold.sort(key=lambda e: -e["w"])
    out["events"] = ev[:120]; out["holdings"] = hold[:60]; out["top3"] = hold[:3]
    return out

# ---------------------------------------------------------------- 13D / 13G
FORM4_DAYS, FORM4_QUEUE = 14, []

def form4_parse(xml):
    """Insideraffärer ur en Form 4: bara köp (P) och sälj (S) på marknaden – inte tilldelningar, optionslösen eller skatteförsäljningar."""
    g = lambda tag, b: (re.search(rf"<{tag}>\s*(?:<value>)?\s*([^<]*?)\s*(?:</value>)?\s*</{tag}>", b, re.S) or [None, ""])[1].strip()
    who = g("rptOwnerName", xml); role = g("officerTitle", xml) or ("styrelseledamot" if g("isDirector", xml) in ("1", "true") else "")
    rows = []
    for m in re.finditer(r"<nonDerivativeTransaction>(.*?)</nonDerivativeTransaction>", xml, re.S):
        b = m.group(1); code = g("transactionCode", b)
        if code not in ("P", "S"): continue
        try: sh = float(g("transactionShares", b) or 0); px = float(g("transactionPricePerShare", b) or 0)
        except ValueError: continue
        if sh <= 0 or px <= 0: continue        # pris 0 = gåva/omflyttning som kodats P/S – ingen marknadsaffär
        rows.append({"date": g("transactionDate", b)[:10], "kind": "köp" if code == "P" else "sälj", "vol": sh, "px": px, "amt": round(sh * px)})
    return who, role, rows

def form4_events(S):
    """USA:s insynsregister (Form 4) för bolagen i universumet, senaste FORM4_DAYS dagarna. Samma form som FI:s insyn."""
    out = []
    q = sorted(FORM4_QUEUE, key=lambda x: x["date"], reverse=True)[:2500]
    for f in q:
        try:
            nod = f["acc"].replace("-", "")
            # primaryDocument pekar ofta på den xsl-renderade sidan ("xslF345X05/wk-form4_….xml"); råa xml-filen är samma namn utan mappen
            doc = (f["doc"] or "").split("/")[-1]
            r = sec_get(f"https://www.sec.gov/Archives/edgar/data/{f['cik']}/{nod}/{doc}")
            if not r: continue
            if "<ownershipDocument" not in r.text[:3000] and not _last.get("f4dbg"):
                _last["f4dbg"] = 1; log(f"  Form 4 exempel utan ownershipDocument: {doc} – början: {r.text[:160]!r}")
            who, role, rows = form4_parse(r.text)
            for x in rows:
                out.append({"t": f["t"], "date": x["date"] or f["date"], "pub": f["date"], "who": who, "role": role, "kind": x["kind"], "vol": x["vol"], "px": x["px"],
                            "ccy": "USD", "amt": x["amt"], "rel": False})
        except Exception as e:
            log(f"  Form 4 {f['t']}: {str(e)[:50]}")
    # slå ihop samma person + dag + riktning (en Form 4 har ofta flera delavslut)
    agg = {}
    for e in out:
        k = (e["t"], e["who"], e["date"], e["kind"])
        a = agg.get(k)
        if a: a["vol"] += e["vol"]; a["amt"] += e["amt"]; a["px"] = round(a["amt"] / a["vol"], 2) if a["vol"] else a["px"]
        else: agg[k] = dict(e)
    res = sorted(agg.values(), key=lambda e: e["date"], reverse=True)
    log(f"  Form 4: {len(q)} filings lästa, {len(res)} köp/sälj i universumet")
    return res

def filings_13dg(S, days=60):
    r = sec_get("https://www.sec.gov/files/company_tickers.json")
    if not r: return [], "company_tickers.json saknas"
    t2cik = {v["ticker"].upper().replace(".", "-"): int(v["cik_str"]) for v in r.json().values()}
    cik2t = {}
    for t, c in t2cik.items():
        if t in S: cik2t.setdefault(c, t)
    us = [t for t in S if "." not in t and not t.endswith("-USD")]
    since = (TODAY - dt.timedelta(days=days)).isoformat()
    out, miss, seen, oldest, forms = [], 0, 0, "9999", {}
    f4, since4 = [], (TODAY - dt.timedelta(days=FORM4_DAYS)).isoformat()      # Form 4 (USA:s insynsregister) samlas i samma varv
    for t in us:
        cik = t2cik.get(t.upper())
        if not cik: miss += 1; continue
        try:
            rr = sec_get(f"https://data.sec.gov/submissions/CIK{cik:010d}.json")
            if not rr: continue
            rec = rr.json().get("filings", {}).get("recent", {})
            for i in range(len(rec.get("form", []))):
                form, fd = rec["form"][i], rec["filingDate"][i]
                if fd < since: break
                seen += 1; oldest = min(oldest, fd); forms[form] = forms.get(form, 0) + 1
                # Edgar heter numera "SCHEDULE 13D"/"SCHEDULE 13G" (tidigare "SC 13D"). Ändringar (/A) hoppas över – mest indexfonders rutinuppdateringar.
                if re.match(r"(SC|SCHEDULE) 13[DG]$", form):
                    out.append({"t": t, "form": form, "date": fd, "acc": rec["accessionNumber"][i], "cik": cik})
                elif form == "4" and fd >= since4:
                    f4.append({"t": t, "date": fd, "acc": rec["accessionNumber"][i], "cik": cik, "doc": rec["primaryDocument"][i]})
        except Exception as e:
            log(f"  13D/13G {t}: {str(e)[:50]}")
    # anmälarens namn ur filingens indexsida; passiva jättar (index- och depåförvaltare, market makers) filtreras bort – de anmäler rutinmässigt
    PASSIVE = re.compile(r"VANGUARD|BLACKROCK|STATE STREET|FMR LLC|FIDELITY|CAPITAL RESEARCH|GEODE|NORTHERN TRUST|INVESCO|DIMENSIONAL|T\.? ?ROWE|WELLINGTON|JPMORGAN|JP MORGAN|BANK OF AMERICA|MORGAN STANLEY|GOLDMAN SACHS|SCHWAB|NUVEEN|AMERICAN CENTURY|BNY|MELLON|UBS|CITADEL|MILLENNIUM|SUSQUEHANNA|JANE STREET|TWO SIGMA|D\. ?E\. ?SHAW|AQR|ALLIANCEBERNSTEIN|FRANKLIN|LEGAL & GENERAL|PRUDENTIAL|MASSACHUSETTS FINANCIAL|MFS |BARCLAYS|DEUTSCHE|CREDIT SUISSE|RENAISSANCE", re.I)
    out.sort(key=lambda x: x["date"], reverse=True)
    for ev in out[:900]:
        try:
            acc = ev["acc"]; nod = acc.replace("-", "")
            r = sec_get(f"https://www.sec.gov/Archives/edgar/data/{ev['cik']}/{nod}/{acc}-index.htm")
            if r:
                # Indexsidan anger roller: "X (Subject)" och "Y (Filed by)". Ligger filingen under bolaget för att bolaget själv är
                # anmälare (köpt ≥ 5 % i ett annat bolag) flyttas händelsen till det andra bolaget – om det finns i universumet.
                import html as _html
                roles = re.findall(r'companyName">\s*([^<]+?)\s*\((Subject|Filed by|Filer)\)(.*?)(?=companyName"|$)', r.text, re.S)
                subj = next((x for x in roles if x[1] == "Subject"), None); filer = next((x for x in roles if x[1] in ("Filed by", "Filer")), None)
                if filer: ev["who"] = _html.unescape(re.sub(r"\s+", " ", filer[0]).strip())
                if subj:
                    mc = re.search(r"CIK=(\d+)", subj[2])
                    scik = int(mc.group(1)) if mc else None
                    if scik and scik != ev["cik"]:
                        t2 = cik2t.get(scik)
                        if t2: ev["t"] = t2
                        else: ev["drop"] = True
        except Exception: pass
    out = [ev for ev in out if not ev.get("drop")]
    n_all = len(out)
    out = [ev for ev in out if not (ev.get("who") and PASSIVE.search(ev["who"]))]
    FORM4_QUEUE.extend(f4)
    for ev in out: ev.pop("acc", None); ev.pop("cik", None)
    log(f"  13D/13G: {n_all} flaggningar, {len(out)} kvar när passiva förvaltare filtrerats bort, senaste {days} dagarna, {miss} tickers utan CIK, {seen} filings lästa (äldsta {oldest}); vanligaste formtyper: {sorted(forms.items(), key=lambda x: -x[1])[:12]}")
    return out, None

# ---------------------------------------------------------------- ARK
def ark_holdings():
    hold = {}; err = []
    def parse(text):
        asof = None; h = {}
        for row in csv.DictReader(io.StringIO(text)):
            k = {kk.strip().lower(): (v or "").strip() for kk, v in row.items() if kk}
            t = k.get("ticker", "").upper().replace(" ", "")
            if not t or not k.get("company"): continue
            try: sh = float(k.get("shares", "0").replace(",", "")); w = float(k.get("weight (%)", k.get("weight(%)", "0")).replace("%", "") or 0)
            except ValueError: continue
            asof = asof or k.get("date")
            h[t] = {"n": k["company"], "sh": sh, "w": w}
        return asof, h
    def iso(d):   # "11/13/2026" -> "2026-11-13"
        m = re.match(r"(\d{1,2})/(\d{1,2})/(\d{4})", d or "")
        return f"{m.group(3)}-{int(m.group(1)):02d}-{int(m.group(2)):02d}" if m else (d or "")
    for fund, fn in ARK_FUNDS.items():
        best = None   # (isodatum, asof, h, värd) – båda värdarna prövas, färskaste filen vinner (assets-värden gav gamla ARKW/ARKF/ARKX)
        for host in ARK_HOSTS:
            try:
                r = requests.get(host + fn, headers={"User-Agent": UA["User-Agent"]}, timeout=30)
                if r.ok and "ticker" in r.text[:400].lower():
                    asof, h = parse(r.text)
                    if h and (best is None or iso(asof) > best[0]): best = (iso(asof), asof, h, host)
            except Exception: pass
        if not best: err.append(fund); continue
        hold[fund] = {"asof": best[1], "h": best[2]}
        log(f"  ARK {fund}: {len(best[2])} innehav per {best[0]} ({best[3].split('/')[2]})")
    return hold, err

def ark_trades(new, prev):
    tr = []
    for fund, cur in new.items():
        p = (prev.get(fund) or {}).get("h") or {}
        if not p: continue
        for t, x in cur["h"].items():
            ps = p.get(t, {}).get("sh")
            if ps is None: tr.append({"fund": fund, "t": t, "n": x["n"], "kind": "köp", "d": x["sh"], "sh": x["sh"], "w": x["w"], "date": cur["asof"]})
            elif x["sh"] > ps * 1.005: tr.append({"fund": fund, "t": t, "n": x["n"], "kind": "köp", "d": x["sh"] - ps, "sh": x["sh"], "w": x["w"], "date": cur["asof"]})
            elif x["sh"] < ps * 0.995: tr.append({"fund": fund, "t": t, "n": x["n"], "kind": "sälj", "d": x["sh"] - ps, "sh": x["sh"], "w": x["w"], "date": cur["asof"]})
        for t, x in p.items():
            if t not in cur["h"]: tr.append({"fund": fund, "t": t, "n": x["n"], "kind": "sälj", "d": -x["sh"], "sh": 0, "w": 0, "date": cur["asof"]})
    tr.sort(key=lambda e: -abs(e["d"] * (1 if e["sh"] else 1)))
    return tr

# ---------------------------------------------------------------- FI insyn
def fi_insyn(S, by_name, isin_map, days=14):
    frm = (TODAY - dt.timedelta(days=days)).strftime("%Y-%m-%d")
    url = ("https://marknadssok.fi.se/publiceringsklient/sv-SE/Search/Search?SearchFunctionType=Insyn&Utgivare=&PersonILedandeSt%C3%A4llningNamn="
           f"&Transaktionsdatum.From={frm}&Transaktionsdatum.To=&Publiceringsdatum.From=&Publiceringsdatum.To=&button=export")
    r = requests.get(url, headers={"User-Agent": UA["User-Agent"]}, timeout=60)
    r.raise_for_status()
    raw = r.content
    text = None
    for enc in ("utf-16", "utf-8-sig", "cp1252"):
        try: text = raw.decode(enc); break
        except Exception: continue
    if not text or ";" not in text[:2000]: raise RuntimeError(f"oväntat format ({r.headers.get('Content-Type')}, {len(raw)} byte)")
    rows = list(csv.DictReader(io.StringIO(text), delimiter=";"))
    if rows: log("  FI insyn kolumner: " + " | ".join(list(rows[0].keys()))); log("  FI insyn exempel: " + json.dumps(rows[0], ensure_ascii=False)[:900])
    out, unmapped = [], 0
    for row in rows:
        k = {(kk or "").strip().lower(): (v or "").strip() for kk, v in row.items()}
        isin = k.get("isin", ""); issuer = k.get("emittent") or k.get("utgivare", "")
        t = isin_map.get(isin) or by_name.get(norm_name(issuer))
        if not t: unmapped += 1; continue
        kind = k.get("karaktär", k.get("karaktar", ""))
        if not re.search(r"förvärv|avyttring", kind, re.I): continue
        try: vol = float(k.get("volym", "0").replace(" ", "").replace(",", ".")); px = float(k.get("pris", "0").replace(" ", "").replace(",", "."))
        except ValueError: vol, px = 0, 0
        out.append({"t": t, "date": k.get("transaktionsdatum", "")[:10], "pub": k.get("publiceringsdatum", "")[:10], "who": k.get("person i ledande ställning", ""),
                    "role": k.get("befattning", ""), "kind": "köp" if re.search(r"förvärv", kind, re.I) else "sälj", "vol": vol, "px": px,
                    "ccy": k.get("valuta", ""), "amt": round(vol * px), "rel": bool(k.get("närstående", "").strip() and k.get("närstående", "").lower().startswith("j"))})
    out.sort(key=lambda e: e["date"], reverse=True)
    log(f"  FI insyn: {len(rows)} rader, {len(out)} i universumet, {unmapped} utan ticker")
    return out

# ---------------------------------------------------------------- huvud
_FI_ZIP_CACHE = {}
def fi_fund_zip(f):
    """Hämtar och cachar en av FI:s kvartalsfiler (ca 6,5 MB, alla svenska värdepappersfonder)."""
    import zipfile
    if f["fn"] not in _FI_ZIP_CACHE:
        r = requests.get(f["url"], headers={"User-Agent": UA["User-Agent"]}, timeout=180); r.raise_for_status()
        _FI_ZIP_CACHE[f["fn"]] = zipfile.ZipFile(io.BytesIO(r.content))
    return _FI_ZIP_CACHE[f["fn"]]

def fi_parse_fund(raw):
    """En fonds kvartals-XML (schemas.fi.se/publika/vardepappersfonder) → period, namn, ISIN, förmögenhet, positioner per ISIN."""
    import xml.etree.ElementTree as ET
    root = ET.fromstring(raw)
    def tx(el, tag):
        for e in el.iter():
            if e.tag.split("}")[-1] == tag: return (e.text or "").strip()
        return ""
    out = {"period": tx(root, "Kvartalsslut"), "name": tx(root, "Fond_namn"), "isin": tx(root, "Fond_ISIN-kod"),
           "nav": float(tx(root, "Fondförmögenhet") or 0), "cash": float(tx(root, "Likvida_medel") or 0), "pos": {}, "shorts": {}}
    for el in root.iter():
        if el.tag.split("}")[-1] != "FinansielltInstrument": continue
        isin = tx(el, "ISIN-kod_instrument"); nm = tx(el, "Instrumentnamn")
        if not isin and not nm: continue
        try: sh = float(tx(el, "Antal") or 0)
        except ValueError: sh = 0.0
        try: v = float(tx(el, "Marknadsvärde_instrument") or 0)
        except ValueError: v = 0.0
        try: w = float(tx(el, "Andel_av_fondförmögenhet_instrument") or 0)
        except ValueError: w = 0.0
        slag = tx(el, "Tillgångsslag_enligt_LVF_5_kap")
        # bara aktier och aktieliknande: hoppa över penningmarknadsinstrument, statsskuldväxlar, kommuncertifikat, obligationer, fondandelar
        if slag and slag not in ("ÖverlåtbartVärdepapper",): continue
        if re.search(r"T-BILL|ZCPN|\bCP\b|CERT|OBLIG|BOND|NOTES?\b|FRN\b|kommun|Stad\b|Region|Landsting|Treasury|Bund\b", nm, re.I): continue
        if tx(el, "Nominellt_belopp"): continue
        row = {"n": nm, "s": abs(sh), "v": abs(v), "w": abs(w), "ccy": tx(el, "Valuta"), "land": tx(el, "Landkod_Emittent"), "slag": slag}
        key = isin or nm
        (out["shorts"] if sh < 0 else out["pos"])[key] = row
    return out

def manager_fi(m, isin_map, by_name):
    """Svensk fond ur FI:s kvartalsvisa fondinnehav (ärende #8, 2026-12-30). m["fi"] = del av fondnamnet i FI:s fil. Samma form som manager_13f."""
    files = fi_fund_files()
    if not files: return {"n": m["n"], "fi": m["fi"], "err": "FI:s lista över kvartalsfiler kunde inte läsas"}
    tables, meta = [], []
    for f in files[:2]:
        z = fi_fund_zip(f)
        hit = [n for n in z.namelist() if m["fi"].lower() in n.split("\\")[-1].lower() and n.lower().endswith(".xml")]
        if not hit: tables.append(None); meta.append(None); continue
        tables.append(fi_parse_fund(z.read(hit[0]))); meta.append(f)
    if not tables[0]: return {"n": m["n"], "fi": m["fi"], "err": f"ingen fond med '{m['fi']}' i FI:s senaste kvartalsfil"}
    cur, prev = tables[0], tables[1]
    fn_ts = re.search(r"(\d{4}-\d{2}-\d{2})", meta[0]["fn"]); filed = fn_ts.group(1) if fn_ts else TODAY.isoformat()
    out = {"n": cur["name"] or m["n"], "fi": m["fi"], "fund_isin": cur["isin"], "src": "FI", "ccy": "SEK", "filed": filed, "period": cur["period"],
           "n_pos": len(cur["pos"]), "value_musd": round(cur["nav"] / 1e6), "cash_pct": round(cur["cash"] / cur["nav"] * 100, 1) if cur["nav"] else None,
           "note": "Källa: Finansinspektionens kvartalsvisa fondinnehav (publiceras ca två månader efter kvartalsskiftet). Värden i SEK."}
    if cur["period"] and (TODAY - dt.date.fromisoformat(cur["period"])).days > 200: out["stale"] = True
    tot = cur["nav"] or sum(r["v"] for r in cur["pos"].values()) or 1.0
    cache = jload(CUSIP_CACHE, {})
    all_isin = [k for k in list(cur["pos"]) + list(cur["shorts"]) + (list(prev["pos"]) if prev else []) if re.fullmatch(r"[A-Z]{2}[A-Z0-9]{9}\d", k or "")]
    us = [k[2:11] for k in all_isin if k.startswith("US") and k not in isin_map]
    if us: cusip_to_ticker(us, cache)
    isin_to_ticker([k for k in all_isin if not k.startswith("US") and k not in isin_map], cache)
    json.dump(cache, open(CUSIP_CACHE, "w", encoding="utf-8"), separators=(",", ":"))
    S_ = load_universe()[0]
    def tick(isin, nm):
        t = isin_map.get(isin) or (cache.get(isin[2:11]) if isin and isin.startswith("US") else None) or cache.get("ISIN:" + (isin or "")) or by_name.get(norm_name(nm)) or ""
        if t and t not in S_:
            for suf in (".ST", ".AS", ".DE", ".L", ".CO", ".OL", ".HE", ".PA", ".SW", ".MI", ".MC"):
                if t + suf in S_: t = t + suf; break
        return t
    ev, hold = [], []
    for k, r in cur["pos"].items():
        if r["slag"] and "Värdepapper" not in r["slag"] and "Fondandel" not in r["slag"]: pass
        t = tick(k, r["n"]); w = r["v"] / tot * 100
        p = prev["pos"].get(k) if prev else None
        if prev is None: kind = "innehav"
        elif p is None or p["s"] < r["s"] * 0.05: kind = "ny"
        elif p["s"] > 0 and r["s"] > p["s"] * 1.2: kind = "ökat"
        elif p["s"] > 0 and r["s"] < p["s"] * 0.8: kind = "minskat"
        else: kind = "oförändrat"
        row = {"t": t, "n": r["n"], "kind": kind, "w": round(w, 2), "v": round(r["v"] / 1e6, 1), "sh": r["s"], "psh": (p["s"] if p else None), "ccy": r["ccy"]}
        hold.append(row)
        if kind in ("ny", "ökat", "minskat"): ev.append(row)
    if prev:
        for k, p in prev["pos"].items():
            if k not in cur["pos"]: ev.append({"t": tick(k, p["n"]), "n": p["n"], "kind": "ut", "w": 0, "v": 0, "sh": 0, "psh": p["s"]})
    order = {"ny": 0, "ökat": 1, "ut": 2, "minskat": 3}
    ev.sort(key=lambda e: (order.get(e["kind"], 9), -e["w"])); hold.sort(key=lambda e: -e["w"])
    out["events"] = ev[:120]; out["holdings"] = hold[:60]; out["top3"] = hold[:3]
    if cur["shorts"]:
        out["shorts"] = sorted([{"t": tick(k, r["n"]), "n": r["n"], "w": round(r["v"] / tot * 100, 2), "sh": r["s"]} for k, r in cur["shorts"].items()], key=lambda e: -e["w"])[:40]
        out["note"] += f" Fonden har {len(cur['shorts'])} korta positioner (visas separat, räknas inte som köp/sälj)."
    unmapped = sum(1 for h in hold if not h["t"])
    if unmapped: out["unmapped"] = unmapped
    return out


def main():
    S, by_name, isin_map = load_universe()
    own = own_tickers()
    prev = jload(OUT, {})
    cache = jload(CUSIP_CACHE, {})
    watch = jload("radar_watch.json", {}).get("managers") or DEFAULT_MANAGERS
    src = {}

    # 13F
    managers = []
    for m in watch:
        try:
            res = manager_fi(m, isin_map, by_name) if m.get("fi") else manager_13f(m, cache); managers.append(res)
            log(f"  13F {res['n']}: " + (res.get("err") or f"{res.get('period')} ({res.get('n_pos')} positioner, {res.get('value_musd')} MUSD, {len(res.get('events', []))} händelser)"))
        except Exception as e:
            managers.append({"n": m["n"], "cik": m.get("cik"), "err": str(e)[:80]}); log(f"  13F {m['n']}: FEL {str(e)[:80]}")
    json.dump(cache, open(CUSIP_CACHE, "w", encoding="utf-8"), separators=(",", ":"))
    src["13F"] = {"ok": sum(1 for m in managers if not m.get("err") and not m.get("fi")), "n": sum(1 for m in managers if not m.get("fi"))}
    if any(m.get("fi") for m in managers): src["FI"] = {"ok": sum(1 for m in managers if m.get("fi") and not m.get("err")), "n": sum(1 for m in managers if m.get("fi"))}

    # 13D/13G
    try:
        f13, err = filings_13dg(S); src["13DG"] = {"ok": err is None, "n": len(f13), "err": err}
    except Exception as e:
        f13 = prev.get("filings13") or []; src["13DG"] = {"ok": False, "n": len(f13), "err": str(e)[:80]}; log("  13D/13G FEL", e)

    # ARK
    try:
        hold, err = ark_holdings()
        prev_ark = prev.get("ark_hold") or {}
        trades = ark_trades(hold, prev_ark) if hold else []
        src["ARK"] = {"ok": not err, "n": len(trades), "err": ("fonder utan fil: " + ", ".join(err)) if err else None, "asof": next((v["asof"] for v in hold.values() if v.get("asof")), None)}
        log(f"  ARK: {len(hold)} fonder, {len(trades)} förändringar mot förra filen" + (f", saknar {err}" if err else ""))
        ark_hold = {k: v for k, v in hold.items()} if hold else prev_ark
        for k, v in prev_ark.items(): ark_hold.setdefault(k, v)
    except Exception as e:
        trades = []; ark_hold = prev.get("ark_hold") or {}; src["ARK"] = {"ok": False, "n": 0, "err": str(e)[:80]}; log("  ARK FEL", e)

    # FI insyn
    try:
        insyn = fi_insyn(S, by_name, isin_map); src["INSYN"] = {"ok": True, "n": len(insyn)}
    except Exception as e:
        insyn = prev.get("insyn") or []; src["INSYN"] = {"ok": False, "n": len(insyn), "err": str(e)[:80]}; log("  FI insyn FEL", e)
    # USA insyn (Form 4) – samma lista som FI:s
    try:
        us4 = form4_events(S) if FORM4_QUEUE else []
        src["FORM4"] = {"ok": bool(FORM4_QUEUE), "n": len(us4), "err": None if FORM4_QUEUE else "inga Form 4 i kön (13D/13G-steget misslyckades?)"}
        insyn = sorted(insyn + us4, key=lambda e: e["date"], reverse=True)
    except Exception as e:
        src["FORM4"] = {"ok": False, "n": 0, "err": str(e)[:80]}; log("  Form 4 FEL", e)

    # per ticker – det appen korsar mot topp 20 och portföljer
    by = {}
    def add(t, e):
        if t and t in S: by.setdefault(t, []).append(e)
    for m in managers:
        for e in m.get("events", []):
            if e["kind"] in ("ny", "ökat", "minskat", "ut"): add(e["t"], {"src": "FI" if m.get("fi") else "13F", "who": m["n"], "kind": e["kind"], "date": m.get("filed"), "w": e["w"]})
    for e in f13: add(e["t"], {"src": "13DG", "who": e.get("who") or e["form"], "kind": "anmälan ≥ 5 %", "date": e["date"], "form": e["form"]})
    for e in trades: add(e["t"], {"src": "ARK", "who": e["fund"], "kind": e["kind"], "date": e["date"], "d": e["d"], "w": e["w"]})
    for e in insyn: add(e["t"], {"src": "INSYN", "who": e["who"], "kind": e["kind"], "date": e["date"], "amt": e["amt"], "ccy": e["ccy"]})

    # ARK:s fonder som egna "investerare" med innehav och dagens rörelser
    funds = []
    for fund, v in (ark_hold or {}).items():
        hl = sorted([{"t": t, "n": x["n"], "w": round(x["w"], 2), "sh": x["sh"]} for t, x in (v.get("h") or {}).items()], key=lambda e: -e["w"])
        m_ = re.match(r"(\d{1,2})/(\d{1,2})/(\d{4})", v.get("asof") or "")
        old = m_ and (TODAY - dt.date(int(m_.group(3)), int(m_.group(1)), int(m_.group(2)))).days > 10   # ARK:s fil uppdateras inte (ARKW/ARKF/ARKX hösten 2026)
        funds.append({"id": fund, "n": "ARK " + fund, "kind": "ark", "asof": v.get("asof"), "n_pos": len(hl), "holdings": hl[:60], "top3": hl[:3],
                      "events": [e for e in trades if e["fund"] == fund][:60], "stale": bool(old),
                      "note": "Filen på ark-funds.com har inte uppdaterats sedan dess – fonden räknas inte i signalerna" if old else None})
    for m in managers: m["id"] = f"m{m.get('cik') or m['n']}"; m["kind"] = "fi" if m.get("fi") else "13f"
    # konsensus: aktier där flera investerare gjort samma sak (13F senaste rapport, ARK senaste dag, 13D/13G)
    cons = {}
    def c_add(t, who, side, date):
        if not t or t not in S: return
        c = cons.setdefault(t, {"t": t, "buy": [], "sell": [], "last": ""})
        (c["buy"] if side == "buy" else c["sell"]).append(who); c["last"] = max(c["last"], date or "")
    for m in managers:
        if m.get("stale"): continue
        for e in m.get("events", []):
            if e["kind"] in ("ny", "ökat"): c_add(e["t"], m["n"], "buy", m.get("filed"))
            elif e["kind"] in ("minskat", "ut"): c_add(e["t"], m["n"], "sell", m.get("filed"))
    stale_funds = {f["id"] for f in funds if f.get("stale")}
    for e in trades:
        if e["fund"] not in stale_funds: c_add(e["t"], "ARK " + e["fund"], "buy" if e["kind"] == "köp" else "sell", e["date"])
    for e in f13: c_add(e["t"], e.get("who") or e["form"], "buy", e["date"])
    consensus = sorted(cons.values(), key=lambda c: (-(len(c["buy"]) + len(c["sell"])), c["last"]), reverse=False)
    consensus = sorted(consensus, key=lambda c: -(len(set(c["buy"])) + len(set(c["sell"]))))[:60]
    out = {"updated": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "sources": src,
           "managers": managers, "funds": funds, "consensus": consensus, "filings13": f13[:200], "ark": trades[:300], "ark_hold": ark_hold, "insyn": insyn[:1500],
           "byTicker": by, "own_hits": sorted(t for t in own if t in by)}
    json.dump(out, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    log(f"Skrev {OUT}: {len(by)} aktier i universumet med radarhändelser, egna träffar: {out['own_hits']}")

def probe_filings(arg):
    """Diagnos: alla 13F-relaterade filings för ett CIK eller namn (diagnos.yml)."""
    cik = int(arg) if arg.isdigit() else resolve_cik(arg, None)
    r = sec_get(f"https://data.sec.gov/submissions/CIK{int(cik):010d}.json")
    j = r.json(); rec = j["filings"]["recent"]
    print(j.get("name"), cik)
    for i in range(len(rec["form"])):
        if "13F" in rec["form"][i]:
            print(f"  {rec['form'][i]:10s} inlämnad {rec['filingDate'][i]} period {rec.get('reportDate', [''] * 999)[i]} {rec['accessionNumber'][i]}")


# ---- FI:s kvartalsvisa fondinnehav (svenska värdepappersfonder) – sond 2026-12-30, ärende #8 ----
FI_FUNDS_URL = "https://fi.se/en/our-registers/quarterly-fund-holdings"

def fi_fund_files():
    """Lista FI:s zip-filer (nyaste först) ur registersidan."""
    r = requests.get(FI_FUNDS_URL, headers={"User-Agent": UA["User-Agent"]}, timeout=60); r.raise_for_status()
    names = sorted(set(re.findall(r"Fondinnehav[_ ](\d{4})Q(\d)[_ ]([\d-]+ [\d.]+)\.zip", r.text)), reverse=True)
    out = []
    for y, q, ts in names:
        fn = f"Fondinnehav_{y}Q{q}_{ts}.zip"
        out.append({"year": int(y), "q": int(q), "fn": fn, "url": "https://fi.se/FondInnehavLista/download?filnamn=" + requests.utils.quote(fn)})
    return out

def fi_fund_probe(needle="Chelverton"):
    import zipfile
    files = fi_fund_files()
    log(f"FI fondinnehav: {len(files)} filer; nyaste {files[:3]}")
    if not files: return
    r = requests.get(files[0]["url"], headers={"User-Agent": UA["User-Agent"]}, timeout=180); r.raise_for_status()
    z = zipfile.ZipFile(io.BytesIO(r.content)); names = z.namelist()
    log(f"  {files[0]['fn']}: {len(r.content)} byte, {len(names)} poster; exempel {names[:5]}")
    hits = [n for n in names if needle.lower() in n.lower()]
    log(f"  filnamn med '{needle}': {hits[:10]}")
    cand = hits or names[:1]
    for n in cand[:2]:
        raw = z.read(n); txt = None
        for enc in ("utf-8-sig", "utf-16", "cp1252"):
            try: txt = raw.decode(enc); break
            except Exception: pass
        log(f"  --- {n} ({len(raw)} byte) ---"); print((txt or "")[:4000])
    if not hits:
        # sök i innehållet
        found = []
        for n in names:
            try: raw = z.read(n)
            except Exception: continue
            if needle.lower().encode() in raw.lower() or needle.lower().encode("utf-16-le") in raw.lower():
                found.append(n)
                if len(found) >= 5: break
        log(f"  filer vars innehåll nämner '{needle}': {found}")
        for n in found[:1]:
            raw = z.read(n); txt = None
            for enc in ("utf-8-sig", "utf-16", "cp1252"):
                try: txt = raw.decode(enc); break
                except Exception: pass
            i = (txt or "").lower().find(needle.lower()); print((txt or "")[max(0, i - 3000):i + 3000])


def fi_fund_test():
    """Provkör FI-fonderna i radar_watch.json utan att skriva radar.json."""
    S, by_name, isin_map = load_universe()
    watch = jload("radar_watch.json", {}).get("managers") or []
    for m in [x for x in watch if x.get("fi")]:
        res = manager_fi(m, isin_map, by_name)
        if res.get("err"): log(f"FI {m['n']}: FEL {res['err']}"); continue
        log(f"FI {res['n']} ({res.get('fund_isin')}): period {res['period']}, publicerad {res['filed']}, {res['n_pos']} positioner, {res['value_musd']} MSEK, kassa {res.get('cash_pct')} %, {len(res['events'])} händelser, omatchade tickers {res.get('unmapped', 0)}")
        log("  topp: " + "; ".join(f"{h['t'] or '?'} {h['n'][:22]} {h['w']} % ({h['kind']})" for h in res["holdings"][:12]))
        log("  händelser: " + "; ".join(f"{e['kind']} {e['t'] or e['n'][:18]} {e['w']} %" for e in res["events"][:20]))
        if res.get("shorts"): log("  korta: " + "; ".join(f"{x['t'] or x['n'][:18]} {x['w']} %" for x in res["shorts"][:12]))
        miss = [h["n"] for h in res["holdings"] if not h["t"]]
        if miss: log("  omatchade: " + "; ".join(miss[:15]))

if __name__ == "__main__":
    if "--filings" in sys.argv: probe_filings(sys.argv[sys.argv.index("--filings") + 1])
    elif "--fitest" in sys.argv: fi_fund_test()
    elif "--fiprobe" in sys.argv: fi_fund_probe(sys.argv[sys.argv.index("--fiprobe") + 1] if len(sys.argv) > sys.argv.index("--fiprobe") + 1 else "Chelverton")
    else: main()
