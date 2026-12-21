# Markedsanalyse

_Generert 2026-12-21 19:19 UTC av `NHL/analyze_market.py`. Kun stdlib; tallene kan gjenskapes lokalt._

Basisrater (grunnserie 2005/06–2019/20): hjemme 43,0 %, OT/SO 23,3 %, borte 33,7 %.

## A. Modellen mot NT-markedet (HUB, bet-loggene)

568 avgjorte kamper med full 3-veis NT-odds (2026-09-28 – 2026-12-20).

**NT-margin på HUB:** snitt 11,2 %, median 12,0 %. Spiller man alt flatt, er det marginen man taper.

### Log loss (lavere er bedre)

| Utvalg | n | Basisrater | NT-marked | Modell | Modell − marked (95 % CI) |
| --- | ---: | ---: | ---: | ---: | --- |
| Alle | 568 | 1,0746 | 1,0307 | 1,0479 | 0,0172 [0,0079, 0,0267] – modellen dårligere |
| Før 2026-10-18 (Random Forest) | 133 | 1,0766 | 1,0233 | 1,0623 | 0,0390 [0,0127, 0,0648] – modellen dårligere |
| Fra 2026-10-18 (M1) | 300 | 1,0653 | 1,0289 | 1,0353 | 0,0064 [-0,0046, 0,0172] – ikke signifikant |
| A7, modellen i bruk | 135 | 1,0931 | 1,0419 | 1,0618 | 0,0198 [0,0028, 0,0374] – modellen dårligere |

### Blanding: p ∝ marked^(1−w) · modell^w (i utvalget, ikke ut-av-utvalg)

| w | Log loss |
| ---: | ---: |
| 0,0 | 1,0307 |
| 0,1 | 1,0318 |
| 0,2 | 1,0330 |
| 0,3 | 1,0344 |
| 0,5 | 1,0375 |
| 0,7 | 1,0413 |
| 1,0 | 1,0479 |

Beste vekt på modellen: **w = 0,0**. Markedet alene er best – modellen tilfører ikke informasjon utover oddsen.

### Linjebevegelse fra beslutning til sluttodds (HUB)

315 kamper med sluttodds. Snitt |Δp(hjemme)| = 0,89 %. Korrelasjon mellom modellens uenighet med markedet og retningen markedet beveger seg: **0,046**. Nær null betyr at markedet ikke beveger seg mot modellen.

### ROI ved å spille alle utfall flatt, per oddsbøtte

| Odds | n | ROI |
| --- | ---: | ---: |
| < 1,70 | 65 | +11,3 % |
| 1,70–2,10 | 279 | -2,4 % |
| 2,10–2,60 | 416 | -16,4 % |
| 2,60–3,30 | 264 | -16,9 % |
| ≥ 3,30 | 112 | -28,5 % |
| Uavgjort | 568 | -8,9 % |

Favoritt/longshot-skjevhet: NT tar mer margin på underdogs enn på favoritter.

### Kalibrering, hjemmeseier (snitt predikert vs. faktisk per tredjedel)

| Kilde | Lav | Midt | Høy |
| --- | --- | --- | --- |
| NT-marked | 32,7 % / 25,4 % | 41,5 % / 38,1 % | 51,5 % / 55,8 % |
| Modell | 34,2 % / 30,7 % | 43,0 % / 40,2 % | 52,5 % / 48,4 % |

## B. Snapshot-loggen (alle NT-markeder + Pinnacle)

178 kjøringer, 1112 NT-snapshots, 1269 skarpe snapshots.

### NT-margin per marked (siste snapshot per kamp)

| Marked | Kamper | Snittmargin |
| --- | ---: | ---: |
| HUB (1X2) | 263 | 11,8 % |
| Vinner inkl. OT | 263 | 8,0 % |
| Uavgjort tilbakebetales | 263 | 8,1 % |
| Blir det overtid? | 263 | 7,0 % |
| Over/under 3.5 | 152 | 8,0 % |
| Over/under 4.5 | 263 | 8,0 % |
| Over/under 5.5 | 263 | 8,0 % |
| Over/under 6.5 | 263 | 8,0 % |
| Over/under 7.5 | 263 | 8,5 % |
| Over/under 8.5 | 111 | 8,1 % |

