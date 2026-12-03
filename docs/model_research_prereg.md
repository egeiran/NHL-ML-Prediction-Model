# Forhåndsregistrering: bedre modell før kamp

Skrevet 3. desember 2026, før noen variant er skåret. Det eneste som er kjørt, er M1 på nytt (0,6697 på vinner, 1,0451 på ordinær tid, 13 524 kamper; likt `docs/model_eval.md`, også per sesong). Endringer etter dette punktet føres nederst under «Avvik», med grunn.

## Spørsmål

Finnes det en modell for P(hjemme vinner inkl. OT/straffer), avledet av et 3-veis utfall etter ordinær tid, som gir bedre log loss enn M1 med data fra NHLs egne API-er (steg 1: lagtall per kamp)? «Nei, ikke pålitelig» er et gyldig svar.

## Kamper

De samme 13 524 kampene som M1 måles på i `docs/model_eval.md`: sesongene 2015/16–2025/26. Ingen kamp tas ut. Mangler en kamp et tall, får den nøytral verdi (0 i differansen), så alle sammenligninger er parret på samme kamper. 2026/27 (444 kamper t.o.m. 1. desember) er bare en sluttsjekk og brukes ikke til noe valg.

## Hovedmål

Vektet, parret Δ log loss på vinner inkl. OT mot M1: Δ = Σ w·(LL_kandidat − LL_M1) / Σ w.

Vektene per kamp er w = 0,5^((2025/26 − sesong) / 3), altså halveringstid tre sesonger:

| 25/26 | 24/25 | 23/24 | 22/23 | 21/22 | 20/21 | 19/20 | 18/19 | 17/18 | 16/17 | 15/16 |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1,00 | 0,79 | 0,63 | 0,50 | 0,40 | 0,31 | 0,25 | 0,20 | 0,16 | 0,12 | 0,10 |

Hvorfor tre: de siste sesongene skal telle mest. Med to ville 2025/26 alene vært nesten 30 % av summen, og ett rart år avgjort saken. Med fem ville vekten på de fem siste sesongene bare vært rundt to tredeler. Med tre er den 77 %, og effektiv utvalgsstørrelse (Kish) er ca. 9 200 av 13 524 kamper. Vektene endres ikke etter at resultater er sett. Uvektet Δ rapporteres alltid ved siden av.

Disse vektene gjelder bare evalueringen. Vekting av treningsdata er en hyperparameter for seg.

Usikkerhet: bootstrap med spilledøgn (lokal dato) som enhet, 4 000 trekk, 95 % persentilintervall, parret mot M1. Kontroll: bootstrapen skal gi omtrent det publiserte uvektede intervallet for M3 [−0,0009, −0,0000] når den kjøres på kamper i stedet for døgn.

## Utvikling og test

- **Utvikling: 2012/13–2018/19.** Her velges features, modelltype og struktur. Skuddforsøk finnes fra 2010/11, så to sesonger går til innkjøring.
- **Urørt: 2019/20–2025/26.** Disse sju sesongene bærer 87 % av vekten i hovedmålet. De skåres først når hovedkandidaten er valgt og ført opp i dette dokumentet. Tabellen i rapporten har alle varianter på alle 11 sesongene, men tallene for de sju siste er regnet etter valget.
- **Hyperparametre** (K, bortfall mellom sesonger, halveringstid i trening, regularisering) velges nøstet: for testsesong S bare på sesonger før S. Ingen innstilling velges én gang for alle på testsesonger.
- Hovedkandidaten er varianten med lavest uvektet log loss på vinner i utviklingssesongene. Er forskjellen til en enklere variant under 0,0002, velges den enkleste. Bare denne ene prøves mot kravene. Alt annet er utforskende og får Bonferroni-justert intervall hvis noen av dem skulle bli anbefalt i stedet.

## Krav for å bytte modell

Alle må være oppfylt for hovedkandidaten:

1. Vektet Δ mot M1 på vinner inkl. OT: hele 95 %-intervallet under null (11 sesonger, døgnbootstrap).
2. Bedre enn M1 i minst 8 av 11 sesonger.
3. Ikke dårligere (Δ ≤ 0) i de tre siste sesongene samlet.
4. Vektet Δ under null på de sju urørte sesongene alene (punktestimat; intervallet rapporteres).
5. Ordinær tid (3-veis): vektet Δ ≤ 0.
6. Kalibrering: vektet stigning for logit(p) i 0,90–1,10 på de 11 sesongene.
7. I produksjonssimuleringen (features slik de er ved dagskjøringen, én kamp gamle) beholdes minst 70 % av gevinsten, og punkt 1 holder fortsatt.

