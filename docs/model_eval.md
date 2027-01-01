# Modellevaluering (walk-forward)

_Generert av `NHL/evaluate_models.py` på 30255 grunnseriekamper (game.csv + NHL-APIet). Testsesonger: 2015/16, 2016/17, 2017/18, 2018/19, 2019/20, 2020/21, 2021/22, 2022/23, 2023/24, 2024/25, 2025/26, 13524 kamper. Hver sesong er testet med modellen trent på alle sesongene før._

Log loss: lavere er bedre. Δ er forskjellen mot M1 (modellen i bruk fram til A7) per kamp med parret bootstrap, 95 %-intervall. Negativ Δ betyr bedre enn M1. Kalibreringsstigning 1,0 = perfekt; under 1 = overkonfident.

| | Modell | LL ordinær tid (HUB) | Δ mot M1 | LL vinner inkl. OT | Δ mot M1 | Kalibrering ML |
| --- | --- | ---: | --- | ---: | --- | ---: |
| M0 | Basisrater | 1,0669 | 0,0219 [0,0185, 0,0251] | 0,6900 | 0,0203 [0,0171, 0,0234] | – |
| M1 | Logistisk, Elo + b2b | 1,0451 | – | 0,6697 | – | 1,06 |
| M2 | Binær logistisk på vinner inkl. OT | – | – | 0,6696 | -0,0001 [-0,0003, 0,0001] | 1,09 |
| M3 | Tunet Elo + b2b | 1,0444 | -0,0006 [-0,0011, -0,0002] ✓ | 0,6692 | -0,0005 [-0,0009, -0,0000] ✓ | 1,04 |
| M4 | M3 + hvile/reise | 1,0447 | -0,0003 [-0,0010, 0,0003] | 0,6693 | -0,0004 [-0,0009, 0,0002] | 1,04 |
| M6 | HistGradientBoosting | 1,0486 | 0,0036 [0,0022, 0,0049] | 0,6722 | 0,0025 [0,0015, 0,0035] | 1,06 |
| M7 | Poisson-målmodell | 1,0449 | -0,0001 [-0,0011, 0,0008] | 0,6699 | 0,0002 [-0,0005, 0,0008] | 1,20 |

✓ = signifikant bedre enn M1 (hele intervallet under null).

## A7, modellen i bruk

Målrating, skuddandel og back-to-back. Vinner inkl. OT: log loss 0,6655, Δ mot M1 -0,0042 [-0,0060, -0,0025], bedre i 11 av 11 sesonger, 8049 riktige av 13524. Ordinær tid: 1,0404. Tallene er frosset fra `model_research_2026-12.md` (K og c valgt på nytt for hver sesong); CI har ikke lagtallene A7 trenger. Intervallene der er på spilledøgn, i tabellen over på kamper.

## Per sesong, vinner inkl. OT (log loss)

| Sesong | n | M0 | M1 | M2 | M3 | M4 | M6 | M7 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 2015/16 | 1230 | 0,6923 | 0,6819 | 0,6818 | 0,6827 | 0,6829 | 0,6839 | 0,6825 |
| 2016/17 | 1230 | 0,6864 | 0,6736 | 0,6734 | 0,6720 | 0,6719 | 0,6762 | 0,6730 |
| 2017/18 | 1271 | 0,6855 | 0,6704 | 0,6702 | 0,6700 | 0,6696 | 0,6747 | 0,6707 |
| 2018/19 | 1271 | 0,6908 | 0,6763 | 0,6760 | 0,6765 | 0,6776 | 0,6780 | 0,6780 |
| 2019/20 | 1094 | 0,6917 | 0,6809 | 0,6804 | 0,6805 | 0,6804 | 0,6821 | 0,6799 |
| 2020/21 (uten publikum) | 868 | 0,6913 | 0,6594 | 0,6597 | 0,6581 | 0,6584 | 0,6623 | 0,6609 |
| 2021/22 | 1312 | 0,6907 | 0,6499 | 0,6500 | 0,6486 | 0,6494 | 0,6570 | 0,6523 |
| 2022/23 | 1312 | 0,6931 | 0,6593 | 0,6595 | 0,6588 | 0,6592 | 0,6630 | 0,6605 |
| 2023/24 | 1312 | 0,6898 | 0,6592 | 0,6592 | 0,6594 | 0,6588 | 0,6611 | 0,6590 |
| 2024/25 | 1312 | 0,6859 | 0,6650 | 0,6647 | 0,6644 | 0,6639 | 0,6650 | 0,6636 |
| 2025/26 | 1312 | 0,6933 | 0,6904 | 0,6903 | 0,6900 | 0,6900 | 0,6905 | 0,6880 |

## Tidlig i sesongen (vinner inkl. OT, minst antall kamper spilt av de to lagene)

| Kamper spilt | n | M0 | M1 | Beste kandidat |
| --- | ---: | ---: | ---: | ---: |
| 0–4 | 926 | 0,6864 | 0,6696 | 0,6691 (M3) |
| 5–9 | 889 | 0,6892 | 0,6747 | 0,6728 (M3) |
| 10–19 | 1732 | 0,6917 | 0,6818 | 0,6826 (M3) |
| 20–99 | 9977 | 0,6901 | 0,6672 | 0,6666 (M3) |

## Elo-tuning (validering 2010/11–2014/15, log loss ordinær tid)

| | K | Hjemmefordel | Regresjon | OT-score | MoV | LL |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 6 | 35 | 0.85 | 0.75 | 1 | 1,0596 |
| 2 | 6 | 50 | 0.85 | 0.75 | 1 | 1,0596 |
| 3 | 6 | 65 | 0.85 | 0.75 | 1 | 1,0596 |
| 4 | 4 | 35 | 0.7 | 0.75 | 1 | 1,0596 |
| 5 | 6 | 35 | 0.7 | 0.75 | 1 | 1,0596 |
| prod | 6 | 50 | 0.7 | 0.6 | 0 | 1,0603 |

## Konklusjon

**M3 slår M1 signifikant på vinner inkl. OT** (Δ -0,0005 per kamp, bedre i 8 av 11 sesonger). Forbedringer i log loss på 0,00x-nivå er reelle, men små mot NTs margin (~7 % på vinner inkl. OT): de flytter sjelden et spill over terskelen. Modellen alene blir derfor ikke en spillstrategi; den brukes som tilleggsinformasjon i skyggestrategien.

## Tidligere kjøring med MoneyPuck (2. desember 2026, gjøres ikke lenger)

Samme kamper og samme oppsett, med 5 mot 5-xG, skudd og keeperdata fra [MoneyPuck.com](https://moneypuck.com) (fri for ikke-kommersiell bruk, med kreditering). Vinner inkl. OT, Δ mot M1:

| | Modell | Log loss | Δ mot M1 | Bedre i |
| --- | --- | ---: | --- | ---: |
| M5 | M4 + MoneyPuck | 0,6661 | -0,0036 [-0,0050, -0,0021] | 11 av 11 |
| M6 | HistGradientBoosting på M5 | 0,6695 | -0,0002 [-0,0018, 0,0013] | 6 av 11 |
| M7 | Poisson-målmodell på M5 | 0,6664 | -0,0033 [-0,0046, -0,0021] | 11 av 11 |

M6 og M7 i tabellen øverst er uten MoneyPuck og kan ikke sammenlignes med disse.

_Kjøretid 172 s._
