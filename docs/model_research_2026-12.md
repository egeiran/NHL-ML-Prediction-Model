# Bedre modell før kamp: hva jeg fant

3. desember 2026. Fase 1: undersøkelse. Ingenting er satt i produksjon. Planen ble skrevet først og ligger i [model_research_prereg.md](model_research_prereg.md). Commitene er slått sammen, så rekkefølgen vises ikke i git-historikken.

## Konklusjon

Ja: en modell med lagtall fra NHLs stats-API (A7) slår dagens modell (M1) på log loss, med vektet Δ −0,0049 [−0,0072, −0,0026] på de sju sesongene som var urørt da den ble låst, og −0,0046 [−0,0067, −0,0025] på alle elleve (bedre i 11 av 11, alle forhåndsbestemte krav oppfylt). Gevinsten er skarpere sannsynligheter, ikke bedre kalibrering (vektet stigning 0,94 mot 0,99 for M1), og NT-markedet er fortsatt bedre.

Det tilsvarer rundt 13 flere riktige vinnere per sesong (siste fem sesonger, 95 %-intervall ca. 1–24). Log loss-gevinsten er minst like stor som den MoneyPuck-modellen M5 hadde (−0,0042 mot −0,0036 uvektet), uten MoneyPuck og uten skudd for skudd.

Skudd for skudd (steg 2) er ikke hentet. Tallene taler mot å hente det nå.

## Hva som er nytt i modellen

M1 vet bare hvem som har vunnet (Elo) og hvem som spilte i går. Det som mangler, er hvem som har styrt spillet. To enkle lagratinger gir nesten alt:

| Ledd | Hva det er | Hvordan det oppdateres |
| --- | --- | --- |
| `ne` | Målforskjell per kamp, uten mål i tomt mål, 3 mot 3-overtid og straffekonkurranse | Treg: K 0,011, 65 % tas med til neste sesong |
| `evs` | Andel av skuddene på mål når lagene er like mange på isen | Rask: K 0,12, 50 % tas med til neste sesong |
| `home_b2b`, `away_b2b` | Som i dag | Som i dag |

Begge ratingene er justert for motstander (som Elo): r ← r + K · (observert − (r_hjemme − r_borte + ligaens hjemmesnitt)). Sluttspillkamper oppdaterer ratingene, men brukes ikke i trening eller test. Selve modellen er som før: multinomisk logistisk på fire tall, trent på 2010/11 og framover uten vekting, deretter q for overtid. K og c over er det nøstede valget for 2026/27; i testen velges de på nytt for hver sesong, og de er stabile (`ne` 0,011–0,015, `evs` 0,12 fra 2020/21).

Skuddandelen er ikke nok alene (A7s: dårligere enn M1). Det er kombinasjonen som virker. Back-to-back er viktigere her enn i M1: uten det faller gevinsten til −0,0026.

## Kravene

| Krav (bestemt på forhånd) | Resultat A7 | |
| --- | --- | --- |
| 1. Vektet Δ, hele intervallet under null | −0,0046 [−0,0067, −0,0025] | oppfylt |
| 2. Bedre i minst 8 av 11 sesonger | 11 av 11 | oppfylt |
| 3. Ikke dårligere siste tre samlet | −0,0047 [−0,0077, −0,0015], bedre i alle tre | oppfylt |
| 4. Vektet Δ under null på de sju urørte sesongene | −0,0049 [−0,0072, −0,0026], 7 av 7 | oppfylt |
| 5. Ordinær tid (3-veis) ikke dårligere | −0,0048 vektet | oppfylt |
| 6. Vektet kalibreringsstigning 0,90–1,10 | 0,94 | oppfylt |
| 7. Minst 70 % av gevinsten med én kamp gamle tall | 86 %, −0,0040 [−0,0060, −0,0018] | oppfylt |

Uvektet: −0,0042 [−0,0060, −0,0025]. Log loss går fra 0,6697 til 0,6655. Treff 58,5 % → 59,5 %. Halveringstiden i vektene betyr lite: to år gir −0,0048, fem år −0,0045, ingen vekting −0,0042. Uten 2020/21: −0,0047.

| Sesong | n | M1 | A7 | Δ A7 | M5 (MoneyPuck, fra model_eval) | Treff M1 | Treff A7 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 2015/16 | 1230 | 0,6819 | 0,6753 | −0,0066 | −0,0048 | 685 | 715 |
| 2016/17 | 1230 | 0,6736 | 0,6707 | −0,0029 | −0,0036 | 718 | 731 |
| 2017/18 | 1271 | 0,6704 | 0,6686 | −0,0018 | −0,0022 | 748 | 763 |
| 2018/19 | 1271 | 0,6763 | 0,6737 | −0,0026 | −0,0013 | 743 | 737 |
| 2019/20 | 1094 | 0,6809 | 0,6764 | −0,0045 | −0,0017 | 603 | 618 |
| 2020/21 | 868 | 0,6594 | 0,6565 | −0,0029 | −0,0047 | 527 | 534 |
| 2021/22 | 1312 | 0,6499 | 0,6443 | −0,0056 | −0,0045 | 828 | 843 |
| 2022/23 | 1312 | 0,6593 | 0,6533 | −0,0060 | −0,0048 | 807 | 800 |
| 2023/24 | 1312 | 0,6592 | 0,6570 | −0,0021 | −0,0021 | 785 | 809 |
| 2024/25 | 1312 | 0,6650 | 0,6599 | −0,0051 | −0,0043 | 767 | 771 |
| 2025/26 | 1312 | 0,6904 | 0,6843 | −0,0060 | −0,0050 | 701 | 728 |
| **Vektet** | | 0,6698 | 0,6652 | **−0,0046** | −0,0039 | | |
| 2026/27 t.o.m. 1. des. (sluttsjekk, ikke brukt til valg) | 444 | 0,6703 | 0,6626 | −0,0077 [−0,0156, +0,0005] | – | 248 | 264 |

Forskjellen mellom A7 og M5 er ikke testet kamp for kamp (M5 er ikke kjørt på nytt, av hensyn til valget om MoneyPuck). Les det som «minst like bra», ikke «bedre».

