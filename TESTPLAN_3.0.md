# MomentumMate 3.0 – testplan

**Version 2026-11-23. Beslutsreglerna nedan är skrivna och committade före körningen och ändras inte efteråt.**
Underlag: samtal 2026-11-23 (reelen "Selling after a 10% drop vs holding, 1965–2026", tech-utförsäljningen i november 2026).
Ägarens beslut 2026-11-23: kör testerna direkt i den ordning Claude bedömer lämplig.

Alla körs på backtestets tioåriga historik (`backtest.py --strat after | pullback | sectorsale`, workflow `test3.yml`).
Referens **A = modell 2.0 på P3-basis** (Clenow 120, köp vid månadsslut, kalender-12-1, T+1, slippage, 20 innehav, 10 Mkr).

| # | Test | Fråga | Typ |
|---|---|---|---|
| T5 | Efterförsäljningsanalys | Är försäljningarna på hållregeln onödiga (sälj nära botten, köps tillbaka)? | Diagnos – ändrar inget |
| T6 | Buffert på SMA200 | Färre onödiga försäljningar utan att tappa skyddet? | Regeltest, körs bara om T5 utlöser |
| T7 | Rekyl i upptrend | Ger förtur åt starka aktier som just fallit tillbaka mer? | Regeltest |
| T8 | Sektor-rea | Lönar det sig att köpa storbolag i en sektor som fallit brett? | Fristående strategi (reafickans priskomponent) |

Ordning: T5 först (avgör T6), T7 och T8 parallellt – de är oberoende.

## T5 Efterförsäljningsanalys
A körs med diagnostik. För varje försäljning på hållregeln (orsak SMA200 respektive 12-1): den sålda aktiens avkastning 1/3/6/12 mån efter
försäljningen (fyllnad T+1) mot ersättarna (köp samma dag eller inom fem handelsdagar) och mot universumets likaviktade snitt;
andel som köps tillbaka inom 3 mån; andel som sker när bredden (andel över SMA200) är under 30 %; antal per år.
**Tolkningsregel:** T6 körs om sålda aktier i median slår ersättaren över 3 **och** 6 mån **och** mer än 25 % köps tillbaka inom 3 mån. Annars stryks T6.

## T6 Buffert på SMA200 (villkorad)
T6-a sälj först under 0,97 × SMA200 · T6-b under 0,95 × SMA200 · T6-c SMA200-brott två månadsskiften i rad. 12-1-villkoret oförändrat.
**Beslutsregel:** TESTPLAN_2.0 § 9 punkt 1–5: Sharpe **och** Calmar högre än A på hela perioden; Sharpe inte lägre i någon halva;
håller med dubbla kostnader och förskjutet kvartal; CAGR faller högst 2 pe; nedgång inte djupare. Vinner flera väljs den mittersta.

## T7 Rekyl i upptrend
Rekyl = 1-månadsavkastning mellan −25 och −10 %, aktien fortfarande rankad (över SMA200, likviditet).
T7-a rekylaktier inom topp 30 sorteras först · T7-b rekyl ger +5 poäng · T7-c rekyl ger +10 poäng.
**Beslutsregel:** som T6.

## T8 Sektor-rea (fristående)
Signal vid månadsskifte: sektorns medianaktie (minst 15 likvida aktier) ≥ 20/25/30 % under 52-veckorshögsta medan universumets median är högst 10 % under.
Köp de 5 som fallit mest bland sektorns 15 mest omsatta (20-dagars omsättning i kronor, känd den dagen); lika vikt; fyllnad T+1; 0,2 % kostnad per sida;
håll 6 eller 12 mån; variant med stopp −25 %. Ingen ny signal i samma sektor förrän innehavet avslutats.
Jämförs över exakt samma fönster med universumets och sektorns likaviktade snitt och med modell 2.0.
**Tolkningsregel:** blir aktuell som regelstyrd reaficka (utanför 2.0, egen kapitalandel) bara om mittvarianten (25 %, 12 mån, ingen stopp) slår
universumet i minst två tredjedelar av signalerna **och** dess snitt slår modell 2.0 över samma fönster.
Har mittvarianten färre än 8 avslutade signaler är utfallet "för få signaler"; då redovisas en relativ variant (sektorns median minst x pe sämre
än universumets, inget krav på universumet) som **indikation** med samma regel – inte som beslut.
**Känd snedvridning:** universumet är dagens indexmedlemmar. Överlevnadsbias gynnar just rea-köp (bolag som föll och aldrig kom tillbaka saknas).
Ett positivt T8-utfall är därför en övre gräns. Analytikerfiltret (riktkurs/prognos inte sänkt) kan inte backtestas – historik saknas;
data samlas från 2026-11-23 för hela universumet (`analysts.yml`, `pt30`) och prövas 2027.

## Inte nu
Marknadsutgång efter fall eller bredd (förkastad, T2 2026-11-18). Gapsäljning, omvänd volatilitet, radar som avgörare: 2027 på loggens data (analytikerrevideringar struket efter T12 2026-11-25).

## T9 och T10 – volatila rusare mot jämna trender (ägarbeslut 2026-11-23, regler skrivna före körning)

