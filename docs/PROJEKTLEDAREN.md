# Projektledarkedjan (DESIGN_3.0 § 12, byggd 2026-12-29)

Ägaren håller in *MomentumMate* i sidhuvudet → arket **Till projektledaren** (Fel / Ändring / Önskemål, text, upp till fyra skärmdumpar) → ett GitHub-ärende med etiketten `projektledaren` (+ `bug`/`enhancement`/`question`), bilderna i `issues/`, sida och appversion i texten.

En **schemalagd Claude-uppgift** ("MomentumMate projektledaren", fyra gånger per dygn) gör sedan följande, ärende för ärende:

1. Läser öppna ärenden med `projektledaren` som saknar `kvittens`, `pågår`, `fråga` och `driftsatt`. **Läser dessutom alla öppna ärenden utan etikett** och tar med dem vars text slutar med "Från appen (Till projektledaren)" – GitHub släpper etiketterna tyst när ägarens token saknar push-rättighet (hände 29 dec, #4/#5) – och sätter då `projektledaren` + typen ur rubriken (`[Fel]` → `bug`, `[Ändring]` → `change`, `[Önskemål]` → `wish`) innan arbetet börjar. Inget ärende → avslutar.
2. Sätter `pågår`. Läser ärendet och bilderna. Läser `CLAUDE.md`, `docs/HANDBOK.md`, `SPEC.md`, `STATUS.md` (läsordningen).
3. **Får inte**: ändra en regel i SPEC § 1–10 eller beslutsmotorn (autoPlan, rankMap, profileFor, calc, tradeCost …) utan test med beslutsregel; röra hemligheter, workflows som skriver till main, eller ägarens portföljdata. Kräver ärendet något sådant, eller är det oklart: kommentar som börjar med `FRÅGA:` och etiketten `fråga` i stället för `pågår`. Ägaren svarar i ärendet; nästa körning läser svaret.
4. Bygger ändringen på grenen `pl/<nummer>` från `main`: bumpar `APPV` (nästa bokstav på dagens datum), syntaxkontroll (`node -e` över script-blocken), smoke om möjligt, pushar grenen. Paritetstestet körs av Actions på `pl/**` – väntar på grönt (`gh run list --branch pl/N`). Rött → rättar eller lämnar `FRÅGA:`.
5. Skriver i `STATUS.md` på grenen en rad om ändringen (version, vad, ärendenummer).
6. Kommenterar ärendet med en kvittens i exakt denna form:

       KVITTENS: <en eller två meningar om vad som ändrats och hur det testats>
       gren: pl/<nummer>
       version: <APPV>

   byter etiketten `pågår` mot `kvittens` och **lämnar ärendet öppet**. Workflow `push.yml` skickar då en notis (typ Projektledaren).
7. Ägaren ser modulen **PROJEKTLEDAREN** överst på Hem (kräver token): *Ta i drift* kopierar `index.html` (och `sw.js`/`push.py` om de ändrats) från grenen till `main`, kommenterar, byter etikett till `driftsatt` och stänger ärendet; *Visa ändringen* öppnar ärendet; *Avvisa* stänger med kommentaren `AVVISAD av ägaren: …`.

Regel i första versionen: kvittens betyder "gjord och testad, väntar på godkännande" – ägaren tar versionen i drift. Automatisk driftsättning övervägs först när kedjan visat sig hålla.

Loggen över körningar: varje körning skriver en rad i `pl-log.md` på grenen `pl-log` (tid, antal ärenden, vad som gjordes), så att kedjan kan följas utan att öppna uppgiften.