**Kalibrering.** Gevinsten er skarpere informasjon, ikke bedre kalibrering. Stigningen er 0,94 vektet mot 0,99 for M1; uvektet 0,99 mot 1,06. Gjennomsnittlig avvik per bøtte er 0,6 mot 0,8 prosentpoeng. I de tre siste sesongene er begge for sikre (A7 0,87 [0,74, 1,00], M1 0,88 [0,76, 1,02]), nesten bare på grunn av 2025/26 (0,68 og 0,59). Et kalibreringslag hjalp ikke (C5).

## Hva som ikke virket

- **Bedre sesongstart er ikke løst.** Første 19 kamper: Δ −0,0016 [−0,0045, +0,0013]. Delt opp: 0–4 kamper +0,0005, 5–9 −0,0104, 10–19 +0,0018. Bare 5–9 skiller seg klart fra null. Det er samme mønster som M5 hadde, svakest på 10–19. Så langt i 2026/27 kommer gevinsten derimot før kamp 20 (−0,014 / −0,009 / −0,010) og ikke etter (+0,001). Hver gruppe er på 84–161 kamper, så det er støy, og årets −0,0077 er ingen bekreftelse i seg selv. Større K tidlig i sesongen ga ingenting å snakke om. Spillerbasert utgangspunkt (åpningslagets produksjon og istid forrige sesong) ga ingenting. Det ene som hjalp litt, er at sluttspillet teller med i ratingene (−0,0003 i utviklingen, −0,0002 uvektet på alle 11). Hoveddelen av gevinsten kommer etter kamp 20 (−0,0052).
- **Keeper:** null med antatt starter, i fire innstillinger av keeperratingen (krymping 200–2 000 skudd; 0,0000–0,0001 dårligere enn uten). Antatt starter traff 67 %. Med fasit på hvem som startet (et orakel som ikke kan brukes) er gevinsten 0,0002 [−0,0005, +0,0000] oppå A7. Det er taket for en keeperrating bygd på redningsprosent.
- **Spesiallag:** mål og skudd i overtall ga nær null utover de to leddene (0 i utviklingen, −0,0003 vektet på alle 11).
- **Hvile og reise** utover back-to-back: null eller litt dårligere.
- **Vekting av treningsdata, løpende hjemmefordel:** null (±0,0000–0,0002).
- **Gradient boosting:** dårligere enn logistisk. **Poisson:** omtrent likt, mer underkonfident. **Snitt av to modelltyper:** likt.
- **Skudd vektet etter skuddtype («xG light»):** likt med vanlige skudd på utviklingssesongene, men blant de beste på de siste sesongene (B10b, B7c). Et svakt hint om at skuddkvalitet betyr mer nå.

Platået er bredt: rundt 60 varianter som kombinerer skudd og mål (eller Elo) ligger mellom −0,0040 og −0,0049 vektet. Forskjellen mellom dem er støy. Det er et godt tegn for A7, og en grunn til ikke å jakte videre på features av samme type.

## Har ligaen endret seg?

Ja, og du har rett om målene. Men det endrer lite for hvem som vinner.

| Snitt per kamp | 2010–15 | 2018/19 | 2021–24 | 2025/26 | 2026/27 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Mål i ordinær tid, begge lag | 5,2–5,3 | 5,8 | 6,0–6,1 | 6,0 | 6,1 |
| Kamper avgjort med tre mål eller mer | 30–32 % | 40 % | 41–42 % | 39 % | 39 % |
| Mål i tomt mål, begge lag | 0,18–0,24 | 0,32 | 0,33–0,36 | 0,39 | 0,36 |
| Skudd på mål per lag | 29–30 | 31,5 | 30,3–31,6 | 27,8 | 27,3 |
| Mål per 100 skudd (uten tomt mål) | 8,5–8,8 | 8,8 | 9,0–9,4 | 10,1 | 10,6 |
| Hjemmeseier inkl. OT | 52–57 % | 53,7 % | 52–54 % | 52,2 % | 51,8 % |

- **Mål:** opp 15 %, men det meste kom i 2017–2021. Siden 2021/22 er nivået flatt (5,9–6,1).
- **Det som virkelig skjer nå:** Lagene skyter sjeldnere og treffer oftere. Skudd på mål er ned 12–13 % på fire år, målprosenten opp fra 9,0 (2021/22) til 10,6. Slagskudd registreres mye sjeldnere (kan delvis være registreringen).
- **Hjemmefordelen** er svakere (ca. 0,28 mål per kamp i 2005–19, 0,14 i 2025/26, 0,06 så langt i år), men 2024/25 var 56,2 %, så årene spretter. En løpende hjemmefordel forbedret ingenting.
- **Betydning:** Vekten på skuddandel er stabil fra periode til periode (logit per enhet 2,2 / 1,8 / 1,9 / 2,3 for 2010–15, 2015–19, 2019–23, 2023–26, hver ±0,7). Vekten på målforskjell går opp og ned (0,66 / 0,86 / 0,89 / 0,60, hver ±0,17); fallet i 2023–26 kan være reelt, siden lagene er jevnere nå enn i 2021–24. Men å la nyere kamper telle mest i treningen (nøstet valg ga halveringstid to år fra 2021/22) ga ikke bedre log loss. Endringen i mål påvirker marginer og totaler mer enn vinneren.
- **Vanskeligere å spå:** 2025/26 hadde flest overtidskamper siden 2014/15 (25 %), og M1 slo så vidt basisratene. A7 tapte mindre der enn M1 (0,6843 mot 0,6904; basisrater 0,6933).

## Mot markedet

Bare på kampene repoet alt har odds for, alle fra 2026/27. NT-odds er gjort om med `devig.power`; NTs vinner inkl. OT er regnet fra HUB med et antatt q, så det er en tilnærming.

| Utvalg | n | M1 | A7 | Marked | A7 − marked |
| --- | ---: | ---: | ---: | ---: | --- |
| NT HUB, 3-veis | 433 | 1,0364 | 1,0289 | 1,0258 | +0,0032 [−0,0064, +0,0130] |
| NT, vinner inkl. OT (regnet fra HUB) | 433 | 0,6723 | 0,6642 | 0,6612 | +0,0030 [−0,0043, +0,0102] |
| NT, vinner inkl. OT, bare fra 18. oktober | 300 | 0,6783 | 0,6754 | 0,6710 | +0,0044 [−0,0048, +0,0132] |
| Pinnacle sluttodds, vinner inkl. OT | 109 | 0,7100 | 0,7104 | 0,7020 | +0,0084 [−0,0040, +0,0211] |