Bakgrund: topplistan domineras av aktier som rusat (MRNA: Clenow 4 460, volatilitet 266 %) medan stabila uppgångar (MA, V: Clenow 58–66,
volatilitet ~22 %) aldrig når topp 20. 52 aktier delar nästan maxpoängen; ordningen mellan dem avgörs i dag av rått Clenow-mått = brantast först.
Ägarens fråga: är jämnare trender en styrka? Blankningsgrad kan inte testas – historik saknas (visas som information).

| Test | Varianter | Mekanism |
|---|---|---|
| **T9 Volatilitetstak vid köp** | årsvolatilitet (60 d) över 80 / 100 / 120 % får inte köpas | `vol_cap` – påverkar bara köp, inte hållregeln |
| **T10 Jämna trender först** | a) avgörare R² (120 d) – jämnast först; b) avgörare lägst volatilitet; c) tak 100 i stället för 150 + R² som avgörare (fler delar toppen, jämnast väljs) | `tie_mode`, `mom_cap` |

**Beslutsregel (samma som TESTPLAN_2.0 § 9):** Sharpe **och** Calmar högre än A på hela perioden; Sharpe inte lägre i någon halva; håller med dubbla kostnader och
förskjutet kvartal; CAGR faller högst 2 pe; nedgång inte djupare. Vinner flera nivåer väljs den mittersta. Rapporteras även: median volatilitet vid köp.
Förväntan i förväg: T9 ger lägre volatilitet och grundare nedgång men troligen lägre CAGR (som omvänd volatilitet T4); T10 oklart – avgörare har tidigare
spelat liten roll (#74), men under 2.0 delar ovanligt många toppen.

### Utfall T9/T10 – körda 2026-11-23 (`test3.yml`, grenarna `test3-volcap`, `test3-steady`)

A i körningarna: **42,8 % / Sharpe 1,23 / Calmar 1,02 / −42,0 %**, median volatilitet vid köp 61 %.

| Variant | CAGR | Sharpe | Calmar | Nedgång | Halvor | Dubbla | Q+1 | Vol vid köp | Utfall |
|---|---|---|---|---|---|---|---|---|---|
| T9-80 | 30,6 | 1,15 | 0,81 | −37,6 | 1,34 / 0,97 | 30,3 / 1,14 / 0,80 | 31,5 / 1,19 / 0,85 | 53 % | faller på allt utom nedgång |
| T9-100 | 36,1 | 1,24 | 0,86 | −41,9 | 1,44 / 1,04 | 34,8 / 1,20 / 0,82 | 32,7 / 1,16 / 0,78 | 57 % | faller: Calmar, halvor, dubbla, Q+1, CAGR −6,6 |
| T9-120 | 38,6 | 1,28 | 0,95 | −40,5 | 1,47 / 1,01 | 36,0 / 1,21 / 0,89 | 36,9 / 1,32 / 0,90 | 60 % | faller: Calmar, halvor, dubbla, Q+1, CAGR −4,1 |
| T10-a jämnast först (R²) | 25,7 | 1,13 | 0,62 | −41,8 | 1,23 / 1,07 | 25,0 / 1,10 / 0,59 | 26,6 / 1,20 / 0,74 | 38 % | faller på allt utom nedgång |
| T10-b lugnast först | 24,3 | 1,22 | 0,69 | −35,4 | 1,24 / 1,04 | 23,1 / 1,16 / 0,63 | 19,8 / 1,00 / 0,53 | 29 % | faller på allt utom nedgång |
| T10-c tak 100 + jämnast | 22,3 | 1,14 | 0,63 | −35,2 | 1,13 / 1,18 | 21,5 / 1,10 / 0,61 | 18,3 / 0,95 / 0,51 | 30 % | faller på allt utom nedgång |

**Slutsats: ingen ändring.** Att välja jämna eller lugna trender framför branta halverar tillväxten (22–26 % mot 43 %) utan bättre Sharpe – nedgången blir bara något grundare.
Ett volatilitetstak kostar 4–12 pe och håller inte i halvorna eller vid förskjutet kvartal. Modellens avkastning kommer från just de branta, volatila trenderna;
de enskilda bakslagen (MRNA, FRO) är priset, och likavikt över 20 innehav är skyddet. Stabilitet hör hemma i kapitalfördelningen (allokeringsvyn), inte i urvalet.

## T11 Rekylzonen (Fibonacci 61,8–78,6 %) som köpläge (ägarbeslut 2026-11-25, regel skriven före körning)

Fråga: har aktier som köps i rekylzonen slagit aktier som köps nära toppen av samma uppgång? Zonen visas i appen som information (SPEC § 12);
testet avgör om den förtjänar mer än så. Händelsestudie, inte strategikörning: modell 2.0 ändras inte oavsett utfall.

**Metod** (`--strat fibzone`, samma universum och kurser som backtestet, 10 år): vid varje månadsslut, för varje aktie, samma definition som skannern
(`fib_zone`): topp = högsta stängning senaste 252 dagarna, botten = lägsta stängning före toppen, uppgång ≥ 30 %. Grupper:
**ZON** = kursen i 61,8–78,6 % rekyl; **TOPP** = kursen högst 5 % under toppen (samma uppgångskrav); **ZON+** och **TOPP+** = samma men kurs över SMA200.
Köp till nästa dags stängning (T+1). Mått: avkastning 1, 3 och 6 månader minus universumets likaviktade snitt samma period (överavkastning, pe);
median, medel, andel som slår universum; för ZON även andel som bryter zonen (stänger under 78,6 %-nivån) inom 3 månader.
Uppdelat på första och andra halvan av perioden.

**Beslutsregel** – zonen räknas som ett köpläge värt en strategikörning (en egen reaficka, ny regel skrivs då) om ALLA gäller:
1. ZON:s median-överavkastning på 6 mån är > 0 och minst **2 pe högre** än TOPP:s,
2. samma riktning (ZON > TOPP) på 3 mån,
3. medelöveravkastningen för ZON på 6 mån är > 0,
4. ZON > TOPP på 6 mån i **båda** halvorna.

Kravet på 2 pe är skärpt eftersom överlevnadsbias gynnar ZON: aktier som föll och sedan försvann ur index finns inte i universumet.
Klarar zonen inte regeln förblir den information; ägaren avgör då om modulen REKYLZONER på startsidan ska bort.

### T11 utfall (Actions `test3.yml` #45604703719, gren `test3-fibzone`, 2026-11-25)

Månadsslut 2016–2026, ca 2 300 aktier. Överavkastning mot universumets likaviktade snitt (pe), köp T+1:

| Grupp | n | 3 mån median | 6 mån median | 6 mån medel | slår univ. 6 mån | bruten inom 3 mån |
|---|---|---|---|---|---|---|
| ZON | 9 525 | −0,87 | **−2,59** | +0,69 | 44,9 % | **69 %** |
| TOPP | 59 320 | −0,98 | **−2,06** | −0,51 | 45,0 % | – |
| ZON+ (över SMA200) | 769 | −0,30 | −2,18 | +2,59 | 45,1 % | 69 % |

Halvor, 6 mån median ZON mot TOPP: första −3,03 mot −2,53; andra −2,31 mot −1,62. Regel: 1) nej (ZON 0,5 pe *sämre* än TOPP),
2) ja (3 mån marginellt bättre), 3) ja (medel svagt positivt – några stora återhämtningar), 4) nej. **Klarar inte regeln.**
Sju av tio aktier i zonen stänger under zonens nedre kant inom tre månader: zonen håller sällan som stöd. Köp nära toppen är inte sämre
än köp i rekylen – samma slutsats som T7 och grunden för momentum. Zonen förblir information (SPEC § 11).

