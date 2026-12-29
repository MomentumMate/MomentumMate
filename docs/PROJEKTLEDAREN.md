# Projektledarkedjan (DESIGN_3.0 § 12, byggd 2026-12-29; direkt driftsättning sedan 2026-12-29 kväll)

Ägaren håller in *MomentumMate* i sidhuvudet → arket **Till projektledaren** (Fel / Ändring / Önskemål, text, upp till fyra skärmdumpar) → ett GitHub-ärende med etiketten `projektledaren` (+ `bug`/`change`/`wish`), bilderna i `issues/`, sida och appversion i texten.

En **schemalagd Claude-uppgift** ("MomentumMate projektledaren", fyra gånger per dygn) gör sedan följande, ärende för ärende:

1. Läser öppna ärenden med `projektledaren` som saknar `pågår`, `fråga` och `driftsatt` (ärenden med `kvittens` är undantagsfall, se 6b). **Läser dessutom alla öppna ärenden utan etikett** och tar med dem vars text slutar med "Från appen (Till projektledaren)" – GitHub släpper etiketterna tyst när ägarens token saknar push-rättighet (hände 29 dec, #4/#5) – och sätter då `projektledaren` + typen ur rubriken (`[Fel]` → `bug`, `[Ändring]` → `change`, `[Önskemål]` → `wish`) innan arbetet börjar. Ärenden med `fråga` tas upp igen bara när ägaren skrivit ett nytt svar efter FRÅGA-kommentaren. Inget ärende → bara loggraden (punkt 8).
2. Sätter `pågår`. Läser ärendet och bilderna. Läser `CLAUDE.md`, `docs/HANDBOK.md`, `SPEC.md`, `STATUS.md` (läsordningen).
3. **Får inte**: ändra en regel i SPEC § 1–10 eller beslutsmotorn (autoPlan, rankMap, profileFor, calc, tradeCost …) utan test med beslutsregel; röra hemligheter, workflows som skriver till main (scan, datacheck, radar, analysts, news, daytrade …), eller ägarens portföljdata. Kräver ärendet något sådant, eller är det oklart: kommentar som börjar med `FRÅGA:` och etiketten `fråga` i stället för `pågår`. Ägaren svarar i ärendet; nästa körning läser svaret.
4. Bygger ändringen på grenen `pl/<nummer>` från `main` (flera ärenden i samma körning byggs **ovanpå varandra** – pl/A från main, pl/B från pl/A … – så att varje gren innehåller allt som ska i drift): bumpar `APPV` (nästa bokstav på dagens datum; efter `z` följer `aa`, `ab` …), syntaxkontroll (`node -e` över script-blocken), smoke i Playwright om möjligt, pushar grenen. Paritetstestet körs av Actions på `pl/**` – väntar på grönt (`gh run list --branch pl/N`, `gh run watch`). Rött → rättar eller lämnar `FRÅGA:`.
5. Skriver i `STATUS.md` (och `docs/STATUS.md`) på grenen en rad om ändringen (version, vad, ärendenummer).
6. **Tar ändringen i drift direkt** (ägarens beslut 2026-12-29 kväll: "framtida instruktioner till projektledaren skall göras direkt och kvitteras"): `git checkout main && git pull --rebase && git merge --ff-only pl/N` (går inte fast-forward: merge med main, syntaxkontroll igen, vänta på grönt paritetstest på main) och pushar main. Grenen `pl/N` lämnas kvar som spår. Kommenterar sedan ärendet med en kvittens i exakt denna form:

       KVITTENS: <en eller två meningar om vad som ändrats och hur det testats>
       gren: pl/<nummer>
       version: <APPV>
       i drift: ja

   byter etiketten `pågår` mot `driftsatt` och **stänger ärendet**. Workflow `push.yml` skickar då notisen "Projektledaren: #N i drift – ladda om appen" (typ Projektledaren).

   6b. *Undantag – ändring som ägaren bör se innan den går i drift* (större gränssnittsförändring som ärendet inte beskriver entydigt, eller när paritetstestet inte kan köras): kvittens utan raden "i drift", etiketten `kvittens`, ärendet lämnas öppet. Modulen **PROJEKTLEDAREN** på Hem visar då *Ta i drift* / *Visa ändringen* / *Avvisa* som förut, och notisen säger "klart – tryck Ta i drift". Normalfallet är punkt 6.
7. Är ärendet bara en fråga (ingen ändring att bygga): svar i en kommentar som börjar med `KVITTENS:`, etiketten `driftsatt`, ärendet stängs (notis går ut).
8. Loggen över körningar: varje körning skriver en rad i `pl-log.md` på grenen `pl-log` (tid, antal ärenden, vad som gjordes), så att kedjan kan följas utan att öppna uppgiften.

Historik: 29 dec 19.23 (första körningen) kvitterades #1, #2, #4 med etiketten `kvittens` och ägaren tog dem i drift; därefter beslutade ägaren om direkt driftsättning.