2026/27 er ikke et krav. Er Δ der over +0,010, letes det etter datafeil før noe anbefales (standardfeilen på 444 kamper er rundt 0,004–0,005).

## Datakontroller før modellering

- Per rapport og sesong: antall rader = `total` fra APIet, unike nøkler (game_id, lag), og hver kamp i kampgrunnlaget finnes nøyaktig én gang per lag (eller én rad der rapporten dekker begge).
- Hjemme/borte og mål stemmer med kampgrunnlaget for hver kamp. Det sjekkes om `goalsFor` teller straffevinnermålet.
- Lag kobles via game_id, ikke via navn, så PHX/ARI/UTA og ATL/WPG følger kampgrunnlaget.
- Null og 0 der tall ikke finnes (skuddforsøk før 2010/11, enkelte rader med tom gameId) settes til manglende, ikke 0.
- Bare gameTypeId=2. 2019/20 har 1 094 kamper i kampgrunnlaget mot 1 082 i NHLs grunnserie; avviket undersøkes.

## Lekkasjetest

For et utvalg kamper (sesongåpninger, hvert lags første kamper, midt i sesongen, siste dag, over sesongskiller, i bobla 2020) bygges alle features på nytt etter at alle senere kamper, og kampen selv sine tall, er fjernet. De skal være identiske. Gjelder også ligatall (scoringsnivå, hjemmefordel, skuddtypeverdier) og verdiene lag tar med seg fra forrige sesong. Alle kamper samme døgn regnes før noen av dem oppdaterer en rating.

## Beslutningsregel for steg 2 (skudd for skudd)

M5 med MoneyPuck ga −0,0036 uvektet. Henter beste steg 1-modell minst 60 % av det (≤ −0,0022 uvektet på 11 sesonger), taler det mot 13 000 kall. Henter den mindre, beskrives hva en egen xG kan tilføre og hva den koster, og det avgjøres for seg. Steg 2 startes ikke uten eget ja.

## Planlagte varianter

Referanser: M0, M1, M3, M4 (fra `evaluate_models.py`). M5 og M7 gjengis fra `docs/model_eval.md`, de kjøres ikke.

Byggesteinen i de nye variantene er én rating per lag og måltall: r ← r + K·(observert differanse − (r_hjemme − r_borte + hjemmesnitt)), og r ← c·r ved sesongstart. K og c velges nøstet per måltall. Featuren er r_hjemme − r_borte før kampen.

| Kode | Variant | Data |
| --- | --- | --- |
| A1 | M1 med nyere kamper vektet tyngst i treningen | ingen nye |
| A2 | Elo med nøstet K, c og målforskjell | ingen nye |
| A3 | A2 + større K tidlig i sesongen (bedre sesongstart) | ingen nye |
| A4 | Målrating (ordinær tid) i tillegg til Elo | ingen nye |
| A5 | Hjemmefordel som løpende ligatall | ingen nye |
| A6 | A4 + hvile/reise (få features) | ingen nye |
| A7 | Sluttspillkamper oppdaterer ratingene (bare som historikk) | sluttspill |
| B1 | Elo + rating på skuddforsøk 5 mot 5 | skudd |
| B2 | Elo + rating på ublokkerte forsøk 5 mot 5 | skudd |
| B3 | Elo + rating på skudd på mål | skuddtype |
| B4 | Elo + skuddforsøk når det er jevnt (close/tied) | skudd |
| B5 | Elo + 5 mot 5-mål uten tomt mål | mål |
| B6 | Elo + spesiallag (PP/SH-mål, PP-skudd) | mål, keeper |
| B7 | Elo + skuddkvalitet etter skuddtype («xG light») | skuddtype |
| B8 | Elo + lagets redninger over forventet | mål, keeper |
| B9 | B8 med antatt startkeeper | keeper |
| B10 | Samlemodell av A- og B-leddene som hjalp i utviklingen | alle |
| B11 | B10 med vekting av treningsdata | alle |
| B12 | B10 + spillerbasert utgangspunkt ved sesongstart | spillersnitt forrige sesong + åpningslag |
| C1 | Poisson-målmodell på B10-features | alle |
| C2 | HistGradientBoosting på B10-features | alle |
| C3 | Snitt av logistisk og Poisson | alle |
| C4 | B10 der vekten på leddene avhenger av kamper spilt | alle |
| C5 | Kalibreringslag (nøstet) på B10 | alle |