## T12 Riktkurser: uppsida och revideringar (ägarbeslut 2026-11-25, regler skrivna före hämtning och körning)

Fråga: förtjänar Börsdeskens **Price target** (störst uppsida mot konsensus) och **revideringarna** (höjda/sänkta riktkurser 30 d) mer än att vara information?
Händelsestudie; modell 2.0 ändras inte oavsett utfall.

**Data** (`pt_hist.py`, workflow `pt_hist.yml`): Yahoos historik över analyshusens graderingar med riktkurs (datum, analyshus, ny och tidigare riktkurs) för
hela universumet, plus aktiesplittar. Riktkurser före en split delas med splitfaktorn så att de jämförs med splitjusterade kurser.
Utdelningsjustering görs inte (kursen bakåt blir något lägre → uppsidan något för hög, lika för alla).

**Konsensus vid varje månadsslut** (bara det som var känt då): median av varje analyshus senaste riktkurs de senaste 365 dagarna; minst 3 analyshus
(Price target-listan kräver 5 – redovisas som undergrupp). Uppsida = konsensus / stängning − 1; kvot utanför 0,25–4 utesluts (som appen).
**Revidering 30 d**: antal analyshus som höjt minus sänkt sin riktkurs (ny mot tidigare) senaste 30 dagarna.
**Grupper**: uppsidetiondelar U1 (lägst) … U10 (högst); **REV+** = minst 2 höjningar och ingen sänkning; **REV−** = minst 2 sänkningar och ingen höjning;
REV+ över SMA200. Köp T+1. Mått: avkastning 3, 6, 12 mån minus likaviktat snitt av alla aktier med konsensus samma månad (överavkastning, pe);
median, medel, andel som slår snittet. Halvor = före/efter mittdatum för månaderna med tillräcklig täckning.

**Täckningsgrind**: bara månader med minst 200 aktier med konsensus räknas. Färre än 36 sådana månader → utfallet redovisas som **indikation**, inte beslut.

**Beslutsregel A – uppsidan (Price target-listan)**: listan förtjänar mer än information om U10:s median-överavkastning på 6 mån är > +2 pe,
U10 > U1 på 6 och 12 mån, och U10 > 0 på 6 mån i båda halvorna. Annars förblir den information; är U10 klart negativ (< −2 pe på 6 mån i båda halvorna)
får listan en varningstext.
**Beslutsregel B – revideringar**: REV+ median-överavkastning > +1 pe på både 3 och 6 mån, REV+ > REV− på 3 och 6 mån, och REV+ > 0 på 6 mån i båda halvorna.
Klarar B regeln blir revideringar kandidat till strategitestet 2027 (avgörare inom topp 20, egen regel skrivs då); annars stryks det testet.
**Känd snedvridning**: överlevnadsbias (dagens indexmedlemmar) gynnar hög uppsida (fallna bolag som försvann saknas); Yahoos täckning av analyshus är ofullständig.

### T12 utfall (Actions `pt_hist.yml` #45614364413 + `test3.yml` #45618409912, grenarna `pthist`, `test3-ptarget`, 2026-11-25)