Treff på de 433: M1 55,4 %, A7 58,9 %, NT 60,5 %. Avstanden til NT er mer enn halvert på de 433 (0,0112 → 0,0030), men mindre på de 300 fra 18. oktober (0,0073 → 0,0044), og på de 109 Pinnacle-kampene er A7 ikke bedre enn M1. Blander man inn A7 i NTs tall, er det beste vekten 0–0,2 på A7 (0,6612 → 0,6611), altså nær null ny informasjon. **A7 gir ikke grunnlag for å spille.** Den er en bedre modell å vise, ikke en fordel mot markedet. M1 er 0,0112 [0,0036, 0,0183] bak NT på de samme kampene.

## Det forenklede alternativet: A7n (behold Elo)

A7n er M1 + ett ledd: `elo_diff`, `home_b2b`, `away_b2b` og `evs`. Vektet Δ −0,0045 [−0,0063, −0,0028], uvektet −0,0038, 11 av 11 sesonger. På vektet mål er det i praksis likt A7 (forskjell −0,0001 [−0,0011, +0,0009]), på uvektet 0,0004 dårligere. Med Bonferroni for 105 varianter (99,95 %-intervall) holder den: vektet [−0,0072, −0,0015]. Alle kravene er oppfylt, også stale-testen (82 %).

A7n var en nedskalering jeg kjørte etter at A7 var låst, så den er utforskende. Men den er enklere a priori, beholder Elo-linja og Elo-fila uendret, og trenger ett ledd i regnestykket. Den koster omtrent ingenting målt i log loss.

**Anbefaling: A7.** Den ble valgt etter regelen som var skrevet på forhånd, og besto. A7n er et alternativ jeg fant etterpå; velg den hvis det er viktig at sida fortsatt handler om Elo.

## Produksjon

**Oppdatert 26. desember:** Fra 17. desember svarer endepunktet under 400 på alt med dato, sesong eller kamp-id (første punkt under *Risiko*). Ratingene hentes nå kamp for kamp fra `api-web.nhle.com` (`live/nhl_stats.py`). Spilt av på de 162 kampene fra 24. november til 15. desember gir det samme målrating for alle lag, og samme skuddrating for alle unntatt to, der ett skudd i én kamp skiller. `research_fetch.py`, som treningen bruker, henter fortsatt fra det gamle endepunktet.

**Endepunkt.** `https://api.nhle.com/stats/rest/en/{team/goalsagainstbystrength | goalie/savesByStrength}?isAggregate=false&isGame=true&sort=[{"property":"gameId","direction":"ASC"},{"property":"teamId|playerId","direction":"ASC"}]&start=0&limit=100&cayenneExp=gameTypeId=2 and gameDate>="ÅÅÅÅ-MM-DD" and gameDate<="ÅÅÅÅ-MM-DD"` (URL-kodet, ingen nøkkel). Svaret har `total` og `data`; bla med `start` til `total` er nådd.

**Data per dag.** A7: `team/goalsagainstbystrength` (1 side for et vindu på noen dager) og `goalie/savesByStrength` (1–2 sider). A7n: bare keeperrapporten. Med et vindu på 7 døgn (retter opp tapte dager og rettelser fra NHL) blir det ca. fire kall for A7 og to for A7n, på `api.nhle.com/stats/rest/en`, til sammen noen sekunder. Dagens jobb gjør alt 224 kall bare for Elo (7 sesonger × 32 lag). Sluttspill: samme endepunkt, `gameTypeId=3`, én side per rapport per sesong.

**Ferskhet.** 3. desember kl. 10:07 UTC lå kampene fra kvelden før (slutt ca. 05:30 UTC) i alle de fem rapportene jeg sjekket. Jobben på 16–20 UTC har altså god margin, men jeg har bare én observasjon. For kamper som alt er i gang når jobben kjører, er siste prognose fra dagen før, altså ett døgn eldre. Det koster 3 % av gevinsten.

| Tallene er … gamle | Beholdt gevinst (A7) | Beholdt gevinst (A7n) |
| --- | ---: | ---: |
| 1 døgn | 97 % | 96 % |
| én kamp for alle lag (verste vanlige) | 86 % | 82 % |
| 3 døgn | 81 % | 80 % |
| 7 døgn | 69 % | 64 % |
| 14 døgn | 42 % | 43 % |

**Når API-et er nede.** Ratingene ligger i en fil med dato. Svarer ikke stats-API-et, brukes siste rating, og prognosen er så gammel som tabellen viser. A7 er bedre enn M1 på punktestimatet også etter 14 og 30 døgn (−0,0020 og −0,0012 vektet), men intervallene går over null. Det er derfor ingen grunn til å bytte tilbake til M1; sida bør heller si hvor gamle tallene er, f.eks. etter tre døgn. Svarer ikke `api-web.nhle.com`, finnes det heller ingen kampliste i dag, og da er det ikke annerledes med A7.

**Trening.** I testen er koeffisientene frosset gjennom hele sesongen, så det trengs ingen ukentlig trening: koeffisientene (12 tall, skalering, q) i en committet JSON, ratingene i en annen. Ny trening én gang i året. Da trengs ikke kamp-for-kamp-data i repoet. Full historikk for A7 er 910 kall én gang (alt hentet). For A7n er det 462. Ratingtilstanden er lagets tall, ikke rådata.

**Risiko.** (1) API-et er udokumentert og kan bytte feltnavn eller nullverdier; kontroller antall rader, nøkler og at skudd > 0, og fall tilbake ved avvik. (2) Null i målrapporten betyr 0 mål når laget holdt nullen; feil håndtering gir skjeve ratinger. (3) Én side er 100 rader uansett hva man ber om. (4) NHL retter tall etter kampen; vinduet på 7 døgn fanger det meste. (5) `lock_from_ledger`: alle 433 prognoser i år er hentet fra bet-loggen. Skal sida vise A7 mens porteføljen beholder M1, må A7-prognosene ikke overskrives av bet-radene. Det er den viktigste kodeendringen.

