# MomentumMate – handbok

**Version 2026-12-29. 3.0 (DESIGN_3.0 § 11, steg 0–9) är byggd; detta dokument beskriver appen som den ser ut efter ombyggnaden.**
Läsordning inför varje nytt utvecklingssteg: `docs/HANDBOK.md` (detta dokument) → `SPEC.md` (regelverket, facit) → `STATUS.md` (läget just nu) → `TESTPLAN_2.0.md`/`TESTPLAN_3.0.md` (prövade och planerade tester). Designen för 3.0 står i `DESIGN_3.0.md` (claude.ai-projektet); kedjan för ärenden från appen i `docs/PROJEKTLEDAREN.md`.
Samma fyra dokument ligger i claude.ai-projektet *MomentumMate* (mappen `claude/`) och i repots rot/`docs/`. Repot är sanningen för kod; projektet är sanningen för beslut.

---

## 1. Vad MomentumMate är

MomentumMate är en **regelstyrd momentumstrategi för aktier med en iPhone-app som beslutsstöd**, byggd oktober–november 2026 av Helene (ägare, fattar alla beslut om strategi och handel) och Claude (bygger, testar, dokumenterar).

Verktyget består av tre lager:

1. **Strategin** – modell 2.0, en månadsvis momentumrotation över ca 2 300 aktier i Norden, USA och Europa. Varje regel som kan påverka ett köp eller en försäljning är validerad i ett tioårigt backtest och står i `SPEC.md` med körning och datum. Allt annat är information.
2. **Datamaskineriet** – Python-skript som körs i GitHub Actions: skanning av hela universumet tre gånger per dag, daglig datakontroll, daglig institutionell radar och analytikerdata, intradagskurser när jobbet startas, backtest på beställning. Resultaten publiceras som JSON-filer i GitHub-repot `MomentumMate/MomentumMate`.
3. **Appen** – en enda fil, `index.html`, som körs som webbapp på GitHub Pages (`momentummate.github.io/MomentumMate/`) och läggs på hemskärmen i iPhone. Den läser JSON-filerna, håller portföljerna lokalt i telefonen och räknar ut förslaget enligt SPEC. Ingen server, inget konto, ingen databas – all portföljdata ligger i telefonens localStorage (export/import finns).

Det appen **gör**: rankar universumet, visar vilka av dina innehav som klarar hållregeln, räknar ut hela månadsprövningen (sälj, likavikta, köp) i kronor och antal, loggar varje rad och följer upp avkastningen mot modellportföljen och index. Det appen **inte gör**: handlar. Varje order läggs för hand hos mäklaren och registreras sedan i appen.

Handelsrytm: **en gång i månaden**, på månadens sista stängning räknas förslaget; hela listan handlas nästa handelsdag. Däremellan tittar man hur ofta man vill men agerar inte.

---

## 2. Arkitektur

### 2.1 Komponenter (allt i repots rot)

| Fil | Roll |
|---|---|
| `index.html` | Hela appen (HTML + CSS + JS, ~4 000 rader efter städningen i steg 0). Versionssträng `APPV` (t.ex. `2026-12-29-x`); appen jämför mot startsidan och visar "Ny version" i varningsraden på Hem. |
| `sw.js` | Service worker (steg 9): nätet först, sparar senaste lyckade app och datafiler för läget utan nät; visar webbpush-notiser, sparar dem i IndexedDB (Mate → Notiser) och öppnar appen på rätt sida. |
| `push.py` | Webbpush från Actions (pywebpush): typerna drift / provning / pl / news / test; prenumerationer i Actions-variabeln `PUSH_SUBS`, privat VAPID-nyckel i hemligheten `VAPID_PRIVATE`, publik nyckel i appen. Kontakt (`sub`) är bara värdnamnet `https://momentummate.github.io` – ingen e-post. |
| `nasdaq100.txt` | Egen Nasdaq-100-lista (2026-12-29): läses när Nasdaq API inte svarar från GitHub (övriga gratiskällor blockerar Actions). Uppdateras vid Nasdaqs omläggningar; en ticker per rad. |
| `docs/PROJEKTLEDAREN.md` | Instruktionen för den schemalagda projektledaruppgiften (ärenden från appen → gren `pl/N` → direkt i drift → kvittens med notis). |
| `scanner.py` | Skanningen: hämtar listor och kurser, räknar poäng, bygger `data.json`, kurshistorik per aktie (gren `hist`), daghandelslista och live-kurser (gren `live`). |
| `backtest.py` | Backtestet (10 år, EODHD, P3-basis). Strategitester via `--strat`, paritetstest mot appen via `--tie`/`--parity`. |
| `datacheck.py` | Daglig datakontroll → `datacheck.json`/`.md`. Rött = spärr i appen. |
| `radar.py` | Institutionell radar (13F, 13D/G, ARK, FI-insyn, SEC Form 4, **svenska fonder ur FI:s kvartalsvisa fondinnehav** sedan 2026-12-30) → `radar.json`, `cusip_map.json` (även ISIN-uppslag). |
| `analysts.py` | Riktkurser och upp-/nedgraderingar (Yahoo) för hela universumet → `analysts.json`, historik i `analysts_hist.json`. |
| `parity_test.js` | Kör appens förslagsmotor och en oberoende referens skriven från SPEC på samma data; röd körning = appen avviker från SPEC. |
| `SPEC.md`, `TESTPLAN_2.0.md`, `TESTPLAN_3.0.md`, `STATUS.md`, `docs/HANDBOK.md` | Dokumentationen; speglas i claude.ai-projektets mapp `claude/` (där även `DESIGN_3.0.md`). |
| `holdings.txt` | Aktier som ska finnas i universumet även om de inte fångas av någon indexlista. |
| `markets_extra.json` | Egna börser/bevakningslistor som ägaren lagt till i appen. |
| `radar_watch.json` | Förvaltarna radarn skuggar (24 st), redigeras i appen. |
| Actions-variabeln `LIVE_WATCH` | Alla portföljers innehav (tickers, komma-separerade), skrivs av appen; styr vilka aktier live-jobbet och analytikerjobbet hämtar. Ersatte den publika filen `live_watch.json` 2026-11-24 (säkerhet). |
| `lists_cache.json`, `lookup.json`, `cusip_map.json` | Cacher (indexlistor med valuta/ISIN, uppslag, CUSIP→ticker). |

