# MomentumMate – läge 2026-12-19 (3.0 steg 6)

Regelverket står i `SPEC.md` (modell 2.0); handboken i `docs/HANDBOK.md` beskriver verktyget, arkitekturen och alla funktioner; testplanen i `TESTPLAN_2.0.md`. Detta dokument säger var saker står. Alla fyra finns i repots rot/`docs/` och i claude.ai-projektet (`claude/`).

## Sammanfattning

Modell 2.0 (Clenow 120 d) är validerad, specificerad och körs i appen sedan 5 nov. 18 nov kördes fyra strategitester (gapsäljning, riskbudget efter bredd, sektortak, omvänd volatilitet) med regel skriven i förväg – ingen klarade regeln, 2.0 står oförändrad (TESTPLAN § 9, SPEC § 11). Utvecklingslistan från 9 och 16 nov är genomförd. 18–20 nov: gränssnittet städat och likriktat (aktiekortens sidhuvud lika överallt, Börsdesken med flikarna Momentum 25 / Daghandel / Alla, radarn med nya flikar Mest ägda och Ackumulering, utfällbara sektorer, inga emojis), 1D-grafen över hela handelsdagen, riktkurser i det utfällda kortet, portföljinnehaven med i live- och analytikerurvalet. 23 nov: handbok skriven som utgångspunkt för 3.0.

**23 nov eftermiddag (3.0, steg 1):** riktkurser för hela universumet (`analysts.yml`, eget jobb: prioriterade dagligen + 600 roterande, fyllnadskörning av alla ~2 300 i dag; varje analyshus riktkursändring sparas → `pt30` = höjda/sänkta och medianändring senaste 30 dagarna, från första dagen). Historiken flyttad till `analysts_hist.json`. Fyra tester körda enligt `TESTPLAN_3.0.md` (regler committade före körning): T5 efterförsäljning visar att försäljningarna på hållregeln inte är onödiga (ersättarna slår de sålda med median 9 pe på 6 mån, 22 pe på 12 mån) → T6 SMA200-buffert stryks; T7 rekyl i upptrend faller; T8 sektor-rea har för få signaler (1 på tio år vid 25 %; vid 20 % slog den 2.0 i 0 av 5). **2.0 oförändrad.**

**23 nov, demoportföljen granskad** (start 14 nov, 1 000 000 kr): −4,8 % t.o.m. 20 nov mot OMXSPI −5,1 % och MSCI World −6,9 % i SEK – i linje med marknaden; innehaven är främst hälsovård/life science, inte tech. Två fel hittade och rättade: (1) översiktskortet visade värdet utan kassa (app c); (2) BLFS rankades nr 9 trots sista kurs 7 okt – köpordern kunde aldrig utföras och ca 50 000 kr låg oinvesterat. Nu får aktier utan ny stängning på 7 dagar poäng 0 i skannern (paritet med backtestet, SPEC § 16/§ 18) och demons order i sådana aktier stryks (app d). 10 aktier berördes i dag. BLKB köptes med 12-1 −20 % och säljs troligen 30 nov – samma beteende som backtestet.

**23 nov, informationstillägg (inget styr förslaget):** rekylzon (Fibonacci), rapportkalender med rapportreaktion, sektorflik i Börsdesken, radarns Stora insiderköp, låg bevakning och uppskattad 13F-inköpskurs, påminnelse inför månadsprövningen. Skannern räknar `fz`, `er`, `r3ly`, `qavg`; riktkursjobbet hämtar rapportdatum. Inget av detta krävde strategitest – det ändrar ingen rad. Rapportdatumen loggas för ett gaptest 2027.

**23 nov, kursfel rättat:** skanningen tog efterhandelns kurs som dagens kurs för USA-aktier när den körde efter stängningen (387 aktier avvek > 0,25 % den 20 nov). Rättat till officiell stängning – viktigt inför prövningen 30 nov, som räknas på kvällens skanning. Grafhuvudet i 1D/1V visade fredagens sista stapel medan övriga intervall visade livekursen (Visa 402,22 mot 406,53) – rättat.

**24 nov:** GitHub körde ingen av datakontrollens sex nattkörningar (inte heller måndagens skanningar). Kontrollen startades manuellt 09:36: gul (warn – 11 tysta, 15 flaggade av 2 293, inga egna innehav), ingen spärr. Appen startar nu kontrollen själv efter 04:20 UTC om den saknas (samma mekanism som skanningen), och den kan startas genom `.github/datacheck_request.txt`.

Kvar är uppföljning: månadsprövningen **30 november** – första under 2.0 och första som loggas. Radar som avgörare testas tidigast 2027 (analytikerrevideringar struket efter T12). Överlevnadsbias med Börsdata avvaktar.

## 3.0 – ombyggnad enligt DESIGN_3.0 (start 2026-12-16)

Arbetssättet i DESIGN_3.0 § 11: ett steg per version, paritetstestet grönt efter varje steg. Skisserna på designtavlan *MomentumMate – designskisser*.