**Regnestykket.** Samme trapp som i dag, med to ledd til. Koeffisientene er additive, så `prediction_steps` kan gjøre det på samme måte:

50 % → hjemme 53,6 % → «0,8 mål bedre per kamp» 68,1 % → «tar 14 prosentpoeng mer av skuddene» 79,6 % → hvile 79,6 % (WSH–VAN 1. desember; M1 ga 71,1 %).

Ett standardavvik (0,41 mål per kamp) på `ne` er verdt +7,6 pp, ett på `evs` (4,7 pp mer av skuddene) +4,8 pp, trøtt hjemmelag −5,5 pp, trøtt bortelag +5,8 pp. A7n: 50 → hjemme → Elo → skudd → hvile. De lesbare tallene er målforskjell per kamp og skuddandel; begge lar seg vise uten omregning. To ting sida må følge: `matchups.json` (alle lagpar) og Elo-linja regnes i dag av samme modell.

## Eldre modeller på sida

Dataene trengs bare framover:

1. Prognoseloggen trenger en modellkolonne og egne kolonner per modell, f.eks. `p_ml_home_m1` ved siden av `p_ml_home`. M1 regnes uansett for porteføljen, så den er gratis.
2. Bet-radene må legges i M1s kolonner, ikke overskrive sidas. `lock_from_ledger` i dag overskriver.
3. `accuracy.build` per modell på de samme kampene, og `MODEL_CHANGE` blir en liste over bytter (i dag én dato, 18. oktober). Forslaget ditt om at årets treff teller alt som er logget, med markert byttedato, går rett inn her.
4. `backtest.json` per modell (treff, kalibrering, kandidatliste), og en velger på /modellen og /resultater. Frontend-delen er den største biten: `Topp.tsx`, `lib/prognoser.ts` og testen `prognoser.test.mjs` er bygd rundt tre steg (hjemme, Elo, hvile).
5. Random Forest fra før 18. oktober finnes bare som loggede tall. Den kan vises, men ikke regnes på nytt uten egen kode.

Anslag: det er mer arbeid i sida enn i modellen. Størrelsen på selve dataene er liten.

## Steg 2: skudd for skudd

Beslutningsregelen var: henter steg 1-modellen minst 60 % av M5s gevinst, taler det mot 13 000 kall. A7 henter over 100 %. **Anbefaling: ikke hent skudd for skudd nå.**

Det en egen xG kunne tilføre, er skuddkvalitet. Den er det eneste i dataene som har endret seg mye (målprosenten er opp), og skuddtype-variantene lå øverst på de siste sesongene. Men forskjellene er innenfor støyen, og den tidligere erfaringen var at en rikere egen xG var 0,0014 dårligere enn M5. Får du ønske om å prøve det likevel: siste tre sesonger er ca. 4 000 kamper og 4 000 kall, altså 35–40 minutter under grensen. Hele historikken (2010/11 og fram) er ca. 21 000 kall, 3–4 timer. Et billigere delsteg er å bruke skuddtypene som alt ligger i bulkrapporten.

## Hva jeg ikke verifiserte

- Om alle kampene fra kvelden før alltid ligger inne når jobben kjører. Én observasjon (3. desember).
- Om historikken i API-et er den samme som da kampene ble spilt. Rettelser og omregninger er ikke sjekket.
- A7 mot M5 kamp for kamp. M5 er ikke kjørt på nytt.
- Om «skudd ved like mange spillere» fra keeperrapporten er nøyaktig 5 mot 5. Den tar med 4 mot 4 og 3 mot 3.
- NTs egne vinner-odds (moneyline) på flere kamper enn de 109 strategien har logget. Alle markedstallene er fra én delsesong.
- Lagliste på kampdagen (skader, sene bytter): ikke prøvd. Den tidligere erfaringen var rundt −0,0005 oppå M5; på kampnivå koster historikken rundt 470 kall per sesong.
- Kamper på nøytral bane (Global Series i Europa, utendørskamper, hele sluttspillet i bobla 2020, som også går inn i ratingene): behandlet som vanlige hjemmekamper, som i M1. Ikke sjekket hva det gjør; i grunnserien er det noen få kamper i året.
- `research_fetch.py` i repoet er en ryddet utgave av hentescriptet og er ikke kjørt. Dataene er hentet med forgjengeren, som ikke er i repoet.
- Utviklingsscriptene (`dev_*.py`) er ikke i repoet. Selve loggen over alle skåringer er committet som `docs/model_research_variants.csv`.
- Hvordan A7 oppfører seg i helt nye organisasjoner (VGK 2017, SEA 2021): med i testen, ikke studert.
- Jeg hadde sett de publiserte tallene for M0–M7 per sesong (`model_eval.md`) og deskriptive ligatall for de urørte sesongene før hovedkandidaten ble låst, men ingen resultater for de nye variantene. Den første kjøringen på de urørte sesongene ble kjørt om igjen etter at sesonglista for hjelpefunksjonen ble rettet; A7 ble identisk.

## Metode, kort