### 2.2 Datafiler appen läser

| Fil (gren) | Innehåll | Uppdateras |
|---|---|---|
| `data.json` (main) | Alla aktier: kurs, poäng `sc2`, Clenow `cl`, trendkvalitet `tq`, överhettning `heat`, avstånd till SMA200 `d200`, 12-1, SMA50/200, RSI, ATR, omsättning, valuta `ccy`, sektor `sec`, börsvärde `mc`, likviditetsflagga `liqok`, daghandelsfält; rankning per marknad; växelkurser `fx`; indexserier `idx` (OMXSPI, MSCI World via URTH, USD/SEK, 5 år); statistik. | Skanning 3×/dag |
| `h/<ticker>.json` (hist) | Kurshistorik per aktie: 2 år dagligen (OHLCV), 5 år, dagens 5-minutersstaplar (`1d`), senaste veckan (`1w`). | Skanning |
| `daytrade.json` (live) | Live-kurser (`quotes`), dagens 5-minutersstaplar (`intra`) för portföljinnehav + bevakning + topp 20 + kandidater, daghandelskandidater. | Live-jobbet (startas från appen; GitHub kör schemat sporadiskt) |
| `datacheck.json` (main) | Datakontrollens utfall per aktie och marknad. | Varje natt efter handelsdag |
| `radar.json` (main) | Radar. | Varje morgon |
| `analysts.json`, `analysts_hist.json` (main) | Riktkurser för hela universumet (prioriterade dagligen, resten roterande, `asof`), riktkursändring per analyshus 30 d (`pt30`); historik i `_hist`. | Varje morgon (`analysts.yml`) |
| `news.json` (news) | Nyhetsflöde (RSS + Google News) för marknad och innehav: `feed` = 80 marknadsartiklar där svenska källor garanteras 30 platser (2026-12-29; skanningens 120-lista garanterar 40), `news` = per aktie. | Var 15:e minut |

### 2.3 GitHub Actions (Python 3.13)

GitHub kör schemalagda jobb timmar sent eller inte alls. Därför har de viktiga jobben **många reservtider och en grind** som släpper igenom en körning per pass. Uteblir ändå en skanning (hela måndagen 23 nov) startar **appen** den själv när den öppnas – om senaste skanningen är äldre än senaste passet med mer än 50 minuter (kräver GitHub-token, högst var 90:e minut). En skanning kan också startas genom att ändra `.github/scan_request.txt`:

| Workflow | Schema | Grind |
|---|---|---|
| `scan.yml` | 12 körtider | En körning per pass: 12:30, 14:15, 21:30 UTC (Norden-stängning, USA-öppning, USA-stängning) + ikapp-körning nattetid när < 80 % av en marknad har senaste stängningen. Konfliktsäker commit. Startar datakontrollen om den blir röd. |
| `datacheck.yml` | 6 körtider | En per dygn, natten efter handelsdag. |
| `radar.yml` | 4 körtider | En per dygn. Kör `radar.py`. Kräver hemligheten `RADAR_CONTACT` (SEC kräver kontakt i User-Agent). |
| `analysts.yml` | 4 körtider | En per dygn (2026-11-23). `analysts.py`: prioriterade + 600 roterande; ändring av `.github/analysts_request.txt` ger fyllnadskörning av hela universumet. |
| `test3.yml` | vid ändring av `.github/test3_request.txt` | Strategitester 3.0 parallellt; resultat på grenarna `test3-<namn>`. |
| `daytrade.yml` | var 5:e min 12–21 UTC (i praktiken 1–2 ggr/dag) | Startas från appen ("Hämta dagens staplar"). |
| `news.yml` | var 15:e min | Pushar nya nyheter om innehav (typen Nyheter, av som standard) genom att jämföra med föregående `news.json`. |
| `push.yml` | vid etiketten `driftsatt` eller `kvittens` på ett ärende; manuell | Kvittensnotis från projektledaren; manuell provnotis (Inställningar → Notiser → Provnotis). |
| `backtest.yml` | manuell | Val `strat` (gap/breadth/sector/invvol/all), parametrar; timeout 300 min. Resultat i loggen (facit) och `backtest.json` på gren `backtest`. |
| `parity.yml` | vid ändring av index.html, parity_test.js, SPEC.md, data.json – på `main` och på projektledarens grenar `pl/**` | Röd = appen avviker från SPEC. |
| `datacheck.yml` (tillägg 2026-12-29) | – | Pushar "Spärr och drift" när kontrollen blir röd och "Prövning" fem dagar före månadens sista dag. `scan.yml` pushar vid misslyckad skanning. |
| `diagnos.yml`, `lookup.yml` | manuell / från appen | Diagnos av tickers eller 13F-filer; uppslag av ny aktie. |

