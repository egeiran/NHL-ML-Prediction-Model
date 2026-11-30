# Markedsanalyse

_Generert 2026-11-30 22:50 UTC av `NHL/analyze_market.py`. Kun stdlib; tallene kan gjenskapes lokalt._

Basisrater (grunnserie 2005/06–2019/20): hjemme 43,0 %, OT/SO 23,3 %, borte 33,7 %.

## A. Modellen mot NT-markedet (HUB, bet-loggene)

428 avgjorte kamper med full 3-veis NT-odds (2026-09-28 – 2026-11-29).

**NT-margin på HUB:** snitt 11,5 %, median 12,0 %. Spiller man alt flatt, er det marginen man taper.

### Log loss (lavere er bedre)

| Utvalg | n | Basisrater | NT-marked | Modell | Modell − marked (95 % CI) |
| --- | ---: | ---: | ---: | ---: | --- |
| Alle | 428 | 1,0683 | 1,0262 | 1,0424 | 0,0162 [0,0051, 0,0276] – modellen dårligere |
| Før 2026-10-18 (Random Forest) | 133 | 1,0766 | 1,0233 | 1,0623 | 0,0390 [0,0127, 0,0648] – modellen dårligere |
| Fra 2026-10-18 (logistisk, dagens) | 295 | 1,0645 | 1,0274 | 1,0334 | 0,0060 [-0,0050, 0,0169] – ikke signifikant |

### Blanding: p ∝ marked^(1−w) · modell^w (i utvalget, ikke ut-av-utvalg)

| w | Log loss |
| ---: | ---: |
| 0,0 | 1,0262 |
| 0,1 | 1,0271 |
| 0,2 | 1,0282 |
| 0,3 | 1,0294 |
| 0,5 | 1,0324 |
| 0,7 | 1,0359 |
| 1,0 | 1,0424 |

Beste vekt på modellen: **w = 0,0**. Markedet alene er best – modellen tilfører ikke informasjon utover oddsen.

### Linjebevegelse fra beslutning til sluttodds (HUB)

254 kamper med sluttodds. Snitt |Δp(hjemme)| = 0,82 %. Korrelasjon mellom modellens uenighet med markedet og retningen markedet beveger seg: **0,046**. Nær null betyr at markedet ikke beveger seg mot modellen.

### ROI ved å spille alle utfall flatt, per oddsbøtte

| Odds | n | ROI |
| --- | ---: | ---: |
| < 1,70 | 48 | +18,0 % |
| 1,70–2,10 | 202 | -4,8 % |
| 2,10–2,60 | 341 | -14,1 % |
| 2,60–3,30 | 191 | -9,8 % |
| ≥ 3,30 | 74 | -36,1 % |
| Uavgjort | 428 | -14,8 % |

Favoritt/longshot-skjevhet: NT tar mer margin på underdogs enn på favoritter.

### Kalibrering, hjemmeseier (snitt predikert vs. faktisk per tredjedel)

| Kilde | Lav | Midt | Høy |
| --- | --- | --- | --- |
| NT-marked | 32,9 % / 25,4 % | 41,2 % / 37,1 % | 51,0 % / 58,0 % |
| Modell | 35,1 % / 31,7 % | 42,6 % / 37,1 % | 51,3 % / 51,7 % |

## B. Snapshot-loggen (alle NT-markeder + Pinnacle)

76 kjøringer, 448 NT-snapshots, 518 skarpe snapshots.

### NT-margin per marked (siste snapshot per kamp)

| Marked | Kamper | Snittmargin |
| --- | ---: | ---: |
| HUB (1X2) | 110 | 11,8 % |
| Vinner inkl. OT | 110 | 8,0 % |
| Uavgjort tilbakebetales | 110 | 8,0 % |
| Blir det overtid? | 110 | 7,1 % |
| Over/under 3.5 | 66 | 8,0 % |
| Over/under 4.5 | 110 | 8,1 % |
| Over/under 5.5 | 110 | 8,0 % |
| Over/under 6.5 | 110 | 8,0 % |
| Over/under 7.5 | 110 | 8,5 % |
| Over/under 8.5 | 44 | 8,1 % |

### NT vinner inkl. OT: bevegelse fra morgen (08 UTC) til siste snapshot før start

87 kamper. Snitt |Δp(hjemme)| = 1,07 %, andel kamper som flyttet seg > 1 pp: 47 %.

### NT vinner inkl. OT mot Pinnacle (samme kjøring)

421 parvise snapshots. Pinnacles margin: 2,7 %. NT − Pinnacle i margin-fri P(hjemme): snitt -0,06 %, sd 0,69 %.

Beste side hos NT har EV > 0 mot Pinnacle i **0,0 %** av tilfellene, EV > 3 % i 0,0 %. Snitt beste-EV: -5,5 %.

### Når bør den daglige kjøringen gå? (beslutning 3)

| Tidspunkt (UTC) | Kamper | Spill | Snitt EV mot close per kamp | Senere − 08 (95 % CI) |
| --- | ---: | ---: | ---: | --- |
| 08:xx | 109 | 0 | +0,00 % | – |
| 09:xx | 45 | 0 | +0,00 % | +0,00 % [+0,00 %, +0,00 %] (n=45) |
| 10:xx | 35 | 0 | +0,00 % | +0,00 % [+0,00 %, +0,00 %] (n=34) |
| 11:xx | 1 | 0 | +0,00 % | – |
| 21:xx | 21 | 0 | +0,00 % | – |
| 22:xx | 14 | 0 | +0,00 % | – |
| 23:xx | 41 | 0 | +0,00 % | +0,00 % [+0,00 %, +0,00 %] (n=41) |
| 00:xx | 44 | 0 | +0,00 % | +0,00 % [+0,00 %, +0,00 %] (n=44) |
| 01:xx | 7 | 0 | +0,00 % | – |
| 02:xx | 26 | 0 | +0,00 % | – |
| 03:xx | 23 | 0 | +0,00 % | – |
| 04:xx | 24 | 0 | +0,00 % | – |

Ingen senere kjøring slår 08 UTC signifikant på ≥ 300 kamper ennå – behold 08.

## C. Skyggestrategien ml-sharp-v1 (vinner inkl. OT mot Pinnacle)

109 kamper vurdert, 109 med Pinnacle-pris. 0 spill (0 åpne), 0 av 0 avgjorte vunnet, resultat +0 kr (ROI –).

**CLV mot Pinnacle-close:** snitt – på 0 spill, 90 %-CI [–, –]. Fremdrift mot 150 spill: 0 %. Kriteriet er ikke oppfylt ennå.

Grunner til å la være: below_ev 109.