- Forhåndsregistrering før noe ble skåret: mål, vekter (halveringstid tre sesonger), krav, utviklings- og testsesonger, planlagte varianter. Utvikling på 2012/13–2018/19 (8 182 kamper), sju sesonger urørt (8 522 kamper, 87 % av vekten).
- M1 er gjenskapt nøyaktig (0,6697 / 1,0451, per sesong likt), og bootstrapen på spilledøgn gir det publiserte M3-intervallet på kamper.
- Datakontroll: 19 596 kamper i hver lagrapport, ingen duplikater, ingen manglende, motstander og dato stemmer på alle. Målene i målrapporten teller ikke straffevinneren (avvik på nøyaktig ett mål, bare i kamper avgjort i OT/straffer). Null betyr 0 mål (nullet motstander). `games.pkl` er identisk med harnessens game.csv-grunnlag på alle kolonner. De 12 «ekstra» kampene i 2019/20 er seriespillet i bobla; de er med i alle modeller, og uten dem er tallene de samme.
- Lekkasjetest (`NHL/research_leakage_check.py`): 106 døgn, 689 kamper, 44 konfigurasjoner, sesongåpninger og bobla, identisk når framtida fjernes og kampens egne mål byttes. Negativ kontroll fanger en lekkasje på en promille. En uavhengig, enkel omkoding gir samme tall som harnessens modell (til 10⁻¹⁵).
- 105 ulike varianter er skåret til sammen (245 skåringer med gjentak): 86 før A7 ble låst (96 skåringer, bare utvikling), 19 etterpå (A7-nedskaleringer, M0, M3, M4, og seks keepervarianter for å sjekke at ikke én innstilling avgjorde). Alle er i tabellen under og i `docs/model_research_variants.csv`. Utvalget gjorde at en eller to måtte bli «best» ved flaks på utviklingen; det merkes ikke, siden A7 gjør det like godt på de urørte sesongene (−0,0047 uvektet) som på utviklingen (−0,0037).
- Kode: `NHL/research_model.py`, `research_a7.py`, `research_run.py`, `research_leakage_check.py`, `research_fetch.py`, `research_http.py`. Ingen av dem er brukt av produksjonen.

## Alle varianter

Vektet Δ er hovedmålet. «Utvikling Δ» er uvektet på 2012/13–2018/19 (det eneste som ble sett før A7 ble låst). «Stigning» er vektet. To ikke-kjørte referanser fra `model_eval.md`: M5 (MoneyPuck) −0,0036 uvektet / ca. −0,0039 vektet, M7 (Poisson med MoneyPuck) −0,0033 / ca. −0,0042. `A7s`, `A7x`, `A7g`, `A7h`, `A7r`, `A7hr`, `A7e`, `A7n`, `A7p`, `A7pb`, `B9_200`/`B9_600`/`B9_1200` og `B9o200`/`B9o600`/`B9o1200`, `M0`, `M3`, `M4` er kjørt etter at A7 var låst.

