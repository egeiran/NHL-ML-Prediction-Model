# Markedsanalyse

_Generert 2026-12-07 23:09 UTC av `NHL/analyze_market.py`. Kun stdlib; tallene kan gjenskapes lokalt._

Basisrater (grunnserie 2005/06–2019/20): hjemme 43,0 %, OT/SO 23,3 %, borte 33,7 %.

## A. Modellen mot NT-markedet (HUB, bet-loggene)

468 avgjorte kamper med full 3-veis NT-odds (2026-09-28 – 2026-12-07).

**NT-margin på HUB:** snitt 11,5 %, median 12,0 %. Spiller man alt flatt, er det marginen man taper.

### Log loss (lavere er bedre)

| Utvalg | n | Basisrater | NT-marked | Modell | Modell − marked (95 % CI) |
| --- | ---: | ---: | ---: | ---: | --- |
| Alle | 468 | 1,0669 | 1,0208 | 1,0371 | 0,0163 [0,0058, 0,0266] – modellen dårligere |
| Før 2026-10-18 (Random Forest) | 133 | 1,0766 | 1,0233 | 1,0623 | 0,0390 [0,0127, 0,0648] – modellen dårligere |
| Fra 2026-10-18 (M1) | 300 | 1,0653 | 1,0289 | 1,0353 | 0,0064 [-0,0046, 0,0172] – ikke signifikant |
| A7, modellen i bruk | 35 | 1,0431 | 0,9422 | 0,9569 | 0,0146 [-0,0128, 0,0430] – ikke signifikant |

### Blanding: p ∝ marked^(1−w) · modell^w (i utvalget, ikke ut-av-utvalg)

| w | Log loss |
| ---: | ---: |
| 0,0 | 1,0208 |
| 0,1 | 1,0218 |
| 0,2 | 1,0229 |
| 0,3 | 1,0242 |
| 0,5 | 1,0271 |
| 0,7 | 1,0307 |
| 1,0 | 1,0371 |

Beste vekt på modellen: **w = 0,0**. Markedet alene er best – modellen tilfører ikke informasjon utover oddsen.

### Linjebevegelse fra beslutning til sluttodds (HUB)

278 kamper med sluttodds. Snitt |Δp(hjemme)| = 0,84 %. Korrelasjon mellom modellens uenighet med markedet og retningen markedet beveger seg: **0,037**. Nær null betyr at markedet ikke beveger seg mot modellen.

### ROI ved å spille alle utfall flatt, per oddsbøtte

| Odds | n | ROI |
| --- | ---: | ---: |
| < 1,70 | 53 | +12,5 % |
| 1,70–2,10 | 225 | +0,4 % |
| 2,10–2,60 | 363 | -13,6 % |
| 2,60–3,30 | 211 | -14,4 % |
| ≥ 3,30 | 84 | -32,4 % |
| Uavgjort | 468 | -17,0 % |

Favoritt/longshot-skjevhet: NT tar mer margin på underdogs enn på favoritter.

### Kalibrering, hjemmeseier (snitt predikert vs. faktisk per tredjedel)

| Kilde | Lav | Midt | Høy |
| --- | --- | --- | --- |
| NT-marked | 32,6 % / 23,7 % | 41,2 % / 37,8 % | 51,1 % / 58,3 % |
| Modell | 34,5 % / 30,1 % | 42,6 % / 37,2 % | 51,6 % / 52,6 % |

## B. Snapshot-loggen (alle NT-markeder + Pinnacle)

108 kjøringer, 629 NT-snapshots, 730 skarpe snapshots.

### NT-margin per marked (siste snapshot per kamp)

| Marked | Kamper | Snittmargin |
| --- | ---: | ---: |
| HUB (1X2) | 160 | 11,8 % |
| Vinner inkl. OT | 160 | 7,9 % |
| Uavgjort tilbakebetales | 160 | 8,0 % |
| Blir det overtid? | 160 | 7,1 % |
| Over/under 3.5 | 97 | 8,0 % |
| Over/under 4.5 | 160 | 8,0 % |
| Over/under 5.5 | 160 | 8,0 % |
| Over/under 6.5 | 160 | 8,0 % |
| Over/under 7.5 | 160 | 8,5 % |
| Over/under 8.5 | 63 | 8,1 % |

### NT vinner inkl. OT: bevegelse fra morgen (08 UTC) til siste snapshot før start

114 kamper. Snitt |Δp(hjemme)| = 1,06 %, andel kamper som flyttet seg > 1 pp: 47 %.

### NT vinner inkl. OT mot Pinnacle (samme kjøring)

601 parvise snapshots. Pinnacles margin: 2,6 %. NT − Pinnacle i margin-fri P(hjemme): snitt -0,01 %, sd 0,70 %.

Beste side hos NT har EV > 0 mot Pinnacle i **0,0 %** av tilfellene, EV > 3 % i 0,0 %. Snitt beste-EV: -5,4 %.

### Når bør den daglige kjøringen gå? (beslutning 3)

| Tidspunkt (UTC) | Kamper | Spill | Snitt EV mot close per kamp | Senere − 08 (95 % CI) |
| --- | ---: | ---: | ---: | --- |
| 08:xx | 146 | 0 | +0,00 % | – |
| 09:xx | 71 | 0 | +0,00 % | +0,00 % [+0,00 %, +0,00 %] (n=62) |
| 10:xx | 39 | 0 | +0,00 % | +0,00 % [+0,00 %, +0,00 %] (n=37) |
| 11:xx | 14 | 0 | +0,00 % | – |
| 14:xx | 3 | 0 | +0,00 % | – |
| 15:xx | 3 | 0 | +0,00 % | – |
| 17:xx | 3 | 0 | +0,00 % | – |
| 18:xx | 21 | 0 | +0,00 % | – |
| 20:xx | 12 | 0 | +0,00 % | – |
| 21:xx | 33 | 0 | +0,00 % | +0,00 % [+0,00 %, +0,00 %] (n=33) |
| 22:xx | 25 | 0 | +0,00 % | – |
| 23:xx | 48 | 0 | +0,00 % | +0,00 % [+0,00 %, +0,00 %] (n=45) |
| 00:xx | 44 | 0 | +0,00 % | +0,00 % [+0,00 %, +0,00 %] (n=44) |
| 01:xx | 10 | 0 | +0,00 % | – |
| 02:xx | 34 | 0 | +0,00 % | +0,00 % [+0,00 %, +0,00 %] (n=34) |
| 03:xx | 30 | 0 | +0,00 % | – |
| 04:xx | 24 | 0 | +0,00 % | – |
| 07:xx | 6 | 0 | +0,00 % | – |

Ingen senere kjøring slår 08 UTC signifikant på ≥ 300 kamper ennå – behold 08.

## C. Skyggestrategien ml-sharp-v1 (vinner inkl. OT mot Pinnacle)

146 kamper vurdert, 146 med Pinnacle-pris. 0 spill (0 åpne), 0 av 0 avgjorte vunnet, resultat +0 kr (ROI –).

**CLV mot Pinnacle-close:** snitt – på 0 spill, 90 %-CI [–, –]. Fremdrift mot 150 spill: 0 %. Kriteriet er ikke oppfylt ennå.

Grunner til å la være: below_ev 146.
