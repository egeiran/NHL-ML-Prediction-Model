# Markedsanalyse

_Generert 2026-12-28 20:15 UTC av `NHL/analyze_market.py`. Kun stdlib; tallene kan gjenskapes lokalt._

Basisrater (grunnserie 2005/06–2019/20): hjemme 43,0 %, OT/SO 23,3 %, borte 33,7 %.

## A. Modellen mot NT-markedet (HUB, bet-loggene)

602 avgjorte kamper med full 3-veis NT-odds (2026-09-28 – 2026-12-27).

**NT-margin på HUB:** snitt 11,2 %, median 12,0 %. Spiller man alt flatt, er det marginen man taper.

### Log loss (lavere er bedre)

| Utvalg | n | Basisrater | NT-marked | Modell | Modell − marked (95 % CI) |
| --- | ---: | ---: | ---: | ---: | --- |
| Alle | 602 | 1,0729 | 1,0357 | 1,0520 | 0,0164 [0,0071, 0,0254] – modellen dårligere |
| Før 2026-10-18 (Random Forest) | 133 | 1,0766 | 1,0233 | 1,0623 | 0,0390 [0,0127, 0,0648] – modellen dårligere |
| Fra 2026-10-18 (M1) | 300 | 1,0653 | 1,0289 | 1,0353 | 0,0064 [-0,0046, 0,0172] – ikke signifikant |
| A7, modellen i bruk | 169 | 1,0835 | 1,0575 | 1,0736 | 0,0161 [-0,0002, 0,0327] – ikke signifikant |

### Blanding: p ∝ marked^(1−w) · modell^w (i utvalget, ikke ut-av-utvalg)

| w | Log loss |
| ---: | ---: |
| 0,0 | 1,0357 |
| 0,1 | 1,0367 |
| 0,2 | 1,0378 |
| 0,3 | 1,0391 |
| 0,5 | 1,0421 |
| 0,7 | 1,0456 |
| 1,0 | 1,0520 |

Beste vekt på modellen: **w = 0,0**. Markedet alene er best – modellen tilfører ikke informasjon utover oddsen.

### Linjebevegelse fra beslutning til sluttodds (HUB)

347 kamper med sluttodds. Snitt |Δp(hjemme)| = 0,90 %. Korrelasjon mellom modellens uenighet med markedet og retningen markedet beveger seg: **0,060**. Nær null betyr at markedet ikke beveger seg mot modellen.

### ROI ved å spille alle utfall flatt, per oddsbøtte

| Odds | n | ROI |
| --- | ---: | ---: |
| < 1,70 | 69 | +9,4 % |
| 1,70–2,10 | 298 | -5,3 % |
| 2,10–2,60 | 434 | -16,1 % |
| 2,60–3,30 | 283 | -13,2 % |
| ≥ 3,30 | 120 | -23,9 % |
| Uavgjort | 602 | -8,8 % |

Favoritt/longshot-skjevhet: NT tar mer margin på underdogs enn på favoritter.

### Kalibrering, hjemmeseier (snitt predikert vs. faktisk per tredjedel)

| Kilde | Lav | Midt | Høy |
| --- | --- | --- | --- |
| NT-marked | 32,5 % / 27,0 % | 41,4 % / 39,3 % | 51,5 % / 55,2 % |
| Modell | 33,9 % / 33,5 % | 42,8 % / 39,8 % | 52,6 % / 48,3 % |

## B. Snapshot-loggen (alle NT-markeder + Pinnacle)

214 kjøringer, 1281 NT-snapshots, 1456 skarpe snapshots.

### NT-margin per marked (siste snapshot per kamp)

| Marked | Kamper | Snittmargin |
| --- | ---: | ---: |
| HUB (1X2) | 299 | 11,8 % |
| Vinner inkl. OT | 299 | 8,0 % |
| Uavgjort tilbakebetales | 299 | 8,1 % |
| Blir det overtid? | 299 | 7,0 % |
| Over/under 3.5 | 174 | 8,0 % |
| Over/under 4.5 | 299 | 8,1 % |
| Over/under 5.5 | 299 | 8,0 % |
| Over/under 6.5 | 299 | 8,0 % |
| Over/under 7.5 | 299 | 8,5 % |
| Over/under 8.5 | 125 | 8,1 % |

### NT vinner inkl. OT: bevegelse fra morgen (08 UTC) til siste snapshot før start

212 kamper. Snitt |Δp(hjemme)| = 1,14 %, andel kamper som flyttet seg > 1 pp: 50 %.

### NT vinner inkl. OT mot Pinnacle (samme kjøring)

1202 parvise snapshots. Pinnacles margin: 2,6 %. NT − Pinnacle i margin-fri P(hjemme): snitt -0,07 %, sd 0,77 %.

Beste side hos NT har EV > 0 mot Pinnacle i **0,0 %** av tilfellene, EV > 3 % i 0,0 %. Snitt beste-EV: -5,2 %.

### Når bør den daglige kjøringen gå? (beslutning 3)

| Tidspunkt (UTC) | Kamper | Spill | Snitt EV mot close per kamp | Senere − 08 (95 % CI) |
| --- | ---: | ---: | ---: | --- |
| 08:xx | 282 | 0 | +0,00 % | – |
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
| 20:xx | 63 | 0 | +0,00 % | +0,00 % [+0,00 %, +0,00 %] (n=61) |
| 21:xx | 44 | 0 | +0,00 % | +0,00 % [+0,00 %, +0,00 %] (n=44) |
| 22:xx | 37 | 0 | +0,00 % | +0,00 % [+0,00 %, +0,00 %] (n=37) |
| 23:xx | 99 | 0 | +0,00 % | +0,00 % [+0,00 %, +0,00 %] (n=96) |
| 00:xx | 44 | 0 | +0,00 % | +0,00 % [+0,00 %, +0,00 %] (n=44) |
| 01:xx | 39 | 0 | +0,00 % | +0,00 % [+0,00 %, +0,00 %] (n=36) |
| 02:xx | 52 | 0 | +0,00 % | +0,00 % [+0,00 %, +0,00 %] (n=52) |
| 03:xx | 30 | 0 | +0,00 % | – |
| 04:xx | 24 | 0 | +0,00 % | – |
| 06:xx | 30 | 0 | +0,00 % | +0,00 % [+0,00 %, +0,00 %] (n=30) |
| 07:xx | 66 | 0 | +0,00 % | +0,00 % [+0,00 %, +0,00 %] (n=59) |

Ingen senere kjøring slår 08 UTC signifikant på ≥ 300 kamper ennå – behold 08.

## C. Skyggestrategien ml-sharp-v1 (vinner inkl. OT mot Pinnacle)

269 kamper vurdert, 264 med Pinnacle-pris. 0 spill (0 åpne), 0 av 0 avgjorte vunnet, resultat +0 kr (ROI –).

**CLV mot Pinnacle-close:** snitt – på 0 spill, 90 %-CI [–, –]. Fremdrift mot 150 spill: 0 %. Kriteriet er ikke oppfylt ennå.

Grunner til å la være: below_ev 264, no_sharp 5.