**Steg 0 klart – app `2026-12-16-a` (städning och verifiering, ingen design rörd).**
- Död kod bort: 24 oanvända funktioner (Price target-resten `ptHTML`, kostnadsramverket `sizeWarn`/`netScore`/`viable`/`costPts`/`SLOPE`, `listExport`, `planStale`, `fzHomeHTML`, `radarBadge`, `rEvHTML`, `anSignals`/`anRow`, `spark`/`heroSvg`, `rebSheet` "Ombalansering – påminn mig", gamla migreringar `migrateTP`, `h.pk` från glidande stopp, SVAG-resten i `flagChip`, 1.0-jämförelsen i regelarket och `sc1`), fem oanvända infotexter (graf, hz, band, rot, dt) och 11 oanvända CSS-regler. 3 728 → 3 597 rader.
- Infotexterna Storlek, Kostnad, Regler, Förslag, Rankning och Portföljsignaler hade 1.0-siffror (22,6 %, 5 innehav, 12-1-poäng) – omskrivna efter SPEC § 3, 4, 8, 11, 14.
- **Tre avvikelser mot SPEC rättade efter ägarens beslut:** (1) trendfiltret § 3 – skannern nollar nu `sc2` under SMA200 (slår igenom i `data.json` vid nästa skanning), appen och paritetsreferensen rankar bara `a200`; (2) ÖKA vid likaviktning § 7 bara om hållregeln klaras; (3) det låsta målantalet `targetN` ("Ställ om" i storleksmodulen) borttaget – målantalet följer kapitalet (§ 4), sparade värden rensas vid start.
- Paritetstestet kör scenarierna två gånger: med skanningsdatum fryst till 2026-11-02 (fönstren öppna) och med verkligt datum. Grönt på båda. Lokal körning: Playwright mot `/usr/bin/google-chrome`.
- Ägarens beslut 2026-12-16: Mate-bubblan, Signalutfall (inkl. SHORT) och systerportföljen behålls. Bubblan, startskärmens startläge och hemskärmsikonen får en toning i vit/greige i 3.0 (steg 1 respektive steg 9).

