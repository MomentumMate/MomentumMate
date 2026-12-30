"""push.py – webbpush från GitHub Actions (DESIGN_3.0 § 12, 2026-12-29).

Prenumerationerna ligger i Actions-variabeln PUSH_SUBS (inte publik): JSON-lista av
  {"sub": {"endpoint", "keys": {"p256dh", "auth"}}, "pref": {"drift": true, "provning": true, "pl": true, "news": false}, "ua": "...", "t": "ISO"}
VAPID: publik nyckel här i filen och i appen, privat nyckel i hemligheten VAPID_PRIVATE (läggs av ägaren i GitHub).

Användning:  python push.py <typ> ["rubrik" "text" [url]]
  drift     – röd datakontroll / misslyckad skanning (rubrik och text ges av anropet)
  provning  – påminnelse fem dagar före månadens sista dag; avgör själv om det är dags (ingen text behövs)
  pl        – kvittens från projektledaren (rubrik, text, url ges av anropet)
  news      – nyheter om innehav: python push.py news gammal.json ny.json  (LIVE_WATCH ur miljön)
  test      – provnotis till alla prenumeranter
Ogiltiga prenumerationer (404/410) tas bort ur variabeln om GITHUB_TOKEN har actions:write.
Ingen e-postadress skickas: VAPID-subjektet är appens adress."""
import os, sys, json, datetime as dt, calendar, urllib.request

VAPID_PUBLIC = "BIQ8hTDHAw4t96DjMnd8ZPQj0cI44Yd1el9C7_KOYAh1uN_NmaSQGf9bhYheeDV9RsG_KXAqGPdLhV31FwvHgyw"
SUBJECT = "https://momentummate.github.io"  # VAPID-kontakt: bara värdnamn (py_vapid tillåter ingen sökväg); ingen e-post
TYPES = ("drift", "provning", "pl", "news", "test")

def _subs():
    raw = os.environ.get("PUSH_SUBS", "").strip()
    if not raw or raw == "-": return []
    try: v = json.loads(raw)
    except Exception: return []
    return v if isinstance(v, list) else []

def _save_subs(subs):
    tok, repo = os.environ.get("GITHUB_TOKEN"), os.environ.get("GITHUB_REPOSITORY")
    if not tok or not repo: return
    body = json.dumps({"name": "PUSH_SUBS", "value": json.dumps(subs, separators=(",", ":")) or "-"}).encode()
    req = urllib.request.Request(f"https://api.github.com/repos/{repo}/actions/variables/PUSH_SUBS", data=body, method="PATCH",
                                 headers={"Authorization": f"Bearer {tok}", "Accept": "application/vnd.github+json", "Content-Type": "application/json"})
    try: urllib.request.urlopen(req, timeout=20)
    except Exception as e: print("  kunde inte uppdatera PUSH_SUBS:", e)

def send(kind, title, body, url="./", extra=None):
    if kind not in TYPES: raise SystemExit(f"okänd typ {kind}")
    key = os.environ.get("VAPID_PRIVATE", "").strip()
    subs = _subs()
    if not subs: print("push: inga prenumeranter"); return 0
    if not key: print("push: VAPID_PRIVATE saknas – ingen notis skickad"); return 0
    from pywebpush import webpush, WebPushException
    payload = json.dumps({"title": title, "body": body[:300], "url": url, "tag": kind, **({"items": extra["items"]} if extra and extra.get("items") else {})}, ensure_ascii=False)
    sent, keep, changed = 0, [], False
    for s in subs:
        pref = s.get("pref") or {}
        if kind != "test" and not pref.get(kind, kind != "news"):
            keep.append(s); continue
        try:
            webpush(subscription_info=s["sub"], data=payload, vapid_private_key=key, vapid_claims={"sub": SUBJECT}, ttl=6 * 3600)
            sent += 1; keep.append(s)
        except WebPushException as e:
            code = getattr(e.response, "status_code", None)
            if code in (404, 410): print("  prenumeration borta (", code, ") – tas bort"); changed = True
            else: print("  push-fel:", code, str(e)[:120]); keep.append(s)
        except Exception as e:
            print("  push-fel:", str(e)[:120]); keep.append(s)
    if changed: _save_subs(keep)
    print(f"push {kind}: {sent} skickade av {len(subs)}")
    return sent

def provning():
    """Fem dagar före månadens sista kalenderdag (prövningen räknas på månadens sista stängning, SPEC § 10)."""
    today = dt.date.today()
    last = calendar.monthrange(today.year, today.month)[1]
    if last - today.day != 5: print(f"provning: inte i dag ({today}, sista {last})"); return 0
    m = ["januari","februari","mars","april","maj","juni","juli","augusti","september","oktober","november","december"][today.month-1]
    return send("provning", "Månadsprövning om fem dagar", f"Prövningen räknas på stängningen {last} {m}. Kontrollera innehav och kassa i appen.", "./#/portfolio")

def news(old_path, new_path):
    watch = [t.strip() for t in os.environ.get("LIVE_WATCH", "").replace(";", ",").split(",") if t.strip() and t.strip() != "-"]
    if not watch: print("news: LIVE_WATCH tom"); return 0
    def load(p):
        try: return json.load(open(p, encoding="utf-8")).get("news", {}) or {}
        except Exception: return {}
    old, new = load(old_path), load(new_path)
    fresh = []
    for t in watch:
        prev = max([x.get("ts", 0) for x in old.get(t, [])] + [0])
        for x in new.get(t, []):
            if x.get("ts", 0) > prev and x.get("h"): fresh.append((t, x))
    if not fresh: print("news: inget nytt om innehaven"); return 0
    fresh.sort(key=lambda a: -a[1].get("ts", 0))
    t0, x0 = fresh[0]
    title = f"{t0.split('.')[0]}: {x0['h'][:80]}"
    body = x0.get("src", "") + (f" · +{len(fresh)-1} till om dina innehav" if len(fresh) > 1 else "")
    # artiklarna följer med (högst 8, korta fält – webbpush tillåter ca 4 kB) så att appen kan visa dem i Mate → Notiser
    items = [{"t": t, "h": (x.get("h") or "")[:120], "src": (x.get("src") or "")[:30], "u": (x.get("u") or "")[:400], "ts": x.get("ts", 0)} for t, x in fresh[:8]]
    return send("news", title, body, "./#/mate/notiser", {"items": items})

if __name__ == "__main__":
    a = sys.argv[1:]
    if not a: raise SystemExit(__doc__)
    k = a[0]
    if k == "provning": provning()
    elif k == "news": news(a[1], a[2])
    elif k == "test": send("test", "MomentumMate", a[1] if len(a) > 1 else "Notiserna fungerar.", "./")
    else: send(k, a[1] if len(a) > 1 else "MomentumMate", a[2] if len(a) > 2 else "", a[3] if len(a) > 3 else "./")
