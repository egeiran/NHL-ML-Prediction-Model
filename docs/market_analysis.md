# Markedsanalyse

_Generert 2026-12-15 06:55 UTC av `NHL/analyze_market.py`. Kun stdlib; tallene kan gjenskapes lokalt._

Basisrater (grunnserie 2005/06–2019/20): hjemme 43,0 %, OT/SO 23,3 %, borte 33,7 %.

## A. Modellen mot NT-markedet (HUB, bet-loggene)

520 avgjorte kamper med full 3-veis NT-odds (2026-09-28 – 2026-12-13).

**NT-margin på HUB:** snitt 11,4 %, median 12,0 %. Spiller man alt flatt, er det marginen man taper.

### Log loss (lavere er bedre)

| Utvalg | n | Basisrater | NT-marked | Modell | Modell − marked (95 % CI) |
| --- | ---: | ---: | ---: | ---: | --- |
| Alle | 520 | 1,0686 | 1,0205 | 1,0359 | 0,0154 [0,0056, 0,0254] – modellen dårligere |
| Før 2026-10-18 (Random Forest) | 133 | 1,0766 | 1,0233 | 1,0623 | 0,0390 [0,0127, 0,0648] – modellen dårligere |
| Fra 2026-10-18 (M1) | 300 | 1,0653 | 1,0289 | 1,0353 | 0,0064 [-0,0046, 0,0172] – ikke signifikant |
| A7, modellen i bruk | 87 | 1,0675 | 0,9874 | 0,9975 | 0,0100 [-0,0101, 0,0311] – ikke signifikant |

### Blanding: p ∝ marked^(1−w) · modell^w (i utvalget, ikke ut-av-utvalg)

| w | Log loss |
| ---: | ---: |
| 0,0 | 1,0205 |
| 0,1 | 1,0214 |
| 0,2 | 1,0224 |
| 0,3 | 1,0236 |
| 0,5 | 1,0264 |
| 0,7 | 1,0298 |
| 1,0 | 1,0359 |

Beste vekt på modellen: **w = 0,0**. Markedet alene er best – modellen tilfører ikke informasjon utover oddsen.

### Linjebevegelse fra beslutning til sluttodds (HUB)

283 kamper med sluttodds. Snitt |Δp(hjemme)| = 0,84 %. Korrelasjon mellom modellens uenighet med markedet og retningen markedet beveger seg: **0,031**. Nær null betyr at markedet ikke beveger seg mot modellen.

### ROI ved å spille alle utfall flatt, per oddsbøtte

| Odds | n | ROI |
| --- | ---: | ---: |
| < 1,70 | 59 | +11,5 % |
| 1,70–2,10 | 254 | -0,2 % |
| 2,10–2,60 | 387 | -13,2 % |
| 2,60–3,30 | 243 | -16,5 % |
| ≥ 3,30 | 97 | -37,1 % |
| Uavgjort | 520 | -14,4 % |

Favoritt/longshot-skjevhet: NT tar mer margin på underdogs enn på favoritter.

### Kalibrering, hjemmeseier (snitt predikert vs. faktisk per tredjedel)

| Kilde | Lav | Midt | Høy |
| --- | --- | --- | --- |
| NT-marked | 32,5 % / 23,7 % | 41,3 % / 39,9 % | 51,2 % / 56,9 % |
| Modell | 34,2 % / 29,5 % | 42,7 % / 38,7 % | 52,0 % / 52,3 % |

## B. Snapshot-loggen (alle NT-markeder + Pinnacle)

143 kjøringer, 865 NT-snapshots, 989 skarpe snapshots.

### NT-margin per marked (siste snapshot per kamp)

| Marked | Kamper | Snittmargin |
| --- | ---: | ---: |
| HUB (1X2) | 221 | 11,6 % |
| Vinner inkl. OT | 221 | 8,0 % |
| Uavgjort tilbakebetales | 210 | 8,0 % |
| Blir det overtid? | 210 | 7,0 % |
| Over/under 3.5 | 132 | 8,0 % |
| Over/under 4.5 | 221 | 8,0 % |
| Over/under 5.5 | 221 | 8,0 % |
| Over/under 6.5 | 221 | 8,0 % |
| Over/under 7.5 | 221 | 8,5 % |
| Over/under 8.5 | 89 | 8,1 % |

### NT vinner inkl. OT: bevegelse fra morgen (08 UTC) til siste snapshot før start

137 kamper. Snitt |Δp(hjemme)| = 1,10 %, andel kamper som flyttet seg > 1 pp: 49 %.

### NT vinner inkl. OT mot Pinnacle (samme kjøring)

815 parvise snapshots. Pinnacles margin: 2,6 %. NT − Pinnacle i margin-fri P(hjemme): snitt -0,06 %, sd 0,75 %.

Beste side hos NT har EV > 0 mot Pinnacle i **0,0 %** av tilfellene, EV > 3 % i 0,0 %. Snitt beste-EV: -5,3 %.

### Når bør den daglige kjøringen gå? (beslutning 3)

| Tidspunkt (UTC) | Kamper | Spill | Snitt EV mot close per kamp | Senere − 08 (95 % CI) |
| --- | ---: | ---: | ---: | --- |
| 08:xx | 205 | 0 | +0,00 % | – |
| 09:xx | 79 | 0 | +0,00 % | +0,00 % [+0,00 %, +0,00 %] (n=70) |
| 10:xx | 66 | 0 | +0,00 % | +0,00 % [+0,00 %, +0,00 %] (n=64) |
| 11:xx | 29 | 0 | +0,00 % | – |
| 12:xx | 9 | 0 | +0,00 % | – |
| 13:xx | 3 | 0 | +0,00 % | – |
| 14:xx | 3 | 0 | +0,00 % | – |
| 15:xx | 18 | 0 | +0,00 % | – |
| 16:xx | 13 | 0 | +0,00 % | – |
| 17:xx | 7 | 0 | +0,00 % | – |
| 18:xx | 21 | 0 | +0,00 % | – |
| 20:xx | 12 | 0 | +0,00 % | – |
| 21:xx | 33 | 0 | +0,00 % | +0,00 % [+0,00 %, +0,00 %] (n=33) |
| 22:xx | 25 | 0 | +0,00 % | – |
| 23:xx | 48 | 0 | +0,00 % | +0,00 % [+0,00 %, +0,00 %] (n=45) |
| 00:xx | 44 | 0 | +0,00 % | +0,00 % [+0,00 %, +0,00 %] (n=44) |
| 01:xx | 10 | 0 | +0,00 % | – |
| 02:xx | 35 | 0 | +0,00 % | +0,00 % [+0,00 %, +0,00 %] (n=35) |
| 03:xx | 30 | 0 | +0,00 % | – |
| 04:xx | 24 | 0 | +0,00 % | – |
| 06:xx | 21 | 0 | +0,00 % | – |
| 07:xx | 16 | 0 | +0,00 % | – |

Ingen senere kjøring slår 08 UTC signifikant på ≥ 300 kamper ennå – behold 08.

## C. Skyggestrategien ml-sharp-v1 (vinner inkl. OT mot Pinnacle)

192 kamper vurdert, 187 med Pinnacle-pris. 0 spill (0 åpne), 0 av 0 avgjorte vunnet, resultat +0 kr (ROI –).

**CLV mot Pinnacle-close:** snitt – på 0 spill, 90 %-CI [–, –]. Fremdrift mot 150 spill: 0 %. Kriteriet er ikke oppfylt ennå.

Grunner til å la være: below_ev 187, no_sharp 5.