Appen kan starta skanning, live-jobb, datakontroll, radar och uppslag direkt (kräver GitHub-token i Inställningar). **Säkerhet (2026-11-24):** repot är publikt (krävs för gratis Pages) – koden, dokumenten och marknadsdata syns, inte portföljernas antal/belopp (bara i telefonen) eller hemligheterna. Tokenen ska vara fine-grained, bara detta repo, **Contents, Actions, Variables och Issues = Read and write** (Issues krävs för projektledarkedjan – utan den släpper GitHub etiketterna tyst och modulen på Hem kan inte visa kvittenser; upptäckt 2026-12-29), slutdatum ≤ 90 dagar; appen kontrollerar den (Inställningar → Kontrollera tokenen) och varnar 14 dagar före slutdatum. Säkerhetskopia: startsidan påminner när senaste export är äldre än 7 dagar; "Spara säkerhetskopia" (Inställningar) laddar ner en JSON-fil som läses in via *Importera backup* (portföljmenyn, eller KOM IGÅNG när appen är tom) – välj filen eller klistra in texten. **Viktigt:** hemskärmsappen har egen lagring; tas ikonen bort från hemskärmen försvinner portföljerna, token och nyckel – exportera först, importera efter, lägg in token/nyckel och slå på notiserna igen. Kontot ska ha tvåstegsverifiering, main skydd mot force-push/radering, och Secret scanning/Push protection ska vara på. Token används också för att skriva `holdings.txt`, `markets_extra.json`, `radar_watch.json` och `live_watch.json`.

### 2.4 Datakällor och deras gränser

| Källa | Används till | Begränsning |
|---|---|---|
| **EODHD** (betald plan) | Dagsstängningar hela universumet, symbollistor (valuta, ISIN), växelkurser | Intradag och fundamenta ingår inte. Nordiska stängningar kan släpa 1–3 timmar → 80 %-regeln. |
| **Yahoo** via yfinance | Indexlistor, kontroll mot EODHD, 5-minutersstaplar, riktkurser/graderingar | Stryper vid hela universumet; fungerar från Actions för urval (~30–120 bolag). |
| **Finnhub** (gratis) | Live-kurser i appen (nyckel i Inställningar) | Staplar är betalfunktion (403). |
| **SEC EDGAR** | 13F, 13D/G, Form 4 | User-Agent "Namn e-post" krävs; GitHub-domän avvisas. 13F släpar 45 dagar efter kvartal. |
| **OpenFIGI** | CUSIP → ticker | Cache i `cusip_map.json`. |
| **ARK** | Dagliga fondinnehav | ARKW/ARKF/ARKX-filerna på ark-funds.com uppdateras inte (märkta, utanför signalerna). |
| **FI insynsregistret** | Nordisk insyn (CSV-export, ISIN → ticker) | 14 dagar bakåt. |
| **FI kvartalsvisa fondinnehav** | Svenska värdepappersfonders innehav per kvartal (zip med XML per fond; Finserve Chelverton m.fl. i `radar_watch.json`, fältet `fi`) | Publiceras ca två månader efter kvartalsskiftet; bara långa aktiepositioner räknas. |
| **Google News/RSS** | Nyheter | – |

---

## 3. Strategin – modell 2.0 (sammanfattning av SPEC)

SPEC.md är facit; detta är sammanfattningen. Versionstabell: 1.0 (2026-11-04, 12-1 med tak 150) → **2.0 (2026-11-05, Clenow 120 d)**.

**Mål (§ 1).** Högsta tillväxt över tid med en regelstyrd strategi utan diskretionära bedömningar. Priset är djupa nedgångar (backtest −43 %, räkna med −50 %). Risknivån styrs av hur stor del av kapitalet som ligger i strategin, inte i modellen.

**Universum och data (§ 2).** Ca 2 300 aktier: OMXS/OMXC/OSE/OMXH, S&P 500/400/600, Nasdaq-100, Dow, ADR, STOXX 600 m.fl. Stängningskurser; signal på senaste stängning, tidigaste handel nästa dag. Minst tolv månaders historik. Likviditetsgolv: 20-dagars omsättning under 3 miljoner i handelsvalutan → poäng 0.

**Poäng 0–100 (§ 3).**
- Momentum 80 %: **Clenow-måttet** = årstaktad lutning i regression av ln(stängning) mot tid över 120 handelsdagar × R², uttryckt i procent, skalat 0–150 → 0–100.
- Trendkvalitet 20 %: kurs > SMA50 (30), kurs > SMA200 (30), SMA50 > SMA200 (20), SMA200 stigande (20).
- Överhettningsavdrag: upp till 25 poäng vid > 25 % på en månad och/eller RSI > 80.
- Lika poäng: högre Clenow; exakt lika: ticker i bokstavsordning. Bara aktier över SMA200 rankas som köpkandidater.
- 12-1 (kalendermånader) används i hållregeln och som information.

**Portföljstorlek (§ 4, § 8).** Kapital ≥ 161 000 kr: **20 innehav**, alla marknader, målvikt 5 %. Under: **kostnadsläge, 7 innehav, bara nordiska**, målvikt 14,3 %. Minsta rad 1 500 kr. Kapitalet räknas inklusive nytt kapital.

**Köp (§ 5).** Vid månadsskiftet, när det finns lediga platser: högst rankade i topp 20 (topp 7 i kostnadsläge) som inte ägs, i ren rankningsordning. Alla platser fylls; kassa placeras alltid om kandidater finns. Nytt kapital utan lediga platser fylls på till målvikt, lägst vikt först.

**Håll och sälj (§ 6).** Behåll så länge 12-1 > 0 **och** kurs > SMA200. Prövas en gång per månad på sista handelsdagens stängning; bryts ett villkor säljs hela innehavet. Mellan prövningarna ger ett brutet villkor bara ⏳. Rankningsplats, RSI, vinst, innehavstid, sektor påverkar inte.

**Likaviktning (§ 7).** Sista handelsdagen i mars/juni/september/december: innehav > 1,25 × målvikt minskas, < 0,75 × målvikt ökas (om hållregeln klaras). Inget tak per aktie mellan kvartalen.

**Nynoterade (§ 9).** Under tolv månaders historik: BEHÅLL "inget underlag", fylls inte på, får aldrig KÖP/ÖKA.

**Tidsregler (§ 10).** Räkna om en gång på månadsskiftets stängning; handla hela listan nästa dag (Norden förmiddag, USA efter 15:30). Räkna inte om flera gånger samma dag.