Kommer det til varianter underveis, føres de i loggen med grunn. Hver variant som skåres, telles, også de som feiler, og antallet står i rapporten. Med rundt 25 varianter er det ventet at én eller to ser bedre ut ved flaks på utviklingssesongene; derfor den urørte delen.

## Avvik

- 3. des., før noe er skåret: A7 (sluttspill som historikk i ratingene) lagt til. Koster ca. 85 kall.
- 3. des., før noe er skåret: kriteriet for å velge K og c per måltall presisert: lavest kvadratfeil på målforskjell i ordinær tid (klippet til ±4) i sesongene før S, første datasesong unntatt. Målforskjell har mindre støy enn vinner/taper.
- 3. des., før noe er skåret: de 12 «ekstra» kampene i 2019/20 er seriespillet i bobla i august 2020 (sluttspill-id 20190300xx, nøytral bane). De ligger i game.csv som grunnserie og i M1s testsett. De beholdes, så sammenligningen er på de samme 13 524 kampene; de har ingen steg 1-tall og får ratingen lagene hadde.
- 3. des., etter utviklingsskåringen (bare 2012/13–2018/19): 96 skåringer av 86 ulike varianter er ført i loggen. Mange kom til underveis (finere K-grid, felles valg av K og c, justering for stilling, «orakel» med faktisk startkeeper, snitt av to skuddmål, stor K tidlig på skuddrating). Alle er med i tellingen.

## Hovedkandidat (låst 3. desember, før 2019/20–2025/26 er skåret)

Lavest log loss i utviklingen: **A7**, Δ −0,00365 mot M1 [−0,0056, −0,0017], bedre i 7 av 7 sesonger. Innenfor 0,0002: A7c (snitt av to skuddmål), A7b (bare målratingen får sluttspill), B10k (uten sluttspill, men med større K tidlig i sesongen) og B12 (A7 + åpningslag). Ingen av dem er enklere: A7c trenger en rapport til, A7b bruker de samme dataene, B10k har en ekstra hyperparameter per rating, B12 krever spillerdata. Den klart enkleste uten sluttspill (B10h, −0,0033) ligger 0,0003 bak. A7 velges.

A7 nøyaktig:

- `ne`: rating på målforskjell uten mål i tomt mål, overtid (3 mot 3) og straffekonkurranse. Før 2010/11, der styrkefordelingen ikke er hentet, brukes målforskjell i ordinær tid klippet til ±4. K ∈ {0,004, 0,006, 0,008, 0,011, 0,015, 0,02, 0,03}, c ∈ {0,35, 0,5, 0,65, 0,8}.
- `evs`: rating på andel skudd på mål ved like mange spillere, (for − mot) / (for + mot), fra keeperrapporten. K ∈ {0,065, 0,09, 0,12, 0,16}, c ∈ {0, 0,2, 0,35, 0,5}.
- Sluttspillkamper oppdaterer begge ratingene, men er aldri test- eller treningskamper (bortsett fra de 12 i seriespillet 2020, som M1 også har).
- K og c velges felles for de to ratingene: lavest kvadratfeil på målforskjell (±4) sammen med back-to-back, på sesongene før S.
- Multinomisk logistisk på [ne-differanse, evs-differanse, home_b2b, away_b2b], trent på 2010/11–(S−1) uten vekting, L2 som i M1. q som i M1.

Utforskende varianter som skåres på de urørte sesongene etterpå, uten å kunne velges: resten av tabellen, A7 med vektet trening (nøstet halveringstid), A7 med løpende hjemmefordel, A7 med Elo i tillegg.

## Etter låsing (3. desember)

- 19 varianter er skåret etter at A7 var låst, uten å kunne velges: de varslede over, nedskaleringer av A7 (deriblant A7n, Elo + skuddandel), M0, M3 og M4 på nytt, og seks keepervarianter for å sjekke at ikke én innstilling avgjorde. Til sammen 105 ulike varianter og 245 skåringer.
- Første kjøring på de urørte sesongene stoppet for noen av hjelpescriptene (sesonglista manglet 2012/13–2014/15). Etter rettelsen er A7 identisk til siste desimal.