Data: Yahoos riktkurshistorik för 1 575 av 2 297 aktier, i praktiken bara USA (1 554 bolag, 281 000 riktkurser från 2012; Norden/Europa några få bolag).
133 månader med minst 200 aktier med konsensus (2015-08 – 2026-10) → beslut, inte indikation. Överavkastning mot likaviktat snitt av aktier med konsensus (pe):

| Grupp | n (6 mån) | 3 mån median | 6 mån median | 6 mån medel | slår snittet 6 mån | 12 mån median |
|---|---|---|---|---|---|---|
| U1 (minst uppsida) | 12 297 | −1,1 | −1,8 | +2,1 | 47,1 % | −4,0 |
| U5 | 12 256 | −0,7 | −1,7 | −0,5 | 46,3 % | −4,7 |
| **U10 (störst uppsida)** | 12 293 | −1,7 | **−3,2** | +1,9 | **44,3 %** | −5,9 |
| U10, ≥ 5 analyshus (som appen) | 8 973 | −2,2 | −4,0 | +1,2 | 43,1 % | −7,0 |
| REV+ (≥ 2 höjt, inget sänkt) | 17 907 | −1,3 | −2,2 | 0,0 | 45,4 % | −5,1 |
| REV− (≥ 2 sänkt, inget höjt) | 10 085 | −1,4 | −3,4 | −0,7 | 43,3 % | −6,5 |

Medianerna är negativa för alla grupper eftersom snittet dras upp av få stora vinnare. U10 6 mån: −3,2 pe hela, −3,2 / −3,3 i halvorna.
**Regel A: klarar inte** (U10 sämst av nästan alla tiondelar, sämre än U1 på 6 och 12 mån). **Varningsvillkoret utlöses** (U10 < −2 pe i båda halvorna):
Price target-listan får en varningstext i appen (2026-11-25-f). Hög uppsida mot riktkurs = aktier som fallit; medlet är positivt av några få stora återhämtningar.
**Regel B: klarar inte.** REV+ slår REV− med ca 1,2 pe på 6 mån och 1,4 pe på 12 mån men inte på 3 mån (−1,32 mot −1,36), och REV+ är inte positiv mot snittet
i någon halva. Kriteriet "median > +1 pe mot snittet" var strängt (medianerna ligger under ett medel som dras upp av vinnare) – men även den relativa skillnaden
är liten, under testplanens brusnivå. **Strategitestet 2027 med revideringar som avgörare stryks.**

## T13 och T14 – är momentum rätt val, eller en kombination? (ägarbeslut 2026-11-25, regler skrivna före körning)