**Förväntan (§ 14).** Backtest 2015–2026: 42,8 % per år, Sharpe 1,20, Calmar 1,00, nedgång −43 %. Överlevnadsbias mätt (nedre gräns): 44 → 36 % när S&P 500-medlemmar bara får vara kandidater från inträdesdatum. **Räkna med hälften: 20–25 % per år, enskilda år −30 till +100 %, nedgång omkring −50 %.** Kraschfönster: 2.0 faller mindre i snabba nedgångar (2015–16, 2018), mer i utdragna (2022, våren 2025).

**Förkastat (§ 11), i korthet.** Stopp −15 %, band 10/30, daglig prövning, gapsäljning (tre gånger: #82, strat 2026-11-18), stå kvar genom krasch, rotation, trötta innehav, volatilitetsjusterat momentum som poäng, 6-1/3-1/blandat, volymbekräftelse, RSI/MACD-filter, fundamenta, sektortak, vikt efter styrka, jämnhet, vinstmål, tak per aktie, likviditetsgolv i kronor, Clenow 60/250 d, 15/25/30 innehav, riskbudget efter bredd, omvänd volatilitet.

**Paritet (§ 13, § 18).** Backtest och app ska göra samma sak; tabellen i § 18 listar varje punkt (fyllnad T+1, köptillfälle, 12-1 i kalendermånader, Clenow-fönster, likviditetsgolv, felkurser lagas). Paritetstestet körs automatiskt vid varje ändring. Kvar att harmonisera: avknoppningar.

---

## 4. Appens logik

### 4.1 Lagring och tillstånd
- `P.ps[]` – portföljer: innehav `h` (ticker, antal, GAV, datum), transaktioner `tx` (med courtage, valutakurs och belopp i kr sedan 2026-12-29; tak 2 000 rader), regler, plan (senaste förslaget), månads-/kvartalsmarkörer, kassauppgift, insättningar/uttag `flows`, **startpunkt `start`** (datum, innehavens värde, kassa – SPEC § 17), demo-objekt, logg.
- `P.snap` – dagliga ögonblicksbilder av värde per portfölj (grund för avkastning och riskpanel; kräver att appen öppnas regelbundet).
- `P.alloc` – kapital utanför strategin (allokeringsvyn).
- `Ui` – vyläge (flikar, öppna rader). Inställningar (avgifter, Finnhub-nyckel, GitHub-token, intro) i separata nycklar.
- Export/import av hela portföljdatat som JSON.

### 4.2 Beslutsmotorn
1. **Profil** (`profileFor`): kapital = portföljvärde + kassa att placera → fullt läge (20) eller kostnadsläge (7, nordiskt).
2. **Hållprövning** per innehav: 12-1 > 0 och kurs > SMA200 (ur `data.json`); nynoterade undantas. Öppet månadsfönster (dagen efter sista handelsdagen t.o.m. den 3:e; omräkning inom tio dagar) avgör om SÄLJ-rader skapas eller bara ⏳.
3. **Likaviktning** när kvartalsfönstret är öppet (inom 45 dagar): MINSKA/ÖKA mot band 0,75–1,25 × målvikt.
4. **Köp**: lediga platser fylls från rankningen (topp 20/7, ej ägda, ej sålda i samma förslag), belopp = målvikt × portföljvärde; nytt kapital utan platser → påfyllning.
5. **Förklaring per rad** (`explainRow`): SPEC-paragraf, poängdelar (Clenow → p, trendkvalitet → p, överhettning), hållvillkorens värden, plats, viktband.
6. **Spärr**: om datakontrollen är röd, inte körts natten efter senaste handelsdag, eller skanningen saknar senaste stängningen för en marknad (80 %-regeln räknad i appen) visas "FÖRSLAG EJ VALIDERAT – DATAPROBLEM".
7. Två knappar: **"Räkna om hela prövningen på dagens data"** (månadsskiftet) och **"Räkna om bara likaviktning och kassa"** (kvartal/nytt kapital).

### 4.3 Transaktionsloggen
Varje förslagsrad loggas när den räknas (status öppen) och följs till genomförd (antal, kurs, datum, courtage enligt avgiftsinställningen), delvis genomförd, avstådd (✕ + orsak) eller ersatt. Affärer utanför förslaget loggas som avvikelse. Loggen är det enda out-of-sample-underlaget. Avkastning: **med startpunkt** (SPEC § 17, 2026-12-29) räknas hela portföljen inkl. kassa från startdatumet – UTV = värde − startvärde − insatt netto, % tidsviktat med insättningar/uttag som brytpunkter, CAGR först efter 12 månader (dessförinnan visas åldern i dagar); kassan förs ur loggen. Utan startpunkt: tidsviktad ur ögonblicksbilderna, rensad för registrerade insättningar/uttag, ingen CAGR. Jämförs med OMXSPI och MSCI World i SEK och med demoportföljen. Logg-fliken visar dessutom **"Din avkastning (XIRR)"** – pengaviktad internränta över startpunkt, insättningar/uttag och slutvärde (efter 12 månader); den svarar på hur ägarens pengar förräntats, medan TWR svarar på hur strategin förvaltat kapitalet (TESTPLAN T16b). "Institutionellt stöd" fylls av radarn.

### 4.4 Demoportföljen
Ren modellportfölj utan avsteg: startkapital, placerar kassan själv vid nästa signal, utför varje order vid första skanning efter signalen till skanningens kurs med courtage (avgiftsinställningen) och slippage (0,05 % + 2 % × √(belopp/ADV), tak 3 %). Gör månadsprövning och likaviktning automatiskt. Räknas inte in i "Alla portföljer". Den är jämförelsenormen i loggen.

### 4.5 Avgifter och valuta
Avgiftsinställning: courtageplan (Avanza-nivåer m.fl.), växlingspåslag 0,266 % (uppmätt), minimicourtage 29 kr på utländska poster (grunden för 161 000-gränsen). Växelkurser från EODHD i `data.json`.

---

## 5. Funktioner i appen, vy för vy

### Hem (3.0, DESIGN § 5)
Ordning: **DRIFTSTATUS** (skanning · datakontroll · live på en rad: grönt OK eller rött kryss med åtgärden på raden under; orange kryss bara när datakontrollen inte körts ännu; (i) med flikarna Skanning/Datakontroll/Live; utan nät "INGEN KONTAKT · visar senast sparade") → varningsrad i orange, en i taget (token går ut · ny version · säkerhetskopia) → **PROJEKTLEDAREN** i undantagsfallet att en kvittens väntar på godkännande (Ta i drift / Visa ändringen / Avvisa) → KOM IGÅNG utan token → **NYHETER** (rullande fält med åtta nyheter: innehav först, sedan svenska källor, momentum, övrigt; ägarens beslut 2026-12-29 att lägga den direkt under driftstatus) → **PORTFÖLJ** (summa inkl. kassa när startpunkt finns; en rad per portfölj med UTV · % · CAGR eller ålder) → **FÖRSLAG** (Väntar · Fönster öppet · Räknad · Klar · spärr; långtryck ger Räkna om hela prövningen / bara likaviktning och kassa / Transaktionsloggen) → BÖRSDESK · MOMENTUM 25 (topp 5) → RADAR (tre senaste händelserna, "N nya"). Borta sedan 2.0: Daghandel, Rapporter 14 dagar, Sök-modulen, det flytande versionsfältet.

### Portfölj
- **Rullista** över portföljer + "Alla portföljer" + "Ny demoportfölj". Översikten visar varje portfölj som kort (värde, dagens, sedan start) och längst ner **ALLOKERING**: kapital i strategin mot kapital utanför (redigerbart), andel och vad en −50 %-nedgång i strategin betyder för hela kapitalet.
- **Portföljvy** (3.0, DESIGN § 6): hero (värde, UTV · % · CAGR, rader Idag och Start), flikarna **Innehav / Förslag N / Risk / Logg** med (i). Innehavskorten enligt aktiekortets stomme (§ 3): vikt · ticker · landskod … kurs · dagens %; bolagsnamn … innehav · avkastning; signal · rapportdatum … momentumstapel (orange). Innehav med gammal kurs märks INGEN KURS 7 D / AVNOTERAD · REGISTRERA.
- **Förslag** (månadsprövningen) med rad för rad: SÄLJ/MINSKA/ÖKA/KÖP/BEHÅLL, belopp, antal, courtage, förklaring, ✕ för att avstå med orsak, "Registrera" vid genomförd affär.
- **RISK** (SPEC § 15): exponering per marknad/valuta/sektor, vikt mot målvikt och band, volatilitet 60 d, nedgång från topp (nu och största), värsta/bästa dag, hållvillkorens läge, koncentrationsvarningar, marknadsbredd (andel över SMA200, positivt 12-1, upp i dag, per marknad).
- **Långtrycksmenyer** (steg 8, 500 ms, haptik; appens text är omarkerbar så iOS inte visar Kopiera/Slå upp): **portföljmenyn** på sidrubriken (Spara namn, Importera från bank, Analys för chatt, Regler, Avgifter, Signalutfall, Systerportfölj, Innehav till skannern (`holdings.txt`), Transaktionslogg, Insättningar/uttag, **Sätt startpunkt** (SPEC § 17), Exportera/Importera backup, Ta bort portfölj); **INNEHAV**-rubriken i kortet (Köp · Sälj · Omfördela · Ändra innehav · Flytta till portfölj); **SIGNALER** (Regelarket · Prövningens logg); **FLAGGOR** (förklaring per rad); FÖRSLAG på Hem (se ovan). Första besöket visar hinten "Håll in rubriken eller en sektion för fler val".
- **Ark** (steg 7, DESIGN § 8): *Registrera order* (Köp/Sälj alltid grön/röd, Antal · Kurs · Datum åå/mm/dd med kalenderikon · Courtage, sammanställning med belopp, växling, stämpelskatt, ny vikt mot bandet; Spara / Avstå med orsak), *Bekräfta omräkning* (datakontroll, senaste stängning, portföljer, kassa att placera; Räkna om är avstängd vid röd kontroll), *Till projektledaren* (långtryck på MomentumMate i sidhuvudet).
- **Demoportfölj**: DEMO-tagg, hero inkl. kassa, rader "⏳ automatiskt"/"✓ utförd", egen logg och jämförelse.

### Börsdesk
- **Rullista**: Alla marknader, varje börs (Stockholm, Köpenhamn, Oslo, Helsingfors, USA, Europa, egna), Lägg till börs, Ändra ordning.
- Rad: antal aktier · andel över SMA200 · snittpoäng topp 25 · antal daghandelskandidater.
- **Flikar Momentum / Value / Daghandel** (2026-11-23; Price target borttagen 2026-11-25) – samma på Alla marknader och per marknad. Momentum 25 = topplistan (2.0) med länk till hela rankningen. Value = alla stabila långsiktiga vinnare 3 år (25 först, Visa fler) (minst 8 %/år, största ras ≤ 40 %, 2 av 3 år upp, över SMA200; ordnade efter årstakt × R²; fält `lt3`) – inte värdering. Price target – borttagen ur Börsdesken 2026-11-25 efter T12 (störst uppsida har gått sämst); riktkursen finns kvar på aktiekortet. Tidigare: alla aktier med riktkurs, störst uppsida mot konsensusriktkurs först (≥ 5 analytiker, uppsidan räknad mot appens senaste kurs, 50 i taget med Visa fler; med revideringar 30 d). Daghandel = kandidater och nästan-kandidater ordnade efter relativ volym. Sektorstyrkan ligger i Radarn (fliken Sektorstyrka). Allt utom Momentum 25 är information.
- **Aktiekortets sidhuvud** (2026-11-24): på tickerns rad text Rapport ÅÅMMDD (gul), NYNOTERAD och DAGHANDEL (vita); därunder signalknappar STÖD/MOTSTÅND, VOLYMBALANS (grön = köpvolymen dominerar, röd = säljvolymen), NEDTREND, N % UNDER ATH, BLANKNING N% (röd ≥ 10 %, gul 5–10 %). LÄGRE TOPPAR, VIDGANDE/SMALNANDE står bara som text i det utfällda kortet; SVAG är borttagen. Tryck på en knapp eller text visar förklaringen i en ruta nederst. Allt är information.
- **Aktiekortet** (3.0, DESIGN § 4 – samma stomme från alla sidor, aktiesidan `#/stock/TICKER` är samma kort utfällt): sektioner med rubrik och pil – OM BOLAGET → **GRAF** → HANDELSPLAN (12 rutor, Registrera order) → INNEHAV (bara portfölj) → SIGNALER → FLAGGOR → POÄNG 2.0 → RAPPORT → ANALYTIKER → RADAR → NYHETER; raderna i två raka kolumner (etikett 128 px · värde). **Grafen** (2026-12-29): intervallen **1D / 1V / 1M / 3M / 6M / 1Y / 3Y / 5Y** med intervallets utveckling i grönt/rött under varje flik; kurs · valutakod · tidsstämpel åå/mm/dd hh.mm i huvudet; tunn orange referenslinje vid intervallets startkurs (1D: föregående stängning), linjen grön över och röd under med toning; kant till kant med infällda kursfält i högerkanten (högsta/lägsta, M/S/ATH, senaste); SMA50 greige, SMA200 blå; tidsaxel per intervall; 1D ritas i kortet över hela handelsdagen (fylls på), i fullskärm bara över det som hänt. Tryck var som helst på grafen öppnar **fullskärm** (`#/chart/TICKER`, liggande – ritas roterad i stående läge): linje som standard, lagren Ljusstakar · Volym · Handelsplan · Rekyl · SMA50 · SMA200 i bården; handelsplanens etiketter visas vid tryck nära linjen; i 1D/1V får plan och nivåer aldrig vidga skalan. Sektionernas innehåll: RAPPORT (nästa datum, kursreaktion på de senaste åtta rapporterna), ANALYTIKER (konsensusriktkurs, hög/låg, antal, rekommendation, uppsida, riktkurs mot 30 dagar, upp-/nedgraderingar 60 d), SIGNALER (status, orsak, senaste/nästa prövning), FLAGGOR (volymbalans, stöd/motstånd, under ATH, blankning, struktur, lägre toppar, daghandel, nynoterad – långtryck förklarar), POÄNG 2.0, RADAR, NYHETER; rekylzonen (Fibonacci 61,8–78,6 %) finns som lager i grafen. Flaggchips, "+ Portfölj" och "Handla idag" är borta (§ 9).
- Ny aktie: sök → "Slå upp" (Yahoo via Actions) → "Skicka till skannern".

### Daghandel (egen sida)
Kandidater över alla marknader; knapparna **Kandidater** (alla 5 + nästan-kandidater) och **Bredare** (minst 3 av 5) (2026-11-25; kriterierna: över gårdagens high, över SMA200, över förmarknadens high, över öppning, förmarknadsvolym ≥ 50 000), struktur (vänta/bryt/…), PM-vol, rel.vol, tekniska larm (SMA50-brott, RSI, Fibonacci), handelsplan per aktie. Information – ingår inte i strategin.
*2026-11-24:* listorna (startsidan, Börsdesken, daghandelssidan) ordnas efter ett **sammanvägt daghandelsmått** 0–100 (skannerns `dtq`): relativ volym 35, katalysator 20 (rapport i dag/senaste handelsdagen, nyhet), egen rörelse 20 (mot börsens median), rörlighet 15 (ATR %), likviditet 10. **Daghandelsloggen** (`dtlog.py` → `dtlog.json`): de 30 högst rankade sparas varje handelsdag vid första skanningen 12–15 UTC; dagen efter fylls öppning→stängning i, jämfört med börsens median. Daghandelssidan visar UTFALL (LOGG) per tredjedel av måttet. Information – ingår inte i strategin.

### Radar (institutionell radar, SPEC § 12)
- **Rullista**: Alla investerare + varje förvaltare/fond i bokstavsordning. Investerarsida: senaste rapport, innehav med vikter, händelser (ny/ökat/minskat/ut), 13F-NT-notering, "lämnar inte längre"-flagga.
- **Institutionellt stöd** (2026-11-24, ersätter flikarna Konsensus, Flöde, Mest ägda, Ackumulering, Nya köp, Ökade innehav, Övertygelse, Tidiga signaler): en lista där varje aktie får poäng 0–100 = **Bredd** 0–30 (ägare bland de 24 förvaltarna, största portföljvikt, fler/färre ägare än förra kvartalet) + **Flöde** 0–50 (ny +1, ökat +0,5–1, minskat −0,4–1, ut −1, viktat med portföljvikten; ARK ±0,4; insiders sälj högst −1; 25 = neutralt) + **Färska signaler** 0–20 (insiderköp – ≥ 5 Mkr eller ledningen väger mest – och 13D/13G, halveras på 60 dagar). Raden visar förklaring ("7 äger · 4 ökar · 1 ny · insiderköp"), taggar AKTIVIST / BRETT ÄGD (≥ 8 ägare) / LÅG BEVAKNING, ålder på senaste händelsen och pil ▲▼ mot placeringen för en vecka sedan (räknad i appen ur händelsernas datum); utfälld: poängdelarna, alla händelser med uppskattad 13F-inköpskurs, ägarna. Övriga flikar: **Små och medelstora** (samma lista, börsvärde < 50 mdr kr), **Säljs mest** (svagast flöde först), **Aktivister** (13D), **Stora insiderköp** (≥ 5 Mkr eller ledningen, märkt ÄGS/TOPP 20/LEDNING), **Sektorer** (förvaltarnas köp/sälj per sektor, utfällbara), **Sektorstyrka** (kursstyrka per sektor). Tickern öppnar aktiens huvudsida.
- **Förvaltare att skugga**: redigerbar lista (`radar_watch.json`), "Kör radarn nu"; SEC-förvaltare (namn + nyckelord) eller **svensk fond** (del av fondnamnet hos FI – källan FI-rapport, väger som 13F). Info-ark förklarar källor och eftersläpning.
- Radarn är information. Som avgörare inom topp 20 testas den tidigast 2027 (kräver ett års egen logg).

### Nyheter
Mate-arket (tryck på figuren) har fliken **Notiser** – alla pushnotiser som tagits emot på telefonen (service workern sparar dem i IndexedDB när de kommer; nyhetsnotisen bär med sig artiklarna), nyast först med NY-märkning; notisens länk `#/mate/notiser` öppnar fliken direkt – och fliken **Nyheter**: innehavens nyheter nyast först med klockslag, NY-märkning för det som kommit sedan fliken senast öppnades – samma underlag som notisen "Nyheter om innehav" (2026-12-30).
Rullistan Alla nyheter / Svenska källor, flikarna **Alla / Innehav / Kandidater / Marknad**, grupperat per dag; i *Alla* varvas innehav, kandidater och marknad inom varje dag (2026-12-29) så att inget flöde fyller sidan ensamt. Varje nyhet: ticker + ÄGS/KANDIDAT eller MARKNAD · klockslag, rubrik, källa; tryck öppnar källan. Svenska källor (DI/Dagens industri, EFN, Placera, Privata Affärer, Börskollen, Realtid, SVT, DN, Nordnet, Investing.com Sverige, MarketScreener Sverige, Google News börsen) garanteras 30 av 80 platser i flödet.

### Sök
Fritext över universumet; träff leder till aktiekortet; ej funnen → uppslag via Actions.

### Inställningar
Avgifter, Finnhub-nyckel, GitHub-token (kopplar appen till repot; kontroll och utgångsvarning), **Notiser** – strömbrytare i iOS-stil (grön på / grå av; inaktiv utan token eller stöd), chips per typ (Spärr och drift / Prövning / Projektledaren / Nyheter om innehav), Uppdatera valen och Provnotis när de är på; kräver att appen ligger på hemskärmen (iOS) – webbpush via `push.py`, variabeln `PUSH_SUBS`, hemligheten `VAPID_PRIVATE`. Säkerhetskopia (export), intro av/på, versionsinfo, startlänkar för jobben, datastatus.

### Projektledaren
Långtryck på MomentumMate i sidhuvudet → arket Fel / Ändring / Önskemål med text och upp till fyra skärmdumpar → GitHub-ärende (etiketterna `projektledaren` + `bug`/`change`/`wish`; bilderna i `issues/`) → den schemalagda Claude-uppgiften *MomentumMate projektledaren* (07.23 / 11.23 / 15.23 / 19.23) bygger på gren `pl/N`, väntar på grönt paritetstest, **tar ändringen i drift direkt** (fast-forward av main, ägarens beslut 29 dec kväll) och kvitterar (etiketten `driftsatt` → notis "i drift – ladda om appen", ärendet stängs). Undantag när ägaren bör se ändringen först: etiketten `kvittens` → modulen PROJEKTLEDAREN på Hem med **Ta i drift** / **Visa ändringen** / **Avvisa**. Uppgiften tar även ärenden utan etikett som kommer från appen. Loggen över körningar på grenen `pl-log`. Hela kedjan i `docs/PROJEKTLEDAREN.md`.

### Utan nät
`sw.js` sparar senaste lyckade app och datafiler; DRIFTSTATUS visar "INGEN KONTAKT · visar senast sparade" och förslag räknas inte förrän nätet är tillbaka.

---

## 6. Validering och tester – vad som avgjorts

| Datum | Körning | Fråga | Svar |
|---|---|---|---|
| 2026-10 | – | Stopp, band, daglig prövning, vinstmål, rotation, volym, RSI/MACD, fundamenta | Alla sämre → ute |
| 2026-11-02 | crash | Gapsäljning, stopp, stå kvar | Sämre |
| 2026-11-04 | – | Likaviktning, trötta innehav, jämnhet, vikt efter styrka | Likaviktning +2 pe; övriga ute |
| 2026-11-05 | #72 | T+1, slippage, likviditetsgolv i kronor | −2/−1 pe; golv i kronor faller |
| 2026-11-05 | #73 | P3-basis (köp vid månadsslut, kalender-12-1) | Ny referens 34,1 % / 1,11 / −44 % |
| 2026-11-05 | #74/#76/#79 | Clenow som poäng/avgörare, fönster 60–250 d | Clenow 90–180 d vinner; **120 d = 2.0** |
| 2026-11-05 | #78/#83 | Kostnadsläge 5–10 innehav | 7 |
| 2026-11-05 | #80 | Fullt läge 15–30 | 20 står kvar |
| 2026-11-05 | #81 | Överlevnadsbias (inträdesdatum) | 44 → 36 %; bara S&P 500 32 → 17,5 % |
| 2026-11-05 | #82 | Kraschfönster, förskjuten prövning | 2.0 bättre i snabba, sämre i utdragna; inom bruset |
| 2026-11-18 | strat ×4 | Gapsäljning 22/25/30, riskbudget efter bredd, sektortak 6/8, omvänd volatilitet | **Ingen klarar beslutsregeln (TESTPLAN § 9)** |
| 2026-11-23 | test3 | T5 efterförsäljning, T6 SMA200-buffert, T7 rekyl i upptrend, T8 sektor-rea | Försäljningarna är inte onödiga (T6 stryks); T7 faller; T8 för få signaler. **Ingen ändring (TESTPLAN_3.0)** |

Beslutsregel (gäller varje test): Sharpe och Calmar högre än A på hela perioden; Sharpe inte lägre i båda halvorna; håller med dubbla kostnader och förskjutet kvartal; CAGR faller högst 2 pe (4 för riskbudget); nedgång inte djupare. Regeln skrivs före körningen och ändras inte efteråt.

---

## 7. Beslut (ägaren) och arbetssätt

**Beslut**
- 2026-11-05: modell 2.0; kostnadsläge 7, fullt 20; datakontroll som spärr.
- 2026-11-06: under utvecklingsfasen inga nya köp mellan prövningarna; säljrader följs; likaviktning genomförs.
- 2026-11-09: handel pausad i befintliga portföljer till månadsprövningen 30 nov; portföljerna töms inte; demoportfölj; radar som information.
- 2026-11-11/16: radarn i Börsdesk-stil; 24 förvaltare, inga banker/privatpersoner, Form 4 i stället; riktkurser som information.
- 2026-11-18: fyra strategitester körda – ingen ändring; radar/revideringar som avgörare 2027; överlevnadsbias/Börsdata avvaktar.
- 2026-11-20: högerblocket på kort: två rader när aktien inte ägs; riktkurser bara på aktiekortet.
- 2026-11-25: efter T11–T14 – 2.0 oförändrad; REKYLZONER bort från startsidan, Price target bort ur Börsdesken.
- 2026-12-16 → 12-29: 3.0 enligt DESIGN_3.0 (palett, Hem, portfölj, Börsdesk, radar/nyheter, aktiekort och graf, ark, långtrycksmenyer, drift). Mate-bubblan, Signalutfall och systerportföljen behålls. Grönt/rött i ljusare nyanser (#5BD692/#F0485F). Portföljresultat från startpunkt (D) med start 1 januari 2027. Hemskärmsikonen: det gamla leendet omfärgat i orange. Radarns breddtak lämnas; Nasdaq-100 som egen listfil; svenska nyheters matchning avvaktar konkret fel.

**Arbetssätt**
1. Varje regel som kan påverka köp/sälj står i SPEC med körning och datum. Allt annat är information och får aldrig ändra en rad i förslaget.
2. Beslutsregel skrivs före varje test; en variant i taget; parametrar väljs mitt i det vinnande intervallet; en CAGR-skillnad under 4 pe är inte ett resultat.
3. Referens: 2.0 på P3-basis. Paritetstestet går automatiskt; röd = appen avviker.
4. Handel: en gång på månadsskiftets stängning, hela listan nästa dag; varje rad loggas eller avstås med orsak.
5. Appversioner: inte många i snabb följd (Pages cachar 10 min). Commit-meddelanden på svenska, med attribution.
6. Ägarens e-post skickas aldrig till externa tjänster från Claude; hemligheter läggs av ägaren i GitHub.

---

## 8. Öppet läge efter 3.0 (2026-12-29)

**Uppföljning**
- Projektledarkedjan i skarp drift (första körning 29 dec 19.23); sedan 29 dec kväll tas ändringar i drift direkt och kvitteras (`pl-log`).
- 1 januari 2027: startpunkt per portfölj efter att innehaven rättats (backup → rätta innehav → Innehav till skannern → avgifter → kassa per konto → Sätt startpunkt 27/01/01); efter månadsprövningen 31 jan: kassan enligt loggen mot banken.
- Månadsprövningarna loggas sedan 30 nov; avvikelse mot modellen och signalutfall utvärderas när några månader finns.
- Kontroll av Form 4- och analytikerdata; ARK:s tre gamla fondfiler.
- Dagsserien får dagens punkt först efter kvällens skanning (grafhuvudet visar livekurs med notering).

**Kända begränsningar**
- Live-jobbet var 5:e minut kör GitHub bara 1–2 gånger per dag → intradag kommer i ryck; källa och tid visas alltid.
- Snapshots (avkastning, risk) kräver att appen öppnas regelbundet.
- Backtestet bygger på dagens indexmedlemmar (överlevnadsbias) – förväntan halverad av det skälet.

**Kandidater efter 3.0 (inget beslutat)**
- Strategitest hösten 2027 på loggens egna data: gapsäljning 22–25 %, omvänd volatilitet, radar som avgörare inom topp 20 (analytikerrevideringar struket efter T12 2026-11-25).
- Överlevnadsfri data (Börsdata/Norgate) och lönsamhetsfilter (TESTPLAN § 2 D) – ägarens databeslut.
- Avknoppningar i paritetstabellen.
- (Automatisk driftsättning från projektledaren: beslutad och införd 29 dec kväll.)
- Notis vid gapfall i innehav (övriga notiser finns sedan steg 9).

---

## 9. Hur ett nytt utvecklingssteg startar

1. Läs `docs/HANDBOK.md`, `SPEC.md`, `STATUS.md`, `TESTPLAN_2.0.md`/`TESTPLAN_3.0.md` (i den ordningen); för gränssnittet `DESIGN_3.0.md` i projektet.
2. Klona repot med push-behörighet; kontrollera `APPV` i `index.html` och senaste körningar i Actions (`gh run list`).
3. Skriv ner ägarens önskemål som numrerad arbetslista; varje punkt som rör strategin får en beslutsregel i TESTPLAN före test.
4. Arbeta i små versioner: ändra, syntaxkontroll, provrendera vid behov (Playwright mot lokal server fungerar), commit med attribution, push, bumpa `APPV`. Testsviten efter varje större pass: paritetstest (båda datumlägena), T16, smoke på alla sidor, långtryck, service worker, backup-import.
5. Uppdatera STATUS (läge och återstående lista) i slutet av varje arbetspass; SPEC bara när en regel ändras eller en byggnot tillkommer; TESTPLAN när ett test körs.