**Steg 1 klart – app `2026-12-16-b` (palett och gemensamma komponenter, DESIGN § 1–3).**
- Paletten som CSS-variabler (botten #0E0F0E, text, dämpad, linje, greige, orange, grön, röd, blå, spotlight-modulen, upphöjd knapp), typsnitt Inter, inga ramar på moduler och kort.
- Sidhuvud lika på alla sidor: MomentumMate · skanningens datum/tid · kugghjul; sidrubriken (rullistan) i orange med greige pil; undersidor får tillbakapil + rubrik i orange. Sidfot med skissens streckikoner, aktiv i orange.
- Flikrader som text med orange streck; (i) längst till höger i Börsdeskens flikrad. Modulrubriker 11 px grå versaler med greige pil.
- Aktiehuvudet i tre rader med fasta kolumner (vikt/plats · ticker · landskod … kurs · dagens %; bolagsnamn … innehav · avkastning; signal · rapportdatum … momentumstapel 100 px). Flaggorna (DAGHANDEL, NYNOTERAD, blankning, struktur) ligger nu i det utfällda kortet; trendpilen borta. Rapportdatum visas alltid när det är känt – orange inom 14 dagar. Ej ägd aktie i topp 20 märks KANDIDAT, ägd aktie utanför portföljvyn ÄGS (greige). Innehav med gammal kurs får rött INGEN KURS 7 D / AVNOTERAD · REGISTRERA i stället för stapeln (§ 13.3).
- Mate-bubblan och startskärmen i vit/greige-toning (ägarens beslut). Hemskärmsikonen återstår (steg 9).
- Kvar till respektive steg: Hem-modulerna (steg 2), portföljvyn inkl. allokeringsfärger och emojis i modultexter (steg 3), Börsdeskens marknadsrad räknar "över SMA200" på topp 25 – ska räknas på hela marknaden (steg 4), radarns flikar som chips (steg 5).

**Steg 2 klart – app `2026-12-16-c` (Hem, DESIGN § 5 och § 13.4–5).**
- Hem är ombyggt: DRIFTSTATUS på en rad (skanning · datakontroll · live; SPÄRR i rött med orsak och startlänk) → varningsrad i orange under, en i taget (token går ut · ny version · säkerhetskopia) → KOM IGÅNG utan token (Lägg in token / Fortsätt utan) → PORTFÖLJ (summa, en rad per portfölj med UTV · % · CAGR; CAGR från första innehavsdatum, "–" under 30 dagar) → FÖRSLAG → BÖRSDESK · MOMENTUM 25 (topp 5 med stapel) → RADAR (tre senaste händelserna, "N NYA HÄNDELSER" sedan senaste Hem-besök, taggar ÄGS/TOPP 20/AKTIVIST) → NYHETER (fyra, med klockslag).
- FÖRSLAG-modulens lägen: Väntar (nästa prövning · om N dagar, påminnelsetexten de fem sista dagarna) → Fönster öppet (orange, leder till portföljvyn där omräkningen görs; långtrycksmenyn kommer i steg 8) → Räknad (N SÄLJ · N KÖP · N EJ REGISTRERADE; tryck fäller ut raderna som är kvar per portfölj) → Klar (KLAR, nästa prövning) · fönster passerat utan omräkning (orange, N dagar sedan) · spärr (FÖRSLAG EJ VALIDERAT – DATAPROBLEM). Modulen läser bara autoPlan-resultatet och loggen – ingen beräkning.
- Borta från Hem: Daghandel, Rapporter 14 dagar, Sök-modulen, nyhetstickern, det flytande "Ny version"-fältet (ersatt av varningsraden; Inställningar visar fortfarande versionen).
- Kvar: "Data kan inte hämtas – visar senast sparade" kräver en sparad kopia av data.json (Cache API via service worker, steg 9); i dag visar DRIFTSTATUS "Ingen kontakt med data · visar demodata" med Försök igen.

**Steg 3 klart – app `2026-12-16-d` (Portfölj, DESIGN § 6, § 13.1 delvis, § 13.3, § 13.5).**
- Alla portföljer: en modul per portfölj (namn i orange, värde, UTV · % · CAGR, rader Idag och Start) och ALLOKERING med bård, andel och vad −50 % betyder.
- Enskild portfölj: hero med samma kolumner, flikarna Innehav / Förslag N / Risk / Logg med (i). Innehav: INNEHAV · N, sortering VIKT/A–Ö/Förändring/Idag, aktiekorten enligt § 3, tomt läge med Lägg till innehav / Importera. Förslag: statusrad (N SÄLJ · N KÖP · N EJ REGISTRERADE), en modul per rad med åtgärd, belopp, antal, status (Registrerad datum / Ej registrerad / Avstådd) och förklaring (SPEC-paragraf), knapparna Registrera order / Avstå med orsak; BEHÅLL-raderna bakom "Visa alla N rader"; modulen OMRÄKNING med de två knapparna och kassa att placera; spärren i rött. Risk: sju moduler som i skissen (exponering som bårdar med varning, vikt mot band, volatilitet/nedgång, hållvillkor, marknadsbredd). Logg: avkastning sedan start mot Demo/OMXSPI/MSCI World och avvikelse mot modellen; transaktioner med filtren Alla/Öppna/Avstådda/Avvikelser, status på två rader, tryck fäller ut detaljer och knappar. Demo: DEMO-tagg, förklaringsrad, "Förslag auto", rader Automatiskt/Utförd.
- Bort: FÖRSLAG & SIGNALER-modulen med guldknapp, RISK-modulen, transaktionsloggen som ark (portföljmenyns "Transaktionslogg" öppnar Logg-fliken), den gamla datakontrollmodulen i portföljvyn (spärren står i Förslag-fliken och på Hem), samvariationsmodulen, emojis i portföljmenyn och notiserna.
- Kvar: portföljmenyn ligger fortfarande bakom ⋯ tills långtrycksmenyerna byggs (steg 8); Registrera order använder det gamla arket tills steg 7.

**Steg 4 klart – app `2026-12-16-e` (Börsdesk, Sök, Daghandel; DESIGN § 7, § 13.6).**
- Börsdesk: sidrubrik med rullista (utan flaggor/emojis), sökikon till höger, marknadsraden "N aktier · N % över SMA200 · Snitt topp 25 N" räknad på hela marknaden (tidigare på topp 25), flikarna Momentum 25 / Value / Daghandel med (i), kolumnrubrik # · AKTIE · KURS · I DAG, "Visa hela rankningen" och "Visa fler" som textlänkar. Hela rankningen visar bara rankade aktier (över SMA200 och likviditetsgolvet).
- Sök: rubrik Sök · N aktier, etikett TICKER, BOLAG ELLER ISIN, sökfält med rensa-knapp, "N TRÄFFAR" med aktiekort (Plats N på rad 3, ingen nummerkolumn), modulen "Inte i universumet?" med Slå upp, senaste sökningar som chips (sparas i telefonen).
- Daghandel: sidrubrik med staplarnas tid/källa till höger, flikarna Kandidater / Bredare / Utfall (logg) med (i), kort med Rel.vol på rad 2 och N/5 · BRYT/VÄNTA · Mått N med stapel på rad 3, under listan modulerna KRITERIER · N/5 (vilka visade aktier som klarar varje kriterium) och DAGHANDELSMÅTT 0–100. Modulen "Din aktie idag" och knappen "Handla idag" borta (§ 9); daghandelssidan per aktie nås från Mate-bubblans tips.

**Steg 5 klart – app `2026-12-16-f` (Radar och Nyheter, DESIGN § 3, § 7).**
- Radar: sidrubrik Alla investerare (rullistan med korta förvaltarnamn), "Radar OK HH:MM" till höger (orange "fel" om en källa fallerat), flikarna Institutionellt stöd / Små/medel / Säljs mest / Aktivister / Insiderköp / Sektorer / Sektorstyrka med (i) som fäller ut förklaringen. Listan som aktiekort enligt § 3: plats · ticker · kod … kurs · dagens %; bolagsnamn … placeringsändring (pil + antal, "Ny i listan") · ålder; "9 äger · 5 ökar · 1 ny" i greige … stödstapel 0–100 (röd flödesstapel i Säljs mest). Utfällt: stödets delar och en rad per förvaltare (kortnamn · Ny/Ökar/Minskar · 13F-kurs mot nu), Ägs av, knapparna Aktiekortet / Radar för aktien. "Visa fler" 40 i taget. Investerarkorten i översikten borta – förvaltarna nås i rullistan.
- Investerarsida: SENASTE RAPPORT (period · inlämnad, portföljvärde · innehav, nya/ökade/minskade/ut, eftersläpning), HÄNDELSER · MOT TOPP 20 OCH INNEHAV (ticker · Ökar N % / Ny · vikt / Minskar / Ut · 13F ~kurs, "Visa alla N händelser"), STÖRSTA INNEHAV (fem med ÄGS / TOPP 20, "Visa alla N"), OM FÖRVALTAREN (källa, status aktiv/inaktiv · n av N). ARK-fonder: innehav per datum, dagens köp/sälj.
- Aktiens radarsida (#/radar/t:TICKER): plats · poäng · institutionellt stöd 90 d, ÄGS AV, HÄNDELSER i samma radform. Inga flaggemojis eller tecken kvar i radarn (sektorstyrkans pilar är ikoner).
- Nyheter: rullistan Alla nyheter / Svenska källor, "Hämtat HH:MM" till höger, flikarna Alla / Innehav / Kandidater / Marknad med (i), listan grupperad per dag (I dag / I går / veckodag datum), varje nyhet som kort: ticker + ÄGS/KANDIDAT (eller MARKNAD) · klockslag · pil, rubrik, källa; tryck öppnar källan.
- Sök (rättning från steg 4): senaste sökningar visas även efter en sökning, orankade träffar märks "Ej rankad". App `16-g`: tomt sökläge visar modulen "Inte i universumet?" med förklaring (träffarna, "N TRÄFFAR" och Slå upp kommer när man skriver).

**Steg 6 klart – app `2026-12-16-h` (aktiekortet och fullskärmsgrafen, DESIGN § 4, § 13.2).**
- Det utfällda kortet har samma stomme från alla sidor (Börsdesk, portfölj, Radar, Sök, Daghandel, aktiesidan): sektioner med rubrik och pil (tryck fäller ihop; läget minns under sessionen) – OM BOLAGET (sektor · börsvärde, beskrivning) → GRAF (kurs · valuta · förändring i valt intervall, expandera-ikon, kurs + SMA50 greige + SMA200 blå, 1D/1V/1M/3M/1Y/2Y/5Y, 3M som standard) → HANDELSPLAN (12 rutor: Upplägg, Köp, Entry, Mål, Stopp, 12-1, SMA50, SMA200, Poäng, 52L, 52H, Från 52H; knappen Registrera order) → INNEHAV (bara portfölj: Antal · GAV, Värde, Vikt mot mål med band, Köpt · plats; knapparna Köp/Sälj/Omfördela/Ändra tills långtrycksmenyn i steg 8) → SIGNALER (Status, Orsak, Senaste prövning, Nästa prövning) → FLAGGOR (Volymbalans, Stöd / motstånd, Under ATH, Blankning, Struktur, Lägre toppar, Daghandel, Nynoterad) → POÄNG 2.0 (Clenow 120 d, Trendkvalitet, Överhettning, Summa · plats) → RAPPORT → ANALYTIKER → RADAR (stöd · ägare · tre senaste händelserna, "Utökat i radar") → NYHETER (tre senaste). Flaggchipsen överst i kortet, rekylzonstexten, analytikerblocket och "+ Portfölj" är borta (§ 9) – allt står i sektionerna.
- Aktiesidan (#/stock/TICKER) är nu samma kort, utfällt, med tillbakapil.
- Fullskärmsgraf (#/chart/TICKER): ticker · bolag · kurs · förändring och kryss överst, grafen fyller skärmen (liggande när telefonen vrids; stående visar hinten "Vrid telefonen"), bården längst ned med 1D…5Y och lagren Ljusstakar · Volym · Handelsplan · Rekyl · SMA50 · SMA200 (orange streck = på). Grafen i 3.0-paletten: kurs grön/röd, SMA50 greige, SMA200 blå, Köp grönt band, Rekyl blått band, Mål orange, Stopp röd; inga tecken (▲▼⇅) kvar. Stöd/motstånd och svängpunkter visas inte längre som lager (värdena står i FLAGGOR).
- App `16-i` (ägarens test): fullskärmsgrafen ritas liggande (roterad) i stående läge så att den fyller skärmen när telefonen vrids oavsett rotationslås, och ritas om vid vridning; köp- och rekylbanden ljusare (14/12 %) med etiketterna ovanpå kursen; inga animationer vid lagerbyte (grafen blinkade); 6M tillbaka i intervallen.
- App `2026-12-19-a` (ägarens beslut 19 dec): Mate-bubblan omvänd – svart klot med beige toning (ljus uppe till vänster, beige kantljus nere till höger, liten spegling, tunn beige kontur) som framhäver rundningen; ansiktet i ljus beige.
- App `2026-12-19-b` (ägarens beslut): NYHETER på Hem rullar som i 2.0 (åtta nyheter i ett 132 px fält, mjuk rullning, tickern i vitt mot grå rubriktext, klockslag till höger); rullningen stannar vid sidbyte.
- App `2026-12-19-c`: DRIFTSTATUS visar datakontrollen som OK även när den är gul (körd, avvikelser under spärrgränsen) med en förklaringsrad "N tysta och N flaggade av N aktier – ingen åtgärd krävs"; har kontrollen inte körts visas ett orange kryss och raden "Datakontrollen har inte körts … Starta kontrollen" (spärr fortsatt i rött). Mate-bubblan efter originalet: toning från kanterna inåt utan kontur, ljus uppe till vänster, mjukare mun och ögon (oskärpa + svag glöd).
- App `2026-12-19-d`: på Nyheter-sidan har tickern samma storlek och stil som ordet MARKNAD (11 px versaler, vit).
- App `2026-12-19-e` + `scanner.py`: Nasdaq-100-listan hämtas i turordning Nasdaq API (två försök, 45 s) → Wikipedia (pandas) → Wikipedia (HTML-tabell direkt) → slickcharts → stockanalysis → senast lyckade lista → inbyggd; tidigare föll både API:et (timeout 20 s) och Wikipedia-tolkningen, och appen visade en röd BOLAGSLISTOR-ruta trots att listan från två dagar tidigare användes. Appen visar nu bara en dämpad rad när en sparad lista (≤ 14 dagar) används och rött bara när ingen färsk lista finns. Börsdeskens Value-flik: förklaringstexten flyttad till (i) → fliken Value; listan har rubriken "N AKTIER".
- App `2026-12-19-f`: Mate-bubblan med spotlight från övre vänstra hörnet (beige som tonar diagonalt till nära svart i nedre högra), kantljuset bara på den belysta sidan; mun och ögon tonade (ljus beige uppe till vänster → mörkare beige nere till höger, mjuk kant) i stället för solida.
- App `2026-12-19-g`: Mate-bubblan orange (variant B: spotlight ljus orange uppe till vänster → mörk brunorange nere till höger, munnen ljus till vänster och mörkare till höger). Nyheter: Hem-fältet och Nyheter-sidan visar alla sparade dagar (datum i högerkanten för äldre nyheter, klockslag i dag; "Visa fler" 80 i taget), fliken Innehav bara verkliga portföljers aktier (demo borta), marknadsnyheter märks alltid MARKNAD (ticker efter i grått när nyheten matchats mot en aktie), aktienyheter ticker + ÄGS/KANDIDAT.
- App `2026-12-19-h` (ägarens val D): Mate-bubblan orange botten med svart toning (spotlight orange uppe till vänster → nästan svart nere till höger), mun och ögon mörka (#1E1612, mjuk kant); den dekorativa bågen ovanför ögonen borttagen.
- App `2026-12-19-i` + `scanner.py`: radarlistans stapel på rad 3 är institutionellt stöd 0–100 (DESIGN § 3), inte momentum – den ritas nu i greige så att den inte förväxlas med den gröna momentumstapeln på Börsdesk/Portfölj. Skannern: Nasdaq-100 får ytterligare källan Wikipedias API (wikitext) och en beskrivande User-Agent mot Wikipedia (generisk UA gav en sida utan medlemstabellen; slickcharts svarar 403 från GitHub).
- App `2026-12-19-j`: Mate-munnen och ögonen som toning svart → orange, mörk i vänster mungipa och ljus orange i höger (mjuk mörk skugga under).
- App `2026-12-19-k`: Mate-arket i 3.0-form – flikarna Just nu / Marknad med orange streck; Just nu: ATT GÖRA (säljsignaler, minska/öka, dataproblem, dagsaktie – det som kräver handling) och LÄGET (utbrott, starkast momentum, daghandel, bredd) som rader etikett · text · pil, därunder FRÅGA MATE med snabbfrågor och fält; Marknad: Dina portföljer i dag, Stora rörelser i innehaven (≥ 4 %), Rapporter inom 7 dagar, Bredd per börs, marknadsvarning, nyheter Makro / Europa och Norden / Asien. Inga emojis; demoportföljen räknas inte som innehav. Mate-ikonen: ögonen svarta, munnen i mellantoner ljusare vänster → mörkare höger.
- App `2026-12-19-l`: Mate-ikonens spotlight med större spridning – ljuset når längre diagonalt från övre vänster mot nedre höger, större spegling.
- App `2026-12-19-m`: Mate-munnen med skarpa kanter i mörk orange (#8A4214) med svag toning mot svart åt höger; ingen oskärpa eller glöd kvar.
- App `2026-12-19-n`: Mate-ikonen mörkare i nedre högra hörnet (skugglager diagonalt mot spotlighten) så att basen känns skuggad.
- App `2026-12-19-o`: basskuggan rundad som en halvmåne längs kanten (följer klotet upp åt vänster och höger, drar sig tillbaka vid höger mungipa så att munnens kontur syns).
- App `2026-12-19-p`: Mate-skuggan når högre upp längs båda sidorna; portföljsaldot i topprutan kortas aldrig med punkter (20/24 px, kolumner 54 px), raderna Idag/Start tätare; demoportföljen säljer själv innehav som förlorat sin kurs (avnoterat/uppköpt/handelsstopp) till sista kända kurs – som backtestet – i stället för att visa varningen "kan inte uppdateras" för evigt.
- App `2026-12-19-q`: raderna Idag/Start i portföljrutorna ännu tätare (radavstånd 1 px, radhöjd 1,25).
- App `2026-12-19-r`: momentumstapeln (Börsdesk, Portfölj, Sök, Hem, aktiekort) i greige som radarns stödstapel. Observera att radarns stapel visar institutionellt stöd 0–100 (bredd + flöde + färska), inte momentum (DESIGN § 3) – därför kan NVDA ha tom momentumstapel (under SMA200 → poäng 0) men en fylld stödstapel i radarn.
- App `2026-12-19-s`/`-t`: Mate-munnens toning provades vänd (mörk vänster → ljus höger) och ändrades tillbaka efter ägarens beslut – munnen är mörk orange i vänster mungipa och tonar mot svart åt höger (som i 19-m).
- App `2026-12-19-u`: alla staplar på rad 3 i orange (momentumstapeln på Börsdesk/Portfölj/Sök/Hem/aktiekort och radarns stödstapel; Säljs mest fortsatt röd).
- App `2026-12-19-v`: startskärmen med lite orange – leendet i Mate-ikonens orange toning (mörk → orange → ljus) och "Mate" i ordmärket orange; ögonen, den svaga bågen och den stora bågen nere till vänster kvar i vitt/greige.
- App `2026-12-19-w`: Mate-ikonens spotlight något smalare (radie 1,05 → 0,96, tonstegen tätare, mindre spegling).
- App `2026-12-19-x`: startskärmen – leendet tillbaka i greige, i stället är den stora bågen nere till vänster orange (mörk nederst → ljus orange upptill); "Mate" fortsatt orange.
- App `2026-12-19-y`: "Mate" i ordmärket MomentumMate i sidhuvudet orange på alla sidor (tidigare greige).
- App `2026-12-19-z`: portföljsaldot i rutorna större (26 px i översikten, 30 px i hero) på en egen rad med "SEK" i grått efter beloppet; kolumnrubrikerna UTV · % · CAGR på raden under.
- App `2026-12-20-a`: även Daghandelns stapel (daghandelsmåttet, var grön) och radarns Säljs mest-stapel (flödet, var röd) i orange – alla staplar på rad 3 har nu samma kulör; även `.bar` (daghandelsmåttet i det utfällda kortet) orange.
- Kvar: nivåetiketter ligger fortfarande fast i grafen (§ 4 säger tryck på linjen visar värdet) – tas med långtrycksmenyerna i steg 8 om ägaren vill; Registrera order använder det gamla arket tills steg 7.

**Steg 7–9 återstår** (ordning i DESIGN_3.0 § 11): palett och gemensamma komponenter → Hem → Portfölj → Börsdesk/Sök → Radar/Nyheter → aktiekort och fullskärmsgraf → bottom sheets → långtrycksmenyer → service worker, notiser (§ 12) och hemskärmsikon.

## Gällande versioner (repo MomentumMate/MomentumMate)

- `index.html` **2026-12-20-a** (Daghandel/Säljs mest-staplar orange; 19-z saldo större med SEK; 19-y Mate orange i sidhuvudet; 19-x startskärm: nedre bågen orange; 19-w Mate spotlight smalare; 19-v startskärm med orange leende; 19-u staplar orange; 19-t Mate-munnen tillbaka ljus vänster → mörk höger; 19-s munnen vänd, provad; 19-r momentumstapel greige; 19-q Idag/Start tätare; 19-p Mate sidoskugga, saldo utan punkter, demo säljer avnoterade; 19-o Mate rundad basskugga; 19-n Mate skugga nere till höger; 19-m Mate-munnen skarp, mörk orange→svart; 19-l Mate spotlight bredare; 19-k Mate-arket i 3.0, svarta ögon; 19-j Mate-munnen svart→orange; 19-i radarstapeln greige; 19-h Mate orange→svart med mörk mun; 19-g Mate orange, nyheter alla dagar och rätt flikar; 19-f Mate spotlight + tonat ansikte; 19-e listvarning dämpad, Value-text till (i); 19-d nyhetstickern 11 px; 19-c driftstatus-texter, mjukare Mate; 19-b rullande nyheter på Hem; 19-a Mate-bubblan svart/beige; 16-i steg 6 + grafrättningar; 16-h steg 6; 16-g tomt sökläge; 16-f steg 5; 16-e steg 4; 16-d steg 3; 16-c steg 2; 16-b steg 1; 16-a steg 0, se ovan; före det 2026-12-01-b: 1 dec-b: nyhetsfiltret fungerar även när man kommit in via en enskild nyhet; 1 dec-a: grafens handelsplan visar Mål 1, Inträde, Köpzon och Stopp även när nivåer ligger utanför intervallet – kantmarkering; SMA-knappen förklarar sig i 1D/1V; 25-g: fliken Price target borttagen ur Börsdesken efter T12, riktkursen kvar på aktiekortet; 25-f: Price target med varning efter T12; 25-d–e: daghandelssidan med knapparna Kandidater och Bredare, rättad tom lista, infotexter med rätt kriterier och daghandelsmåttet; 25-c: modulen REKYLZONER borttagen från startsidan efter T11; 25-b: rekylzonens text – procenten är rekylen, zonen bruten under angiven kurs; 25-a: radarlistan slår ihop aktieslag – GOOG/GOOGL m.fl. – till ett bolag; 24-z: säkerhet – innehaven till Actions-variabeln LIVE_WATCH i stället för publika live_watch.json, påminnelse om säkerhetskopia, tokenkontroll; 24-y: Rapport-texten gul; 24-x: topp 3 utan guldrutor; innehavens signalknappar linjerar med tickern; 24-w: Value visar hela listan med Visa fler; 24-v: RISK-modulens pil liten och gul som övriga; 24-t–u: N/5 i daghandeln gul och tryckbar, "Rapport ÅÅMMDD"; 24-s: tryck på signalknapp eller RAPPORT/NYNOTERAD/DAGHANDEL visar förklaringen; 24-r: sidhuvudets signaler enligt ägarens val – knappar STÖD/MOTSTÅND, VOLYMBALANS, NEDTREND, UNDER ATH, BLANKNING; vit text på tickerraden RAPPORT, NYNOTERAD, DAGHANDEL; 24-q: signalen SVAG borttagen; 24-p: VOLYMBALANS grön när köpvolymen dominerar, röd när säljvolymen dominerar; 24-o: rapportknappen vit; 24-n: blankningsknappen "BLANKNING N%" – röd från 10 %, gul 5–10 %; 24-k–m: förklaring av placeringspilen, fliken heter Momentum, signalknapparna utan ikoner och rapportchippet "Rapport ÅÅMMDD"; 24-j: radarlistans förklaring fälls ut med ⓘ i rubriken; 24-i: flaggorna i sidhuvudet – veckovisa lägre toppar heter LÄGRE TOPPAR N V, marknadsstrukturen lägre toppar och bottnar heter NEDTREND, dubbletter visas aldrig; 24-h: Price target – rekommendationen först i raden, fet, grön för köp/starkt köp, gul för behåll, röd för sälj; 24-g: Price targets textrad inne i kortets sidhuvud, i linje med tickern och bruten vid kurskolumnen; 24-f: Price target visar alla aktier med riktkurs, 50 i taget med Visa fler; 24-e: radarn som en sammanvägd lista, Institutionellt stöd 0–100, med Små och medelstora, Säljs mest, Aktivister, Stora insiderköp, Sektorer och Sektorstyrka; 24-d: sammanvägt daghandelsmått och daghandelslogg med utfall; 24-c: appen startar nattens datakontroll om den uteblivit; 24-b: en gemensam ordning för daghandeln – relativ volym – på startsidan, i Börsdesken och på daghandelssidan; flaggor för Polen, Österrike, Irland, Portugal; 24-a: handelsplanen räknar rekylzonen som stöd/motstånd – planen och zonen motsäger inte längre varandra (MRVL); l: Börsdesken Momentum 25 / Value / Price target / Daghandel, Sektorstyrka i Radarn, all poängvisning = 2.0 – momentumstapeln visade 1.0-poängen; k: appen startar skanningen själv när ett schemalagt pass uteblivit; j: aktiekortet – rutan Plats borttagen, Poäng (2.0) på dess plats, Från 52H ny; rekylzonens lager säger till när zonen saknas eller ligger utanför grafen; h–i: varje grafintervall visar sin egen förändring, dagsdatum i UTC; g: grafhuvudet i 1D/1V visar livekursen när den är nyare än staplarna; f: rapportkalender, sektorflik, stora insiderköp, låg bevakning, 13F-inköpskurs, påminnelse inför månadsprövning; e: rekylzon i aktiekort, graf och startsida; d: demoorder i aktier utan ny kurs stryks; c: översiktskortet inkl. kassa; b: analytiker för hela universumet). Före det 2026-11-20-l. Sedan 18 nov: insättningar/uttag (az), allokeringsvy (az), 1D över hela sessionen med svenska klockslag (bd), grafhuvud = sidhuvudets kurs (be, j), gamla poängmodulen bort och flikar per marknad (bc, g), live_watch.json (bc), sidhuvud bara bolagsnamn och radbrutet (bf, bg), radar: hela texten, inga emojis/ikoner, knappordning, tickern → aktiesidan, gul trekant, Mest ägda, Ackumulering, sektorer utfällbara (bh–f), analytiker i kortet (a), kortens högerblock lika (h), daghandelskort som Momentum 25 (i, k, l).
- `scanner.py` – Nasdaq-100 med fem källor och HTML-reserv (2026-12-19); trendfilter `sc2 = 0` under SMA200 (2026-12-16); live-urvalet läser `LIVE_WATCH` (appens portföljinnehav). `analysts.py` – samma urval. `backtest.py` – `--strat`. `parity_test.js` – fryst datum (2026-12-16). `radar.py`, `datacheck.py` oförändrade sedan 16 nov.
- Workflows (Python 3.13): scan (12 körtider, grind), datacheck (6), radar (4; radar + analytiker), daytrade (från appen), news (15 min), parity, backtest (`strat`), diagnos, lookup.
- Hemligheten `RADAR_CONTACT` finns. Ägarens app har GitHub-token och Finnhub-nyckel.

## Beslut (ägaren)

- 2026-11-05: modell 2.0, kostnadsläge 7, fullt läge 20, datakontroll som spärr.
- 2026-11-06: inga nya köp mellan prövningarna under utvecklingsfasen; säljrader följs; likaviktning genomförs.
- 2026-11-09: handel pausad till 30 nov; portföljerna töms inte; demoportfölj; radar som information.
- 2026-11-11/16: radarn i Börsdesk-stil; 24 förvaltare, inga banker/privatpersoner, Form 4; riktkurser som information.
- 2026-11-18: strategitester gap/riskbudget/sektortak/omvänd volatilitet – ingen ändring; radar/revideringar som avgörare 2027; överlevnadsbias/Börsdata avvaktar.
- 2026-11-20: kortens högerblock två rader när aktien inte ägs; riktkurser bara på aktiekortet, inte i radarn.
- 2026-11-25: efter T11–T14 (rekylzon, riktkurser, kombinationer) – 2.0 oförändrad; REKYLZONER bort från startsidan, Price target bort ur Börsdesken, revideringar som avgörare 2027 struket. Börsdata (Pro+, en provmånad för att kontrollera avnoterade bolag, rapportdatum och USA-täckning inför ett kvalitetstest) tas upp **efter månadsprövningen 30 november**.

## Resultat – sammanfattning

| Körning | Svar |
|---|---|
| #72 | T+1 −2 pe, slippage −1 pe; likviditetsgolv i kronor faller |
| #73 | P3-basis ny referens: 34,1 % / 1,11 / −44 % |
| #74/#76/#79 | Clenow 90–180 d slår P3; 120 d: 42,8 % / 1,20 / 1,00 / −43 % |
| #78/#83 | 7 innehav i kostnadsläge |
| #80 | 20 innehav i fullt läge |
| #81 | Överlevnadsbias nedre gräns: 44,0 → 36,4 %; bara S&P 500 31,7 → 17,5 |
| #82 | 2.0 faller mindre i snabba nedgångar, mer i utdragna |
| strat 2026-11-18 | A = 43,2 / 1,25 / 1,03 / −42,0. Gap, bredd, sektortak, omvänd volatilitet – alla faller på regeln. Ingen ändring. |
| test3 2026-12-01 | T15 studsen efter kraftiga fall: sålda aktier studsar (+5 % på 1 mån, +10 % efter marknadsfall) men ersättarna går om från 3 mån och mest just efter kraftiga fall. Ingen fördröjningsregel. Ingen ändring. |
| test3 2026-11-25 (3) | T13/T14 kombination: 2.0 blandad med Berkshire, S&P 500 eller defensiv lågvolatilitet – ingen blandning ger högre Sharpe; nedgång 7–9 pe grundare med Berkshire till priset av 8–14 pe CAGR. Ingen ändring. |
| test3 2026-11-25 (2) | T12 riktkurser (USA 2015–2026): störst uppsida −3,2 pe på 6 mån, sämre än minst uppsida → varning i Price target; revideringar ~1 pe → 2027-testet stryks. Ingen ändring. |
| test3 2026-11-25 | T11 rekylzonen som köpläge: zonen 0,5 pe sämre än toppen på 6 mån, 69 % bryter zonen inom 3 mån – klarar inte regeln. Ingen ändring. |
| test3 2026-11-23 (2) | T9 volatilitetstak och T10 jämna trender – alla faller (CAGR 22–39 mot 42,8). Ingen ändring. |
| test3 2026-11-23 | T5: sålda slår ersättaren i 43 % (6 mån), median −8,9 pe; återköp 1 % → T6 stryks. T7 rekyl: 35–40 % mot 42,8, faller. T8 sektor-rea: för få signaler. Ingen ändring. |

**Förväntan (SPEC § 14): 20–25 % per år, nedgång −50 %.**

## Drift

- Skanning 3–4 gånger per dygn; datakontroll grön/warn dagligen; radar och analytiker dagligen (13F-batchen för Q3 kom in t.o.m. 16 nov; nästa mitten av februari – 13D/G, ARK, insyn och Form 4 är dagliga).
- Intradag: live-jobbet hämtar staplar för portföljinnehav + bevakning + topp 20 + kandidater när det startas från appen; GitHub kör schemat 1–2 gånger per dag.

## Kända fel och fynd (öppna)

- Live-jobbet kör sporadiskt på schema; källa och tid visas; startlänk i appen.
- ARK: tre av sex fondfiler uppdateras inte på ark-funds.com.
- Dagsserien i graferna får dagens punkt först efter kvällens skanning (grafhuvudet visar livekursen med notering).
- Parallella backtest-körningar skriver över varandras `backtest.json` – loggarna är facit. `test3.yml` publicerar per jobb på egna grenar.
- Commit 37814e8 fick av misstag med wheel-filer (borttagna i nästa commit, finns kvar i historiken).

## Handel

- Paus för nya köp. **30 november:** "Räkna om hela prövningen på dagens data" på månadens sista stängning, handla hela listan dagen efter; varje rad registreras eller avstås med ✕ + orsak. Nvidia under SMA200 sedan 5 nov → ⏳. Demoportföljens första månadsprövning sker automatiskt.
- Rutin efter affärer: "Innehav till skannern" (`holdings.txt`); registrera insättningar/uttag.

## Återstår

**Uppföljning**
1. 30 nov: första månadsprövningen under 2.0 – förslag, förklaringar, logg, ✕-flödet, demoportföljen.
2. Kontroll av Form 4/analytikerdata efter en veckas körningar; ARK:s fondfiler.

**Utveckling (3.0 – inget beslutat; kandidater i HANDBOK § 8)**
3. Överlevnadsbias vidare och lönsamhetsfilter (Börsdata) – avvaktar.
4. Daghandelsloggen (start 2026-11-24): utvärdera måttet när minst 60 kandidater har utfall (ca två veckor), sedan månadsvis.
5. Strategitest 2027 på loggens egna data: gapsäljning, omvänd volatilitet, radar som avgörare (revideringar struket efter T12) (pt30 samlas nu för hela universumet).
5. Avknoppningar i paritetstabellen; notiser.

## Arbetssätt

Se HANDBOK § 7 och `CLAUDE.md` i repots rot (läsordning och regler för varje ny session).