| Kode | Variant | Utvikling Δ | Vektet Δ [95 %] | Uvektet Δ [95 %] | Bedre | Treff | Stigning |
| --- | --- | ---: | --- | --- | ---: | ---: | ---: |
| B10b | ne + us + xgl | −0,0031 | −0,0049 [−0,0069, −0,0029] | −0,0043 [−0,0060, −0,0027] | 11/11 | 59,4 | 0,94 |
| B10j | ne + snitt(ublokk., alle skudd) | −0,0033 | −0,0049 [−0,0069, −0,0029] | −0,0043 [−0,0059, −0,0026] | 11/11 | 59,4 | 0,94 |
| B7c | mål u/tomt + xG light differanse | −0,0027 | −0,0049 [−0,0069, −0,0029] | −0,0041 [−0,0058, −0,0025] | 11/11 | 59,4 | 0,93 |
| B10d | ne + us + sog + pps | −0,0033 | −0,0049 [−0,0069, −0,0028] | −0,0043 [−0,0059, −0,0026] | 11/11 | 59,5 | 0,94 |
| B10c | ne + sat + sog | −0,0031 | −0,0049 [−0,0070, −0,0028] | −0,0044 [−0,0061, −0,0026] | 11/11 | 59,5 | 0,94 |
| B9o600 | ORAKEL (lekker): A7 + faktisk keeper, krymping 600 skudd | −0,0037 | −0,0049 [−0,0069, −0,0027] | −0,0045 [−0,0062, −0,0027] | 11/11 | 59,6 | 0,94 |
| B9o200 | ORAKEL (lekker): A7 + faktisk keeper, krymping 200 skudd | −0,0037 | −0,0049 [−0,0069, −0,0027] | −0,0045 [−0,0062, −0,0027] | 11/11 | 59,5 | 0,94 |
| B9o1200 | ORAKEL (lekker): A7 + faktisk keeper, krymping 1200 skudd | −0,0036 | −0,0048 [−0,0069, −0,0027] | −0,0044 [−0,0062, −0,0027] | 11/11 | 59,6 | 0,94 |
| B10f | ne + us + evs + pps | −0,0033 | −0,0048 [−0,0068, −0,0028] | −0,0042 [−0,0059, −0,0025] | 11/11 | 59,6 | 0,94 |
| A7e | A7 + Elo | – | −0,0048 [−0,0067, −0,0028] | −0,0043 [−0,0059, −0,0027] | 11/11 | 59,4 | 0,94 |
| B10l | Elo + ne + snitt | −0,0034 | −0,0048 [−0,0067, −0,0029] | −0,0042 [−0,0058, −0,0027] | 11/11 | 59,5 | 0,95 |
| B10e | g5 + st + us + xgl + pps + pdo | −0,0022 | −0,0048 [−0,0069, −0,0028] | −0,0040 [−0,0057, −0,0024] | 11/11 | 59,1 | 0,94 |
| C3 | Snitt logistisk + Poisson | −0,0032 | −0,0048 [−0,0068, −0,0029] | −0,0040 [−0,0056, −0,0024] | 11/11 | 59,4 | 1,00 |
| A7c | ne + snitt(ublokk., EV), sluttspill | −0,0036 | −0,0048 [−0,0068, −0,0027] | −0,0044 [−0,0061, −0,0027] | 11/11 | 59,6 | 0,94 |
| B3b | mål u/tomt + skudd på mål | −0,0031 | −0,0048 [−0,0068, −0,0027] | −0,0042 [−0,0058, −0,0025] | 11/11 | 59,4 | 0,94 |
| B10m | ne + snitt + hvile (3) | −0,0031 | −0,0048 [−0,0068, −0,0028] | −0,0041 [−0,0058, −0,0025] | 11/11 | 59,4 | 0,95 |
| B6d | mål u/tomt + ublokk. + PP-skudd | −0,0032 | −0,0048 [−0,0067, −0,0028] | −0,0043 [−0,0059, −0,0026] | 11/11 | 59,5 | 0,94 |
| B7b | mål u/tomt + xG light | −0,0026 | −0,0048 [−0,0067, −0,0028] | −0,0040 [−0,0056, −0,0024] | 11/11 | 59,2 | 0,94 |
| A7pb | Snitt av A7 og A7 Poisson | – | −0,0047 [−0,0068, −0,0027] | −0,0041 [−0,0058, −0,0025] | 11/11 | 59,4 | 1,00 |
| B10i | ne + snitt(ublokk., EV-skudd) | −0,0034 | −0,0047 [−0,0067, −0,0027] | −0,0042 [−0,0058, −0,0025] | 11/11 | 59,4 | 0,94 |
| B12t | A7 + åpningslag istid, tau 25 | −0,0035 | −0,0047 [−0,0068, −0,0026] | −0,0043 [−0,0061, −0,0026] | 11/11 | 59,5 | 0,94 |
| C1 | Poisson på ne + snitt | −0,0030 | −0,0047 [−0,0066, −0,0028] | −0,0037 [−0,0053, −0,0021] | 11/11 | 59,4 | 1,07 |
| B12_60 | A7 + åpningslag game score, tau 60 | −0,0035 | −0,0047 [−0,0067, −0,0026] | −0,0043 [−0,0061, −0,0026] | 11/11 | 59,4 | 0,94 |
| B12x | A7 + game score + istid, tau 25 | −0,0033 | −0,0047 [−0,0068, −0,0026] | −0,0043 [−0,0061, −0,0026] | 11/11 | 59,5 | 0,94 |
| B10k | ne + EV-skudd, stor K tidlig | −0,0035 | −0,0047 [−0,0066, −0,0026] | −0,0041 [−0,0058, −0,0024] | 11/11 | 59,4 | 0,94 |
| B10g | ne + us + evs | −0,0033 | −0,0047 [−0,0067, −0,0026] | −0,0041 [−0,0058, −0,0024] | 11/11 | 59,5 | 0,94 |
| C4 | ne + snitt, vekt etter kamper spilt | −0,0033 | −0,0047 [−0,0066, −0,0026] | −0,0041 [−0,0057, −0,0024] | 11/11 | 59,4 | 0,94 |
| B11 | ne + snitt, vektet trening | −0,0033 | −0,0046 [−0,0068, −0,0025] | −0,0042 [−0,0059, −0,0024] | 11/11 | 59,3 | 0,91 |
| A7p | A7 som Poisson | – | −0,0046 [−0,0066, −0,0027] | −0,0038 [−0,0055, −0,0022] | 11/11 | 59,4 | 1,06 |
| A7 | ne + EV-skudd, sluttspill teller | −0,0037 | −0,0046 [−0,0067, −0,0025] | −0,0042 [−0,0060, −0,0025] | 11/11 | 59,5 | 0,94 |
| B12_10 | A7 + åpningslag game score, tau 10 | −0,0034 | −0,0046 [−0,0067, −0,0025] | −0,0042 [−0,0060, −0,0025] | 11/11 | 59,5 | 0,94 |
| B12_25 | A7 + åpningslag game score, tau 25 | −0,0034 | −0,0046 [−0,0067, −0,0025] | −0,0042 [−0,0060, −0,0025] | 11/11 | 59,4 | 0,94 |
| B9o | ORAKEL (lekker): faktisk startkeeper | −0,0032 | −0,0046 [−0,0065, −0,0026] | −0,0042 [−0,0059, −0,0026] | 11/11 | 59,5 | 0,94 |
| A7h | A7 + løpende hjemmefordel | – | −0,0046 [−0,0067, −0,0025] | −0,0042 [−0,0060, −0,0025] | 11/11 | 59,5 | 0,94 |
| A7r | A7, nøstet vekting av treningsdata | – | −0,0046 [−0,0068, −0,0024] | −0,0043 [−0,0061, −0,0025] | 11/11 | 59,5 | 0,91 |
| B9_1200 | A7 + antatt keeper, krymping 1200 skudd | −0,0035 | −0,0046 [−0,0067, −0,0025] | −0,0042 [−0,0059, −0,0025] | 11/11 | 59,6 | 0,94 |
| B9_600 | A7 + antatt keeper, krymping 600 skudd | −0,0035 | −0,0046 [−0,0067, −0,0025] | −0,0042 [−0,0060, −0,0025] | 11/11 | 59,5 | 0,94 |
| B10h | ne + EV-skudd | −0,0033 | −0,0046 [−0,0066, −0,0025] | −0,0040 [−0,0057, −0,0023] | 11/11 | 59,4 | 0,94 |
| B9_200 | A7 + antatt keeper, krymping 200 skudd | −0,0036 | −0,0046 [−0,0067, −0,0025] | −0,0042 [−0,0060, −0,0025] | 11/11 | 59,5 | 0,94 |
| B3e | mål u/tomt + EV-skudd | −0,0034 | −0,0046 [−0,0066, −0,0025] | −0,0041 [−0,0058, −0,0024] | 11/11 | 59,5 | 0,94 |
| A7d | ne + ublokk., sluttspill | −0,0034 | −0,0046 [−0,0066, −0,0026] | −0,0043 [−0,0059, −0,0027] | 11/11 | 59,4 | 0,94 |
| B5i | Elo + mål u/tomt + ublokk. rask | −0,0032 | −0,0046 [−0,0064, −0,0027] | −0,0041 [−0,0056, −0,0026] | 11/11 | 59,5 | 0,95 |
| B10p | ne + EV-skudd justert for stilling | −0,0034 | −0,0045 [−0,0066, −0,0025] | −0,0040 [−0,0057, −0,0023] | 11/11 | 59,4 | 0,93 |
| A7b | bare ne får sluttspill | −0,0035 | −0,0045 [−0,0066, −0,0024] | −0,0041 [−0,0058, −0,0024] | 11/11 | 59,3 | 0,94 |
| B10a | ne + us | −0,0033 | −0,0045 [−0,0064, −0,0025] | −0,0041 [−0,0057, −0,0025] | 11/11 | 59,3 | 0,94 |
| A7n | A7 uten ne: Elo + EV-skudd | – | −0,0045 [−0,0063, −0,0028] | −0,0038 [−0,0053, −0,0024] | 11/11 | 59,4 | 0,96 |
| B7 | Elo + xG light (andel) | −0,0023 | −0,0045 [−0,0062, −0,0028] | −0,0037 [−0,0050, −0,0023] | 10/11 | 59,2 | 0,96 |
| B5c | mål uten tomt mål + ublokk. | −0,0034 | −0,0045 [−0,0065, −0,0025] | −0,0041 [−0,0057, −0,0025] | 11/11 | 59,4 | 0,93 |
| B3 | Elo + skudd på mål | −0,0026 | −0,0045 [−0,0062, −0,0028] | −0,0037 [−0,0051, −0,0023] | 10/11 | 59,2 | 0,95 |
| B5d | mål uten tomt mål (varm start) + ublokk. rask | −0,0031 | −0,0045 [−0,0064, −0,0025] | −0,0040 [−0,0056, −0,0024] | 11/11 | 59,4 | 0,94 |
| B9 | mål u/tomt + ublokk. + antatt keeper | −0,0032 | −0,0045 [−0,0064, −0,0025] | −0,0040 [−0,0056, −0,0024] | 11/11 | 59,4 | 0,94 |
| A7hr | A7 + løpende hjemmefordel + vektet trening | – | −0,0044 [−0,0066, −0,0021] | −0,0042 [−0,0060, −0,0024] | 11/11 | 59,3 | 0,90 |
| B5j | mål u/tomt + ublokk., vektet trening | −0,0031 | −0,0044 [−0,0065, −0,0022] | −0,0040 [−0,0057, −0,0023] | 11/11 | 59,4 | 0,91 |
| C5 | Kalibreringslag | −0,0033 | −0,0044 [−0,0065, −0,0022] | −0,0038 [−0,0056, −0,0020] | 11/11 | 59,4 | 0,89 |
| B8b | mål u/tomt + ublokk. + pdo | −0,0031 | −0,0044 [−0,0063, −0,0024] | −0,0040 [−0,0056, −0,0023] | 11/11 | 59,5 | 0,94 |
| B5g | mål u/tomt (stor K tidlig) + ublokk. (stor K tidlig) | −0,0034 | −0,0043 [−0,0062, −0,0023] | −0,0040 [−0,0056, −0,0024] | 11/11 | 59,4 | 0,94 |
| B5e | + klippet ±4 | −0,0031 | −0,0043 [−0,0062, −0,0024] | −0,0038 [−0,0054, −0,0022] | 11/11 | 59,4 | 0,95 |
| B5f | mål u/tomt + ublokk. rask + treg | −0,0031 | −0,0043 [−0,0061, −0,0023] | −0,0039 [−0,0055, −0,0023] | 11/11 | 59,3 | 0,94 |
| B5k | B5d, separat valg av K | −0,0033 | −0,0042 [−0,0061, −0,0023] | −0,0040 [−0,0056, −0,0025] | 11/11 | 59,3 | 0,93 |
| B6b | 5v5-mål + spesiallag + ublokk. | −0,0029 | −0,0041 [−0,0061, −0,0021] | −0,0037 [−0,0054, −0,0020] | 11/11 | 59,3 | 0,93 |
| B2j2 | målrating + ublokk., utvidet grid | −0,0030 | −0,0040 [−0,0059, −0,0022] | −0,0037 [−0,0053, −0,0022] | 11/11 | 59,3 | 0,93 |
| B2v | målrating + ublokk + hvile | −0,0027 | −0,0040 [−0,0059, −0,0022] | −0,0037 [−0,0053, −0,0021] | 11/11 | 59,4 | 0,93 |
| B2p | Poisson: målrating + ublokk | −0,0026 | −0,0040 [−0,0058, −0,0023] | −0,0034 [−0,0049, −0,0019] | 11/11 | 59,1 | 1,05 |
| B2j | målrating + ublokkerte, felles K | −0,0030 | −0,0040 [−0,0058, −0,0021] | −0,0037 [−0,0053, −0,0022] | 11/11 | 59,3 | 0,93 |
| B2s | målrating + ublokk. justert for stilling | −0,0030 | −0,0040 [−0,0058, −0,0021] | −0,0038 [−0,0053, −0,0022] | 11/11 | 59,3 | 0,93 |
| B2r | målrating + ublokk., vektet trening | −0,0029 | −0,0039 [−0,0059, −0,0019] | −0,0037 [−0,0053, −0,0021] | 11/11 | 59,3 | 0,91 |
| B10n | ne + snitt, separat valg | −0,0033 | −0,0039 [−0,0058, −0,0020] | −0,0037 [−0,0053, −0,0022] | 11/11 | 59,2 | 0,93 |
| B2k | målrating + ublokk. + SAT close, felles | −0,0024 | −0,0039 [−0,0057, −0,0020] | −0,0037 [−0,0053, −0,0021] | 11/11 | 59,2 | 0,93 |
| B5h | mål u/tomt + SAT rask | −0,0030 | −0,0039 [−0,0059, −0,0019] | −0,0037 [−0,0053, −0,0020] | 11/11 | 59,3 | 0,93 |
| B6c | målrating + spesiallag + ublokk. | −0,0030 | −0,0039 [−0,0057, −0,0021] | −0,0036 [−0,0052, −0,0021] | 11/11 | 59,2 | 0,92 |
| B1s | målrating + skuddforsøk justert for stilling | −0,0029 | −0,0035 [−0,0054, −0,0017] | −0,0035 [−0,0051, −0,0020] | 11/11 | 59,1 | 0,92 |
| B1j | målrating + skuddforsøk, felles K | −0,0029 | −0,0034 [−0,0052, −0,0015] | −0,0034 [−0,0050, −0,0019] | 11/11 | 59,1 | 0,92 |
| B2 | Elo + ublokkerte | −0,0025 | −0,0033 [−0,0049, −0,0017] | −0,0032 [−0,0045, −0,0019] | 11/11 | 59,2 | 0,94 |
| B2b | målrating + ublokkerte | −0,0029 | −0,0032 [−0,0050, −0,0015] | −0,0033 [−0,0048, −0,0019] | 11/11 | 59,3 | 0,92 |
| B1 | Elo + skuddforsøk 5v5 | −0,0021 | −0,0030 [−0,0046, −0,0014] | −0,0031 [−0,0045, −0,0018] | 11/11 | 59,3 | 0,94 |
| B1b | målrating + skuddforsøk 5v5 | −0,0026 | −0,0029 [−0,0047, −0,0012] | −0,0032 [−0,0047, −0,0018] | 11/11 | 59,2 | 0,91 |
| B1c | målrating + skuddforsøk 5v5 differanse | −0,0025 | −0,0027 [−0,0046, −0,0009] | −0,0031 [−0,0047, −0,0016] | 11/11 | 59,2 | 0,89 |
| A7x | A7 uten back-to-back | – | −0,0026 [−0,0047, −0,0005] | −0,0026 [−0,0044, −0,0008] | 11/11 | 58,9 | 0,93 |
| C2 | HGB på ne + us + evs + sog | +0,0022 | −0,0024 [−0,0046, −0,0004] | −0,0011 [−0,0030, +0,0008] | 7/11 | 58,9 | 0,97 |
| B4d | målrating + USAT close | −0,0016 | −0,0024 [−0,0039, −0,0008] | −0,0022 [−0,0035, −0,0010] | 11/11 | 59,0 | 0,92 |
| B4 | Elo + SAT close | −0,0010 | −0,0023 [−0,0038, −0,0008] | −0,0022 [−0,0034, −0,0011] | 10/11 | 58,9 | 0,94 |
| B4b | målrating + SAT close | −0,0014 | −0,0023 [−0,0039, −0,0007] | −0,0024 [−0,0038, −0,0011] | 11/11 | 58,8 | 0,91 |
| B4c | målrating + SAT tied | −0,0012 | −0,0013 [−0,0027, +0,0001] | −0,0016 [−0,0028, −0,0005] | 9/11 | 58,7 | 0,91 |
| A7g | A7, bare ne | – | −0,0008 [−0,0021, +0,0005] | −0,0013 [−0,0023, −0,0002] | 10/11 | 58,5 | 0,93 |
| B6 | Elo + spesiallag (mål + PP-skudd) | −0,0003 | −0,0008 [−0,0017, +0,0001] | −0,0009 [−0,0016, −0,0002] | 8/11 | 58,7 | 0,94 |
| B5b | bare mål uten tomt mål | −0,0010 | −0,0008 [−0,0020, +0,0006] | −0,0011 [−0,0021, −0,0001] | 9/11 | 58,5 | 0,92 |
| A2 | Elo nøstet tunet | −0,0005 | −0,0007 [−0,0014, −0,0000] | −0,0006 [−0,0011, −0,0001] | 9/11 | 58,4 | 0,99 |
| A3 | Elo tunet + stor K tidlig | −0,0004 | −0,0007 [−0,0014, +0,0000] | −0,0005 [−0,0010, +0,0000] | 9/11 | 58,4 | 0,99 |
| A6 | A4 + hvile (3 ledd) | −0,0008 | −0,0005 [−0,0015, +0,0005] | −0,0008 [−0,0016, +0,0000] | 7/11 | 58,7 | 0,94 |
| M4 | M3 + hvile/reise (gjentatt) | – | −0,0005 [−0,0012, +0,0003] | −0,0004 [−0,0010, +0,0002] | 9/11 | 58,7 | 0,97 |
| M3 | Tunet Elo + b2b (gjentatt) | – | −0,0005 [−0,0010, +0,0001] | −0,0005 [−0,0009, −0,0000] | 8/11 | 58,4 | 0,98 |
| A4b | Bare målrating | −0,0009 | −0,0004 [−0,0014, +0,0006] | −0,0008 [−0,0015, −0,0000] | 8/11 | 58,7 | 0,94 |
| A4 | Elo + målrating | −0,0009 | −0,0004 [−0,0014, +0,0006] | −0,0007 [−0,0015, +0,0000] | 8/11 | 58,7 | 0,93 |
| A4c | Elo + målrating m/ stor K tidlig | −0,0009 | −0,0004 [−0,0014, +0,0006] | −0,0007 [−0,0015, +0,0000] | 8/11 | 58,7 | 0,93 |
| A4b3 | Bare målrating, trent fra 2010/11 | −0,0007 | −0,0004 [−0,0014, +0,0007] | −0,0007 [−0,0016, +0,0001] | 7/11 | 58,6 | 0,92 |
| A4b2 | Bare målrating, finere K | −0,0007 | −0,0003 [−0,0013, +0,0007] | −0,0006 [−0,0014, +0,0002] | 7/11 | 58,7 | 0,94 |
| B5 | Elo + 5v5-mål uten tomt mål | −0,0003 | −0,0003 [−0,0009, +0,0004] | −0,0004 [−0,0009, +0,0001] | 7/11 | 58,5 | 0,95 |
| B8 | Elo + redninger/uttelling over forventet | −0,0001 | −0,0002 [−0,0010, +0,0006] | −0,0003 [−0,0009, +0,0003] | 7/11 | 58,6 | 0,93 |
| B6a | Elo + spesiallagsmål | −0,0002 | −0,0001 [−0,0008, +0,0005] | −0,0004 [−0,0008, +0,0001] | 7/11 | 58,8 | 0,94 |
| M1s | M1 trent fra 2010/11 | −0,0000 | −0,0000 [−0,0003, +0,0002] | −0,0002 [−0,0004, +0,0000] | 7/11 | 58,5 | 0,96 |
| M4r | M1 + alle hvile/reise | +0,0000 | −0,0000 [−0,0004, +0,0004] | +0,0001 [−0,0003, +0,0005] | 4/11 | 58,4 | 0,99 |
| A5 | M1 + løpende hjemmefordel | +0,0000 | +0,0000 [−0,0000, +0,0001] | +0,0000 [−0,0000, +0,0001] | 6/11 | 58,4 | 0,99 |
| A1 | M1 + nyere kamper vektet i treningen | +0,0001 | +0,0002 [−0,0005, +0,0010] | +0,0000 [−0,0004, +0,0005] | 4/11 | 58,5 | 0,89 |
| A7s | A7, bare EV-skudd | – | +0,0021 [−0,0015, +0,0058] | +0,0041 [+0,0012, +0,0069] | 2/11 | 58,0 | 1,04 |
| M0 | Basisrater | – | +0,0206 [+0,0165, +0,0248] | +0,0203 [+0,0171, +0,0235] | 0/11 | 54,0 | 0,03 |