### NT vinner inkl. OT: bevegelse fra morgen (08 UTC) til siste snapshot før start

180 kamper. Snitt |Δp(hjemme)| = 1,16 %, andel kamper som flyttet seg > 1 pp: 51 %.

### NT vinner inkl. OT mot Pinnacle (samme kjøring)

1044 parvise snapshots. Pinnacles margin: 2,6 %. NT − Pinnacle i margin-fri P(hjemme): snitt -0,08 %, sd 0,78 %.

Beste side hos NT har EV > 0 mot Pinnacle i **0,0 %** av tilfellene, EV > 3 % i 0,0 %. Snitt beste-EV: -5,2 %.

### Når bør den daglige kjøringen gå? (beslutning 3)

| Tidspunkt (UTC) | Kamper | Spill | Snitt EV mot close per kamp | Senere − 08 (95 % CI) |
| --- | ---: | ---: | ---: | --- |
| 08:xx | 246 | 0 | +0,00 % | – |
| 09:xx | 83 | 0 | +0,00 % | +0,00 % [+0,00 %, +0,00 %] (n=74) |
| 10:xx | 66 | 0 | +0,00 % | +0,00 % [+0,00 %, +0,00 %] (n=64) |
| 11:xx | 29 | 0 | +0,00 % | – |
| 12:xx | 22 | 0 | +0,00 % | – |
| 13:xx | 3 | 0 | +0,00 % | – |
| 14:xx | 13 | 0 | +0,00 % | – |
| 15:xx | 18 | 0 | +0,00 % | – |
| 16:xx | 24 | 0 | +0,00 % | – |
| 17:xx | 7 | 0 | +0,00 % | – |
| 18:xx | 21 | 0 | +0,00 % | – |
| 19:xx | 7 | 0 | +0,00 % | – |
| 20:xx | 46 | 0 | +0,00 % | +0,00 % [+0,00 %, +0,00 %] (n=44) |
| 21:xx | 33 | 0 | +0,00 % | +0,00 % [+0,00 %, +0,00 %] (n=33) |
| 22:xx | 37 | 0 | +0,00 % | +0,00 % [+0,00 %, +0,00 %] (n=37) |
| 23:xx | 69 | 0 | +0,00 % | +0,00 % [+0,00 %, +0,00 %] (n=66) |
| 00:xx | 44 | 0 | +0,00 % | +0,00 % [+0,00 %, +0,00 %] (n=44) |
| 01:xx | 32 | 0 | +0,00 % | – |
| 02:xx | 43 | 0 | +0,00 % | +0,00 % [+0,00 %, +0,00 %] (n=43) |
| 03:xx | 30 | 0 | +0,00 % | – |
| 04:xx | 24 | 0 | +0,00 % | – |
| 06:xx | 30 | 0 | +0,00 % | +0,00 % [+0,00 %, +0,00 %] (n=30) |
| 07:xx | 46 | 0 | +0,00 % | +0,00 % [+0,00 %, +0,00 %] (n=39) |

Ingen senere kjøring slår 08 UTC signifikant på ≥ 300 kamper ennå – behold 08.

## C. Skyggestrategien ml-sharp-v1 (vinner inkl. OT mot Pinnacle)

233 kamper vurdert, 228 med Pinnacle-pris. 0 spill (0 åpne), 0 av 0 avgjorte vunnet, resultat +0 kr (ROI –).

**CLV mot Pinnacle-close:** snitt – på 0 spill, 90 %-CI [–, –]. Fremdrift mot 150 spill: 0 %. Kriteriet er ikke oppfylt ennå.

Grunner til å la være: below_ev 228, no_sharp 5.