Bakgrund: forskningsgenomgång 2026-11-25 (Buffett's Alpha; Value and Momentum Everywhere; Momentum Crashes; McLean & Pontiff; Novy-Marx; Bessembinder).
Buffetts stil = säkra, billiga, lönsamma bolag – motsatsen till 2.0 – och kombinationer av stilar har historiskt gett jämnare resa.
En riktig kvalitets-/värdestrategi kräver historiska bokslut (saknas). Det som kan prövas på kursdata:

| Test | Vad | Metod (`--strat combo`) |
|---|---|---|
| **T13 Kombination** | 2.0 tillsammans med (a) Berkshire Hathaway (BRK-B) som ställföreträdare för Buffetts stil, (b) brett index (SPY, S&P 500) | Dagliga avkastningar, samma tio år. Blandningar 70/30 och 50/50 (2.0/annat), ombalansering första handelsdagen varje år. |
| **T14 Defensiv portfölj** | Buffetts "säkra" ben ur vårt universum: de 20 aktierna med lägst volatilitet (252 d) bland dem som ligger över SMA200, har 12-1 > 0 och klarar likviditetsgolvet | Likavikt, ombyte sista handelsdagen varje kvartal, köp T+1, 0,2 % kostnad per sida. Ensam och blandad 70/30 och 50/50 med 2.0. |

Mått: CAGR, Sharpe, Calmar, största nedgång; korrelation mellan månadsavkastningar; avkastning i kraschfönstren; hela perioden och två halvor.
Allt i lokal valuta (som backtestet). A = modell 2.0 (P3-basis) i samma körning.

**Beslutsregel** – en blandning räknas som en **jämnare resa** om ALLA gäller: Sharpe minst 0,05 högre än A på hela perioden; största nedgång minst 5 pe grundare än A;
Sharpe inte lägre än A i någon halva. CAGR-kostnaden redovisas bredvid. Testerna ändrar inte modell 2.0: de gäller hur kapitalet fördelas
(SPEC § 15 – risknivån styrs utanför modellen), och fördelningen är ägarens beslut. Klarar en blandning regeln förs den in som räkneexempel i allokeringsvyn.
T14 ensam blir kandidat till en egen regelstyrd portfölj bara om den dessutom har Sharpe högre än A i båda halvorna.
**Kända snedvridningar:** perioden 2015–2026 gynnade momentum och missgynnade värde (se forskningsgenomgången) – en blandning ser därför sämre ut här än den
kan vara framåt; Berkshire är ett enda bolag valt i efterhand; överlevnadsbias gynnar både 2.0 och T14; ingen valutaeffekt räknas.

### T13/T14 utfall (Actions `test3.yml` #45630682199, gren `test3-combo`, 2026-11-25; 2015-11-17 – 2026-11-24, lokal valuta)

| Portfölj | CAGR | Sharpe | Nedgång | Calmar | Volatilitet | Sharpe halvor | Korr. med 2.0 (mån) | Covid 2020 | Björn 2022 | Våren 2025 | Jämnare resa |
|---|---|---|---|---|---|---|---|---|---|---|---|
| **A. Modell 2.0** | 44,2 | 1,20 | −42,0 | 1,05 | 34,7 | 1,27 / 1,13 | 1,00 | −36,5 | −15,6 | −25,4 | referens |
| Berkshire (BRK-B) | 14,2 | 0,78 | −29,6 | 0,48 | 18,9 | 0,76 / 0,82 | 0,11 | −29,3 | −12,2 | +1,8 | nej |
| 70/30 2.0 / Berkshire | 36,0 | 1,21 | −35,4 | 1,02 | 27,8 | 1,26 / 1,18 | – | −34,6 | −14,6 | −17,4 | nej (Sharpe +0,01) |
| 50/50 2.0 / Berkshire | 30,2 | 1,21 | −33,2 | 0,91 | 23,4 | 1,24 / 1,20 | – | −33,2 | −13,9 | −12,0 | nej (Sharpe +0,01, H1 lägre) |
| Index S&P 500 (SPY) | 13,9 | 0,81 | −33,7 | 0,41 | 17,5 | 0,87 / 0,75 | 0,44 | −33,7 | −24,5 | −18,8 | nej |
| 70/30 2.0 / SPY | 35,5 | 1,17 | −36,5 | 0,97 | 28,7 | 1,25 / 1,09 | – | −35,7 | −18,2 | −23,5 | nej |
| 50/50 2.0 / SPY | 29,6 | 1,14 | −35,2 | 0,84 | 24,7 | 1,23 / 1,05 | – | −35,2 | −20,0 | −22,2 | nej |
| T14 Defensiv (20 lägst volatilitet) | 6,4 | 0,52 | −42,9 | 0,15 | 13,2 | 0,45 / 0,68 | 0,20 | −42,5 | −11,3 | −3,3 | nej |
| 70/30 2.0 / T14 | 34,1 | 1,19 | −38,3 | 0,89 | 27,2 | 1,24 / 1,14 | – | −38,1 | −14,3 | −19,0 | nej |
| 50/50 2.0 / T14 | 26,9 | 1,16 | −39,4 | 0,68 | 22,0 | 1,20 / 1,16 | – | −39,3 | −13,5 | −14,6 | nej |
| Universumet likaviktat | 18,3 | 1,02 | −39,2 | 0,47 | 17,5 | 1,15 / 0,88 | 0,43 | −39,1 | −20,5 | −16,5 | – |

**Ingen blandning klarar regeln.** Berkshire-blandningarna kommer närmast: nedgången 7–9 pe grundare och volatiliteten 7–11 pe lägre, men Sharpe oförändrad (1,21 mot 1,20)
och CAGR 8–14 pe lägre. Blandning späder alltså ut både risk och avkastning i samma proportion under den här perioden – ingen "gratis" riskminskning, trots att
Berkshires månadsavkastningar nästan inte samvarierar med 2.0 (0,11). I covidfallet föll allt samtidigt. T14 (enkel lågvolatilitetsportfölj på kursdata) är svag
i sig: 6,4 % per år och −42,5 % i covid – låg volatilitet utan lönsamhets-/värderingsdata fångar inte Buffetts stil. 2.0 slog index och Berkshire med ca 30 pe per år
i backtestet, men den siffran bär överlevnadsbias (räkna med hälften, SPEC § 14) och perioden gynnade momentum. **Modell 2.0 och allokeringsvyn oförändrade;**
hur stor del av kapitalet som ligger i strategin förblir ägarens beslut (SPEC § 15). En riktig kvalitets-/värdestrategi återstår otestad (kräver bokslutshistorik).

## T15 Studsen efter kraftiga fall (ägarbeslut 2026-12-01, regel skriven före körning)

Ägarens iakttagelse vid månadsprövningen 30 nov: aktier som fallit kraftigt och snabbt (MU −26 %, NVDA −29 %, MRVL −34 % på en månad) säljs på SMA200-regeln
"på botten", och den snabba studsen missas. T5 mätte alla försäljningar ihop (såld − ersättare: +0,6 pe på 1 mån, −0,2 på 3, −8,9 på 6, −21,7 på 12).
T15 delar upp samma försäljningar (diagnos, `--strat bounce`; ändrar inget):

| Grupp | Definition (känd på försäljningsdagen) |
|---|---|
| **KRAFTIGT** | aktien föll minst 20 % de senaste 21 handelsdagarna |
| MÅTTLIGT | föll 10–20 % |
| ÖVRIGA | föll mindre än 10 % |
| **MARKNADSFALL** | universumets likaviktade snitt föll minst 5 % samma 21 dagar |
| KRAFTIGT + MARKNADSFALL | båda |

Mått per grupp: den sålda aktiens avkastning 1/3/6/12 mån efter försäljningen (T+1), ersättarens, skillnaden (median, medel), andel där den sålda slog ersättaren.

**Beslutsregel** – en fördröjningsregel ("vänta en månad med försäljningen när aktien fallit minst 20 % senaste månaden", T16, prövas då som strategikörning
mot TESTPLAN_2.0 § 9) testas bara om gruppen KRAFTIGT uppfyller ALLA: minst 30 försäljningar; median såld − ersättare > 0 på både 1 och 3 mån;
den sålda slår ersättaren i minst 55 % av fallen på både 1 och 3 mån; median såld − ersättare på 6 mån inte sämre än −5 pe.
Samma villkor för KRAFTIGT + MARKNADSFALL ger en snävare T16-variant; med färre än 30 försäljningar redovisas den gruppen som indikation.
Annars är frågan besvarad: studsen räcker inte för att vänta.

### T15 utfall (Actions `test3.yml` #46641143362, gren `test3-bounce`, 2026-12-01; 235 försäljningar på SMA200 under tio år)

Median, såld aktie / ersättare (såld − ersättare i pe; andel där den sålda var bäst):

| Grupp | n | 1 mån | 3 mån | 6 mån | 12 mån |
|---|---|---|---|---|---|
| **KRAFTIGT** (−20 % eller mer) | 75 | +4,9 / +1,8 (+2,1; 54 %) | +7,2 / +5,4 (−4,5; 48 %) | +18,3 / +24,6 (−9,1; 38 %) | +16,0 / +64,9 (−42,8; 33 %) |
| MÅTTLIGT (−10 till −20 %) | 84 | −0,2 / −3,0 (+2,5; 57 %) | +9,0 / +5,4 (−2,5; 48 %) | +5,5 / +18,6 (−9,6; 42 %) | +22,3 / +31,7 (−18,5; 42 %) |
| ÖVRIGA | 76 | +3,4 / +2,6 (+1,5; 51 %) | +9,5 / +6,5 (+3,1; 55 %) | +7,3 / +6,7 (−3,8; 47 %) | +24,1 / +31,7 (−19,2; 39 %) |
| **MARKNADSFALL** (universum −5 % eller mer) | 47 | +9,7 / +5,9 (+2,2; 60 %) | +7,7 / +12,3 (−8,6; 38 %) | +22,1 / +28,1 (−11,0; 34 %) | +27,8 / +64,9 (−54,8; 22 %) |
| KRAFTIGT + MARKNADSFALL | 25 | +7,8 / +6,3 (−1,8; 48 %) | +7,2 / +13,6 (−21,2; 24 %) | +13,2 / +28,1 (−11,0; 24 %) | +27,8 / +71,6 (−68,3; 17 %) |

**Klarar inte regeln** (KRAFTIGT: 1 mån +2,1 pe men 54 % < 55 %; 3 mån −4,5 pe; 6 mån −9,1 pe). Studsen finns – kraftigt fallna aktier stiger ca 5 % första månaden,
efter marknadsfall ca 10 % – men ersättarna studsar också, och från tre månader är ersättarna klart bättre; skillnaden är *störst* just efter kraftiga fall och
marknadsfall (12 mån: +16 mot +65 %). Efter en bred nedgång köper modellen de aktier som leder nästa uppgång. En fördröjningsregel (T16) testas inte.
Den ensidiga studsen på en månad (ca 2 pe, strax över hälften av fallen) är för liten och för osäker att bygga en regel på.

## Utfall – körda 2026-11-23 (Actions `test3.yml` #45177208027, grenarna `test3-after`, `test3-pullback`, `test3-sectorsale`)

**Slutsats: ingen ändring av modell 2.0.** T6 stryks enligt T5, T7 faller på beslutsregeln, T8 har för få signaler för att avgöras.

**T5 Efterförsäljning** (A: 44,2 % / Sharpe 1,28 / Calmar 1,05 / −42,0 %; 241 försäljningar på tio år, 232 på SMA200, 9 på 12-1):

| Horisont | Såld aktie (median) | Ersättaren (median) | Såld − ersättare (median) | Andel där sålda slog ersättaren | Såld − universum (median) |
|---|---|---|---|---|---|
| 1 mån | +2,8 % | 0,0 % | +0,6 pe | 51 % | +0,7 pe |
| 3 mån | +9,0 % | +6,5 % | −0,2 pe | 50 % | +4,5 pe |
| 6 mån | +8,4 % | +17,6 % | −8,9 pe | 43 % | +4,4 pe |
| 12 mån | +23,3 % | +37,2 % | −21,7 pe | 38 % | +2,9 pe |

Återköpta inom 3 mån: 1 %. Försäljningar vid bredd under 30 %: 8 %. Per år 12–32 st (flest 2018, 2022, 2026).
Tolkning: de sålda aktierna går inte dåligt – de slår universumet något – men ersättarna går klart bättre, och skillnaden växer med tiden.
Försäljningarna är alltså inte onödiga: de flyttar kapital till starkare aktier. Tolkningsregeln utlöses inte → **T6 stryks**.

**T7 Rekyl i upptrend** (A i samma körning: 42,8 % / 1,23 / 1,02 / −42,0 %):

| Variant | CAGR | Sharpe | Calmar | Nedgång | Halvor | Dubbla | Q+1 | Utfall |
|---|---|---|---|---|---|---|---|---|
| T7-a rekyl inom topp 30 först | 40,3 | 1,30 | 0,99 | −40,6 | 1,64 / 0,88 | 38,6 / 1,26 / 0,94 | 42,3 / 1,33 / 1,03 | faller: Calmar, halva 2, dubbla, Q+1, CAGR −2,5 |
| T7-b rekyl +5 p | 35,4 | 1,22 | 0,89 | −39,9 | 1,55 / 0,92 | 34,4 / 1,19 / 0,86 | 34,3 / 1,24 / 0,85 | faller på allt utom nedgång |
| T7-c rekyl +10 p | 39,5 | 1,33 | 0,99 | −39,8 | 1,62 / 1,25 | 38,4 / 1,29 / 0,98 | 34,2 / 1,23 / 0,88 | faller: Calmar, dubbla, Q+1, CAGR −3,3 |

Rekylförtur ger något högre Sharpe och grundare nedgång men lägre tillväxt och håller inte vid förskjutet kvartal. Förkastad (SPEC § 11).

**T8 Sektor-rea:** universumets median låg högst 10 % under 52-veckorshögsta i 46 % av månaderna. Mittvarianten (25 %, 12 mån) gav **en** signal på tio år
(energi 2020-12-31: rea +51 %, universum +29 %, sektor +65 %, 2.0 +77 %); den relativa varianten också en. **För få signaler – inget utfall.**
Vid 20 % kom 5 signaler (energi 2015, 2019, 2020 ×2; teknik 2026-02): rea-köpet slog universumet i 2 av 5 på 6 mån, **slog 2.0 i 0 av 5** på både 6 och 12 mån
(snitt 6 mån: rea +2,7 %, universum +5,9 %, 2.0 +30,4 %). Stopp −25 % gjorde det sämre. Underlaget är litet och överlevnadsbias gynnar rea-köp,
så T8 talar snarast **emot** en reaficka – men avgör inget. Analytikerfiltret prövas 2027 på data som nu samlas för hela universumet.

## T16 Portföljresultat från startpunkt (ägarbeslut 2026-12-29, regel skriven före bygget)

**Fråga:** räknar appen UTV, % och CAGR rätt för hela portföljen (innehav + kassa) från en fast startpunkt, rensat för insättningar/uttag och med courtage som kostnad?

**Handräknat exempel (facit):** startpunkt 2027-01-01, innehav 100 000 kr, kassa 20 000 kr → startvärde 120 000. Ögonblicksbild 2027-01-10: innehav 104 000 → värde 124 000. Insättning 2027-01-15: +30 000. Köp 2027-01-16: 25 000 kr + courtage 50 → kassa 20 000 + 30 000 − 25 050 = 24 950. Ögonblicksbild 2027-01-31: innehav 131 000 → värde 155 950.
- UTV = 155 950 − 120 000 − 30 000 = **5 950 kr**.
- Tidsviktat: period 1: 124 000 / 120 000 = 1,033 33; period 2: 155 950 / (124 000 + 30 000) = 1,012 66; kedjat 1,046 42 → **+4,64 %** (enkel kvot 155 950/150 000 hade gett 3,97 % – fel, för insättningen räknas som bas).
- CAGR: 30 dagar < 365 → **visas inte** ("30 d"). Med samma % efter 365 dagar: 4,64 %.

*Rättelse före körning (2026-12-29): handräkningen angav först 4,66 % – multiplikationsfel; 1,033 33 × 1,012 66 = 1,046 42.*

**Beslutsregel:** appens `pfPerf` ger exakt UTV 5 950, % 4,64 (±0,01) och CAGR null för exemplet, körd i Playwright mot `index.html` med syntetisk portfölj (`pw/perf_test.js`). Faller testet byggs inte vidare förrän det är grönt. Paritetstestet (beslutsmotorn) ska vara grönt oförändrat – resultatet styr inget.

### T16 utfall (lokalt, `pw/perf_test.js`, 2026-12-29)

UTV 5 950 kr, % 4,64, CAGR visas inte vid 30 dagar, kassa 24 950 kr, värde 155 950 kr – facit träffat. Med samma serie förlängd till 365 dagar ges CAGR 4,64 %. Paritetstestet grönt oförändrat.

### T16b XIRR som komplement (ägarbeslut 2026-12-29 20.09, regel skriven före bygget)

**Fråga:** räknar appen den pengaviktade avkastningen (XIRR, internränta) rätt över startpunkt, insättningar/uttag och slutvärde? Visas bara i Logg-fliken som "Din avkastning (XIRR)"; TWR är kvar som huvudmått i kolumnerna (jämförbart med demo och index). Information – styr ingen rad.

**Facit (oberoende räknat i Python, bisektion):** samma exempel som T16 fört till 2028-01-01 med oförändrat slutvärde 155 950: flöden −120 000 (2027-01-01), −30 000 (2027-01-15), +155 950 (2028-01-01) → **XIRR 4,00 %** (3,998). Till jämförelse TWR 4,64 %: insättningen kom in när portföljen redan stigit och förräntades sämre, därför lägre pengaviktad avkastning. Under 365 dagar visas ingen årstakt (samma praxis som CAGR).

**Beslutsregel:** appens `pfXirr` ger 4,00 % (±0,02) för exemplet vid 2028-01-01 och null vid 2027-01-31 (30 dagar), i `pw/perf_test.js`. T16:s värden oförändrade. Paritetstestet grönt oförändrat.

### T16b utfall (lokalt, `pw/perf_test.js`, 2026-12-29 20.20)

XIRR 3,998 % vid 2028-01-01 (facit 4,00), null vid 30 dagar – facit träffat. T16 oförändrat (5 950 kr, 4,64 %). Paritetstestet grönt oförändrat. Byggt i app `2026-12-29-ac` (XIRR-koden gick in i 29-ab utan bump – rättat): raden "Din avkastning (XIRR)" i Logg-fliken, "efter 12 mån" under första året.

## T17 Köpfilter: samma villkor vid köp som i hållregeln (ägarbeslut 2026-12-30, regel skriven före körning)

**Bakgrund:** 30 dec låg ACN på plats 25 i Momentum 25 med 12-1 = −7,8 % och kurs under SMA50 (Clenow 174 %, trendkvalitet 70). Rankningen (§ 3) kräver bara SMA200 och likviditet; 12-1 är ett hållvillkor (§ 6). En aktie kan alltså köpas vid en prövning och säljas på 12-1 vid nästa. Frågan: ska köpurvalet (§ 5) kräva det hållregeln kräver – och är kurs > SMA50 (30 av trendkvalitetens 100 poäng) avgörande?

| Variant | Regel vid köp (`backtest.py --strat buyfilter`) |
|---|---|
| **T17-a** | kandidat bara om 12-1 (kalendermånader, som hållregeln) > 0 |
| **T17-b** | kandidat bara om kurs > SMA50 |
| **T17-c** | båda |

Hållregeln, poängen och allt annat oförändrat. Diagnostik i A: hur många köp görs med 12-1 ≤ 0 respektive under SMA50, hur stor andel av dem säljs vid första prövningen, och deras avkastning mot övriga köp.

**Beslutsregel (TESTPLAN_2.0 § 9):** en variant går in i SPEC § 5 bara om Sharpe **och** Calmar är högre än A på hela perioden, Sharpe inte lägre än A i någon halva, det håller med dubbla kostnader och förskjutet kvartal, CAGR faller högst 2 pe och nedgången inte är djupare. Klarar både a och c väljs a (den enklare). Klarar ingen: 2.0 oförändrad, och ACN-fallet är ett pris modellen betalar för tidiga inträden i vändningar.

**Förväntan i förväg:** T17-a tar bort en del "köp och sälj nästa månad" men också tidiga inträden efter djupa fall (ACN +89 % på sex månader); nettot är oklart och troligen inom bruset. T17-b liknar T7/T10 (jämnare trender) som föll – SMA50-kravet väntas sänka CAGR.

**Andra variabler som övervägts men inte testas nu:** avstånd till rapportdatum (ingen historik – loggas sedan nov 2026 för ett gaptest 2027); återköpskarens efter hållregelsförsäljning (T5: 1 % återköps – irrelevant); minsta R²/volatilitetstak (T9/T10 föll); volymbekräftelse och RSI-filter (förkastade § 11); bredd som grind (T2 föll). Det som återstår att pröva på egna data 2027: gapsäljning och radar som avgörare.

### T17 utfall (Actions `test3.yml` run 52704829234, gren `test3-buyfilter`, 2026-12-30; 10 år t.o.m. 2026-12-29)

A i körningen: **47,1 % / Sharpe 1,36 / Calmar 1,13 / −41,6 %** (fönstret har rullat framåt sedan november – A var då 42,8–44,2 %). Diagnostik i A: **19 av 259 köp (7 %) gjordes med 12-1 ≤ 0**; 10 av dem såldes vid första prövningen; median-avkastning −2,8 % mot +0,6 % för övriga köp. 31 köp (12 %) gjordes under SMA50 – de gick *bättre* än snittet (median +3,5 %).

| Variant | CAGR | Sharpe | Calmar | Nedgång | Halvor | Dubbla | Q+1 | Utfall |
|---|---|---|---|---|---|---|---|---|
| T17-a 12-1 > 0 vid köp | 48,2 | 1,37 | 1,17 | −41,2 | 1,92 / 1,12 | 47,0 / 1,34 / 1,14 | **42,6 / 1,36 / 0,94** | faller på förskjutet kvartal |
| T17-b kurs > SMA50 vid köp | 45,2 | 1,29 | 1,18 | −38,5 | 1,70 / 1,04 | 44,1 / 1,26 / 1,14 | 47,4 / 1,50 / 1,16 | faller: Sharpe, halvor, dubbla |
| T17-c båda | 47,6 | 1,35 | 1,16 | −40,9 | 1,73 / 1,12 | 45,1 / 1,29 / 1,17 | 44,8 / 1,39 / 1,00 | faller: Sharpe, halvor, dubbla, Q+1 |

**Ingen klarar regeln – 2.0 oförändrad.** T17-a kommer närmast (+1,1 pe CAGR, Sharpe +0,01, bättre i båda halvorna och med dubbla kostnader) men tappar 3,8 pe och Sharpe 1,36 mot 1,47 när kvartalet förskjuts en månad – vinsten beror på vilka månader prövningarna råkar falla på, alltså brus. Den del av problemet som finns är liten: 7 % av köpen, och hälften av dem säljs månaden efter med ca −3 %. SMA50-kravet kostar avkastning (köpen under SMA50 har gått bättre än snittet – tidiga inträden i vändningar). ACN-fallet är därmed ett känt pris: modellen köper ibland en aktie med negativt 12-1 och säljer den nästa månad; i genomsnitt är det billigare än att utesluta den.
