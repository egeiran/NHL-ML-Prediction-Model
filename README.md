# NHL Prediction Model - Full Stack Setup

ML-modell for NHL-odds med FastAPI-backend og Next.js-frontend (value-board, portefølje og egendefinerte prediksjoner).

## 📊 Latest Value Bets
![Predictions](./docs/predictions.png)  
➡️ [View full markdown table](./docs/TODAY.md) (kun positive EV-bets)

## 📈 Portefølje over tid
![Portfolio](./docs/portfolio.png)

<!-- STATUS:START -->
### Sesong 2026-27

| Logg | Spill | Resultat | ROI |
| --- | ---: | ---: | ---: |
| Portefølje | 25 | -1830 kr | -73.2 % |
| Skygge (under EV-terskel / odds for høye) | 559 | -8881 kr | -15.9 % |

Treffrate 12.0 % · 0 åpne spill · totalt siden start -1270 kr på 207 spill.
Sluttodds (CLV): snitt +2.4 % på 3 spill – positivt betyr at vi fikk bedre odds enn markedet endte på.
<!-- STATUS:END -->

## 📊 Daglig resultat (siste 5 dager)
![Daglig resultat](./docs/daily_profit.png)

## ♟️ Elo-ratings (nåværende)
![Elo-ratings](./docs/elo.png)
➡️ Lagres i `NHL/models/elo_ratings.json` og oppdateres daglig fra faktiske resultater via NHL-APIet (`update_elo_ratings.py`).

## 🚀 Komme i gang

### 1. Backend (FastAPI)
- Krav: Python 3.11 eller 3.12 anbefales (scikit-learn har ikke stabile wheels for 3.14).
- ```bash
  cd NHL
  python3.11 -m venv .venv && source .venv/bin/activate
  pip install -r requirements-api.txt
  python api.py
  ```
- Modellene ligger i repoet (`models/a7_model.json`, `models/m1_model.json`). Ingenting må trenes.
- Start API-serveren: `python api.py` (kjører på `http://localhost:8000`, docs på `/docs`).
- CORS: alle localhost-porter er tillatt, men sett `FRONTEND_ORIGINS` hvis frontend kjører på et annet domene/host.

### 2. Frontend (Next.js 15)
- Krav: Node 20+.
- ```bash
  cd nhl-frontend
  npm install
  # pek mot API-et om det ikke kjører lokalt:
  export NEXT_PUBLIC_API_BASE=http://localhost:8000
  npm run dev
  ```
- Frontend kjører på `http://localhost:3000`. For prod (statisk eksport): `npm run build` legger sida i `nhl-frontend/out/`.
- Frontend har to datakilder:
  - **API-modus** (`NEXT_PUBLIC_API_BASE` satt): alt hentes live fra FastAPI-et.
  - **Statisk modus** (`NEXT_PUBLIC_API_BASE` tom): alt leses fra ferdiggenerert JSON i
    `nhl-frontend/public/data/`. Dette er modusen som brukes i prod på Vercel.
    Sett `NEXT_PUBLIC_API_BASE=` (tom) i dev for å teste den lokalt.

## ▲ Hosting på Vercel
Frontend deployes som en helt statisk side – ingen backend, ingen serverless-funksjoner.
All modellkjøring skjer i den daglige GitHub Actions-workflowen, som committer ferdig
beregnet JSON til `nhl-frontend/public/data/`. Vercel bygger på nytt for hver commit.

1. Importer repoet i Vercel og sett **Root Directory** = `nhl-frontend`.
   Framework (Next.js), build-kommando og output detekteres automatisk.
2. Ingen miljøvariabler er nødvendige. La `NEXT_PUBLIC_API_BASE` være usatt –
   da bruker sida de statiske JSON-filene.
3. Kjør `Daily Bet Update`-workflowen én gang manuelt (`workflow_dispatch`) hvis du vil
   fylle dataen umiddelbart; ellers oppdateres den 08:00 UTC hver dag.

Hva som følger med i statisk modus:

| Funksjon | Statisk | Kommentar |
| --- | --- | --- |
| Value board | ✅ | `value-report.json`, oppdateres daglig |
| Portefølje + graf | ✅ | `portfolio.json`, oppdateres daglig |
| Egendefinert matchup | ✅ | `matchups.json` – alle lagkombinasjoner er forhåndsberegnet |
| «Oppdater portefølje»-knappen | ❌ | Krever skriving til disk; knappen skjules automatisk |

Vil du heller ha live-API i prod, må FastAPI-et hostes et sted med skrivbart filsystem
(Fly.io, Render, Railway e.l.). Sett da `NEXT_PUBLIC_API_BASE` til backend-URLen i Vercel
og `FRONTEND_ORIGINS` til Vercel-domenet i backend.

## 🗂️ Statisk dataeksport
`NHL/export_site_data.py` genererer alt frontend trenger:

```bash
cd NHL
python export_site_data.py    # skriver til ../nhl-frontend/public/data/
```

| Fil | Innhold |
| --- | --- |
| `teams.json` | Lagene som kan velges (kun lag med ferske data) |
| `value-report.json` | Samme payload som `GET /value-report` |
| `portfolio.json` | Samme payload som `GET /portfolio` (nyeste sesong med spill) |
| `portfolio-all.json` | Samme payload for alle sesonger (`GET /portfolio?all_seasons=true`). Brukes av analysen i `lib/analysis.ts` og `stake_truth.json` |
| `predictions.json` | Prognoseloggen for sesongen (`data/predictions.csv`): modellens lag, Norsk Tippings lag og vinneren per kamp, hvem som regnet prognosen, M1s tall ved siden av, kommende kamper med regnestykke, ratingene bak A7 og når det spilles neste gang |
| `accuracy.json` | Treffsikkerhet på vinner inkl. overtid: modellen, Norsk Tipping og hjemmelaget på de samme kampene, modellbyttene og tallene per modell |
| `backtest.json` | Treffprosent og kalibrering i backtest, for A7 og M1, og hva som er prøvd. Skrives av `evaluate_models.py --site-json` i den månedlige `model-candidates.yml`, ikke av eksporten |
| `matchups.json` | Forhåndsberegnet prediksjon for alle lagkombinasjoner (`prob_ml_home` = hjemmelaget vinner inkl. overtid) + siste 5 kamper pr. lag |
| `elo.json` | Elo-ratings for de aktive lagene (visningsforkortelser) + parametere og datagrunnlag |
| `shadow.json` | Skyggeloggen – kampene som røk på EV-terskelen eller oddstaket |
| `strategy-ml.json` | Skyggestrategien på vinner inkl. OT (`data/strategy_ml.csv`), sammendrag, siste kjøring og tavla (`board`: NT mot Pinnacle de neste 48 timene) |
| `meta.json` | Når dataen ble generert, hvilke seksjoner som feilet, og tersklene pipelinen kjørte med |

- Miljøvariabler: `NHL_EXPORT_DAYS` (dager frem, default 3) og `NHL_EXPORT_DIR` (annen output-mappe).
- Hver seksjon skrives uavhengig: feiler f.eks. NHL-APIet, beholdes forrige versjon av den
  fila og resten oppdateres som normalt.
- Er NHL-APIet delvis nede, skrives ikke halve laglister eller halve oddsrapporter:
  eksporten krever data for minst 24 lag og minst halvparten av kampene, ellers beholdes
  forrige fil. Seksjoner som ble hoppet over listes i `meta.json`.
- Logikken deles med API-et via `NHL/report_service.py`, så JSON-filene og endepunktene
  gir identiske payloads.
- `python test_site_export.py` kjører en offline-test av rapportlogikken og eksporten
  (stubber nettverk og modell). `python test_a7.py` tester ratingene bak A7,
  oppdateringen og hentingen, `python test_helsesjekk.py` helsesjekken.
- `python test_predictions.py` tester prognoseloggen, treffsikkerheten og omkjøringen
  når oddsen manglet.
- `cd nhl-frontend && npm test` sjekker blant annet at `lib/analysis.ts` gir nøyaktig
  de samme tallene som fasiten i `docs/blalinja/stake_truth.json`, og at radene i
  `predictions.json` gir tallene i `accuracy.json`. Testene kjører i `frontend-tests.yml` og i den daglige jobben etter eksporten.

## 📋 API Endpoints
- `GET /` – API info.
- `GET /teams` – Liste over lag med id/abbreviation.
- `POST /predict` – Prediksjon + siste 5 kamper og stats.
  ```json
  { "home_team": "BOS", "away_team": "MTL" }
  ```
- `GET /value-report?days=3` – Modellodds vs. Norsk Tipping-odds (0–10 dager frem). Alias: `/value_report`.
- `GET /portfolio` – Tidsserie + sammendrag + bet-liste fra `data/bet_history.csv`.
  Uten parametre vises nyeste sesong som har spill. `?season=2025-26` velger en
  bestemt sesong, `?all_seasons=true` gir hele historikken samlet.
- `POST /portfolio/update` – Avregner ferdige kamper og legger til nye value-bets. Body-felter: `days_ahead`, `stake_per_bet`, `min_value`, `draw_min_value`, `max_odds`, `value_games` (prefetch fra frontend).

## 🎨 Frontend
Frontenden («Blålinja») er en statisk Next.js-app med tre sider og en kampanalyse.
Detaljene står i `nhl-frontend/README.md`; kort fortalt:

| Rute | Viser |
| --- | --- |
| `/` | Kveldens prognoser, og hvor mange vinnere modellen, Norsk Tipping og hjemmelaget har truffet |
| `/resultater` | Alle prognoser med modellens lag, vinneren og traff/bom. `?visning=portefolje` viser spillene |
| `/modellen` | Kalibrering i backtest, hva modellen bruker, Elo-linja med fri kampanalyse, og uenighetene med Norsk Tipping |
| `/kamp?id=…` | Kampanalysen for én av kveldens kamper, åpnes fra forsiden |

De gamle adressene (`/verdi`, `/historikk`, `/elo`, `/modell`, `/skygge`, `/marked`)
videresendes.

- Et treff er at laget modellen trodde mest på, vant kampen inkludert overtid.
  Modellen vises alltid sammen med Norsk Tipping på de samme kampene.
- Sannsynlighetene regnes i Python. Frontend skal ikke ha modellkonstanter.
- API-base kan settes via `NEXT_PUBLIC_API_BASE` (default: `http://localhost:8000` i dev). Uten verdi kjører frontend i statisk modus mot `public/data/`.

## 🧠 Backend
- FastAPI med CORS for frontend og caching av modell/lag-mapping.
- Live data: henter NHL-kamper og odds fra Norsk Tipping, samt kampdata fra NHL API.
- Bet-tracker som lagrer til `NHL/data/bet_history.csv` og beregner tidsserie + ROI til frontend.
- Modellen A7 er frosset i `models/a7_model.json`, med M1 ved siden av, se under.

## 🎯 Modellen
A7: multinomisk logistisk regresjon som gir sannsynlighet for hjemmeseier, OT/SO og
borteseier etter ordinær tid. Fire features:

| Feature | Hva |
| --- | --- |
| `ne_diff` | Forskjell i målrating, i mål per kamp. Målforskjell justert for motstander, uten mål i tomt mål, 3 mot 3 og straffekonkurranse |
| `evs_diff` | Forskjell i skuddrating. Andelen skudd på mål når lagene er like mange på isen, justert for motstander |
| `home_b2b` / `away_b2b` | Laget spilte grunnseriekamp dagen før (lokal dato) |

- **Ratingene** (`utils/a7.py`, `models/a7_ratings.json`): r ← r + K · (observert −
  (r_hjemme − r_borte + hjemmesnitt)), med K 0,011 for mål og 0,12 for skudd.
  Kampene i samme døgn ser ikke hverandre. Før lagets første kamp i en ny sesong
  ganges ratingen med 0,65 (mål) og 0,50 (skudd). Sluttspillet teller i ratingene,
  men modellen er trent på grunnserien.
- **Daglig oppdatering:** `update_a7_ratings.py` henter kampprogrammet, og målene
  og keeperne for hver kamp (`play-by-play`, `boxscore`) fra NHL, for den siste uka,
  lenger når fila er gammel, og spiller kampene av på nytt fra et bilde av ratingene
  fra før vinduet. Da er den idempotent, og rettelser hos NHL kommer med. Alt
  kontrolleres mot resultatene. Stemmer noe ikke, skrives ingenting, dagsjobben går
  videre på forrige fil og blir rød. Er ratingene mer enn tre dager bak kampene,
  står det i `predictions.json` (`ratings.stale`). Tall per kamp lagres ikke.
- **Enkeltkamper** som ikke er ferdige eller ikke ført, venter i seks dager mens de
  andre går videre (`ratings.waiting`). Så utelates de med en advarsel
  (`ratings.left_out`), hvis andre kamper samme dag eller senere er ført. Mer enn tre
  slike på to uker er ikke enkeltkamper, og da stopper den. Alt annet som gjelder én
  kamp, ryddes for hånd: `python update_a7_ratings.py --hopp-over <kamp-id>`, og commit.
- **Koeffisienter, skalering og q** (hvem som vinner overtid) er frosset i
  `models/a7_model.json` og lastes av `utils/frozen_model.py`. Ingenting trenes i CI.
- **M1** (Elo-differanse og back-to-back), modellen fra 18. oktober 2026 til A7 tok
  over, er frosset i `models/m1_model.json`. Den regnes ved siden av i
  prognoseloggen (`p_*_m1`), men styrer ingenting. Elo oppdateres daglig som før.
- **Resultat:** mot M1 på 13 524 kamper (2015/16–2025/26) −0,0042 i log loss på
  vinner inkl. OT, bedre i 11 av 11 sesonger, 8 049 riktige mot 7 912. Hvordan A7 ble
  valgt, og hva som ikke hjalp, står i `docs/model_research_2026-12.md`.
- **Kalibrering:** sannsynlighetene treffer faktisk frekvens per utfall uten
  justering, så draw-multiplikatoren står på 1,0 (`NHL_DRAW_PROB_MULT`).

### Årlig trening
Etter sluttspillet, for hånd. Rådata fra NHL skal ikke inn i repoet, så de ligger i
en egen mappe. Hev `SEASONS` og `LAST_DAY` i `research_fetch.py` først; den henter
bare det som mangler.

```bash
cd NHL
export NHL_RESEARCH_DATA=~/.cache/nhl-modell
python research_fetch.py maal keeper            # lagtall per kamp
python train_a7.py --lag-games                  # kamphistorikken (game.csv + NHL-APIet)
python train_a7.py                              # a7_model.json + a7_ratings.json
NHL_TRAIN_GAMES=$NHL_RESEARCH_DATA/games.pkl python train_model.py   # m1_model.json
python research_run.py --lagre $NHL_RESEARCH_DATA/pred.pkl
python train_a7.py --backtest $NHL_RESEARCH_DATA/pred.pkl            # a7_backtest.json
```

Modellene trenes på komplette sesonger, ratingene går til siste kamp i dataene.
Mangler det lagtall for en kamp, stopper treningen. `train_model.py` på et utsnitt
(`NHL_TRAIN_SKIP_API`, `NHL_TRAIN_UNTIL_SEASON`) lagrer ingenting uten `NHL_TRAIN_OUT`.
K og c står fast. Velges de på nytt, må `utils/a7.py`, modellen og ratingene byttes
sammen; `a7.load_state` nekter en fil laget med andre tall.

## 📈 Markedsdata og skyggestrategi (vinner inkl. OT)
Modellen er omtrent på nivå med Norsk Tipping-markedet, ikke bedre
(`docs/market_analysis.md`). På HUB (1X2) tar NT ~12 % margin, på
«Vinner (inkludert overtid/straffer)» ~7 %. Derfor logges nå alle relevante
NT-markeder, og en egen skyggestrategi spiller vinner inkl. OT når NT-oddsen er
bedre enn Pinnacles margin-frie pris. Dagens portefølje (HUB) går uendret.

- **`market_shadow.py --job daily|closing`** kjøres av den daglige jobben og av
  `closing-odds.yml`. Logger HUB, vinner inkl. OT, «Blir det overtid?»,
  «Uavgjort tilbakebetales», over/under og handikap (daglig også lagtotaler og
  korrekt resultat) til `data/odds/nt_YYYY-MM.jsonl`, Pinnacle/Betfair til
  `sharp_YYYY-MM.jsonl` og én rad per kjøring i `runs.csv`.
- **Pinnacle-odds** hentes fra [The Odds API](https://the-odds-api.com)
  (gratisnivå, ~180 av 500 kreditter i måneden). Krever repo-secreten
  `ODDS_API_KEY` (Settings → Secrets and variables → Actions, eller
  `gh secret set ODDS_API_KEY`). Uten nøkkel logges NT-markedene likevel, og
  strategien fører kampene som «Ingen Pinnacle-pris». Nøkkelen skrubbes fra alt
  som skrives til loggene.
- **Strategien `ml-sharp-v1`** (`strategy_ml.py`, logg i `data/strategy_ml.csv`):
  én låst rad per kamp ved første daglige kjøring der kampen starter innen 24
  timer. Spill når EV mot Pinnacles margin-frie pris (power-devig) er over 3 % og
  oddsen under 4,0 (`NHL_ML_EV_MIN`, `NHL_ML_MAX_ODDS`). Hovedmålet er CLV mot
  Pinnacle ved kampstart. **Strategien får ekte innsats først ved positiv CLV
  over minst 150 spill, med nedre grense i et 90 %-intervall over null.**
- **`analyze_market.py`** (kun stdlib) skriver `docs/market_analysis.md` ukentlig
  (`market-analysis.yml`): modell mot marked, margin per NT-marked, NT mot
  Pinnacle, og om den daglige kjøringen bør flyttes (krever ≥ 300 kamper og et
  intervall som utelukker null).
- `python test_market.py` dekker markedsloggen og strategien offline.

## 🧪 Modellkandidater
`evaluate_models.py` sammenligner kandidater mot M1 walk-forward per sesong (test
2015/16–2025/26, Elo tunet på 2010–2014). Resultatet står i `docs/model_eval.md` og
`backtest.json`, og oppdateres månedlig (`model-candidates.yml`). Tunet Elo og
hvile/reise gir nesten ingenting, og gradient boosting er dårligere.

A7 trenger lagtall per kamp fra 2010, og de finnes ikke i CI. Tallene for A7, og for
det som er prøvd oppå den, er frosset i `models/a7_backtest.json` og endres bare ved
den årlige treningen. Jobben legger dem sammen med ferske tall for M1.

MoneyPuck er ikke med lenger. Tallene fra den siste kjøringen med den står nederst i
`docs/model_eval.md`, merket som historikk og kreditert.

## 🩺 Helsesjekk
`helsesjekk.yml` kjører `helsesjekk.py` to ganger i døgnet, utenom dagsjobben: en
jobb som ikke går, kan ikke si fra selv. Den ser etter at dagsjobben gikk bra og er
fersk (36 timer, GitHub starter jobber mange timer for sent), at prognoseloggen,
eksporten og ratingene er ferske, at hver grunnseriekamp det neste døgnet har en
prognose, at sannsynlighetene er innenfor det som har forekommet, at A7, M1 og Norsk
Tipping ikke er langt fra hverandre, og at sidene svarer med de samme dataene som på
main. Feil gir rød jobb og et sammendrag. Den har bare lesetilgang og endrer
ingenting.

## ♟️ Elo-ratingsystem
Elo-ratingsystemet (`utils/elo.py`) gir hvert lag en løpende styrkerating. Den er
M1s viktigste feature og har sin egen linje på `/modellen`. A7 bruker ikke Elo.

- **Kronologisk, lekkasjefritt:** hvert lags rating før en kamp bygger kun på
  tidligere kamper. Ratingene oppdateres kamp for kamp (zero-sum).
- **Hjemmebanefordel:** legges til i forventet score (`home_advantage`).
- **OT/SO som "myk" seier:** kamper avgjort i OT/SO svinger ratingen mindre enn
  ordinære seire (`ot_win_score`), siden de er nær myntkast.
- **Sesongregresjon:** ratingene trekkes mot snittet før lagets første kamp i
  ny sesong (`season_regression`). `elo_ratings.json` lagrer sesongen hvert lag
  sist spilte i (`last_season`), så live-prediksjonen regresserer på samme sted
  som treningen. Før dette sto sesongåpningene på fjorårets uregresserte tall.

Siste ratings lagres til `models/elo_ratings.json` (sporet i git) og brukes av M1.

**Ferske ratings:** `models/elo_ratings.json` seedes fra
`game.csv` (2000–2020), men holdes oppdatert ved at `python update_elo_ratings.py`
ruller ratingene framover med faktiske resultater fra NHL-APIet (samme API vi
bruker ellers). Det finnes ikke noe stabilt tredjeparts-API for vår Elo, så vi
vedlikeholder den selv. Den daglige workflowen kjører dette og committer den
ferske fila; `update-elo.yml` kan også kjøres på forespørsel. Live-API-et laster
fila på nytt automatisk når den endres. Nye franchiser (SEA) får cold-start på
base-rating; Utah arver Arizonas historikk via alias.

> Merk om alias: NHL-APIet bruker `UTA`, mens modellen bruker `ARI`. Kampdata
> og sesongprogram slås opp med visningsforkortelsen (den APIet bruker), mens
> Elo slås opp kanonisk. Uten dette skillet ble alle Utahs hjemmekamper i sin
> tid regnet som bortekamper. `test_site_export.py` låser oppførselen.

> Merk om formkamper: lagenes siste kamper (visningen «siste 5») hentes fra
> lagets sesongprogram, bare grunnserie, og ruller inn i forrige sesong når årets
> ikke har nok kamper. Tidligere ble de hentet fra scoreboardet uten filter på
> kamptype, så i sesongstarten besto formen nesten bare av preseason-kamper.
> Se PROBLEMS.md og `docs/repredict_2026-27.md`.

Kjør `python evaluate_elo.py` for en lekkasjefri sammenligning av basisrater,
den gamle Random Forest-en og logistisk regresjon på kronologisk splitt (log
loss, Brier, accuracy, kalibrering og gevinst tidlig i sesongen). Evalueringen
kjøres også automatisk i GitHub Actions (`.github/workflows/model-eval.yml`),
med resultatene i job-sammendraget. `python backtest_season.py` gjør en
walk-forward-test mot en hel sesong fra NHL-APIet (`season-backtest.yml`).

> Merk: kildedataen (`data/game.csv`) inneholdt eksakte duplikat-rader (samme
> `game_id`). Disse fjernes nå ved innlasting, noe som fjerner dobbelttelling i
> rolling-form og lekkasje ved tilfeldig splitt. Etter fiksen er tilfeldig og
> kronologisk test-splitt konsistente.

## 🛠️ Teknologi
- **Backend:** Python 3.11+, FastAPI, Pandas, scikit-learn, Requests.
- **Frontend:** Next.js 15 (App Router, TypeScript), React 19, Tailwind CSS v4, lucide-react.

## 📁 Prosjektstruktur
```
Prediction Model/
├── NHL/
│   ├── api.py                  # FastAPI API
│   ├── report_service.py       # Delt prediksjons-/rapportlogikk (API + eksport)
│   ├── export_site_data.py     # Genererer statisk JSON til frontend
│   ├── bet_tracker.py          # Value-bets + portefølje
│   ├── predict.py              # CLI-prediksjon fra lag-id
│   ├── predict_live.py         # CLI-prediksjon med live data
│   ├── predict_with_odds.py    # CLI med odds/value
│   ├── train_a7.py             # Trener A7, årlig og for hånd
│   ├── update_a7_ratings.py    # Ratingene bak A7, daglig
│   ├── train_model.py          # Trener M1 (Elo + back-to-back), årlig
│   ├── helsesjekk.py           # Ser etter dagsjobben, prognosene og sida
│   ├── evaluate_elo.py         # Lekkasjefri sammenligning av modellvarianter
│   ├── backtest_season.py      # Walk-forward mot en hel sesong
│   ├── repredict_season.py     # Re-prediksjon av sesongens loggede kamper
│   ├── record_closing_odds.py  # Sluttodds (CLV) for åpne spill
│   ├── market_shadow.py        # Logger alle NT-markeder + Pinnacle, kjører skyggestrategien
│   ├── strategy_ml.py          # Skyggestrategien på vinner inkl. OT (ml-sharp-v1)
│   ├── analyze_market.py       # Markedsdiagnose → docs/market_analysis.md
│   ├── evaluate_models.py      # Modellkandidater walk-forward → docs/model_eval.md
│   ├── requirements-api.txt
│   ├── data/
│   │   ├── bet_history.csv
│   │   ├── game.csv
│   │   └── team_info.csv
│   ├── live/                   # Live odds + formbygging
│   │   ├── form_engine.py
│   │   ├── live_feature_builder.py
│   │   ├── nhl_api.py
│   │   └── nt_odds.py
│   ├── models/
│   │   ├── a7_model.json       # A7, frosset
│   │   ├── a7_ratings.json     # Ratingene bak A7, oppdateres daglig
│   │   ├── a7_backtest.json    # Backtesten av A7, frosset
│   │   ├── m1_model.json       # M1, frosset
│   │   └── elo_ratings.json
│   └── utils/
│       ├── a7.py               # Ratingene bak A7
│       ├── frozen_model.py     # Laster A7 og M1
│       ├── data_loader.py
│       ├── elo.py              # Elo-ratingmotor
│       ├── game_history.py     # game.csv + NHL-API som én kamphistorikk
│       ├── feature_engineering.py
│       └── model_utils.py
└── nhl-frontend/
    ├── app/page.tsx
    ├── components/             # Value board, portefølje, matchup
    ├── lib/data.ts             # Datakilde: API eller statisk JSON
    ├── lib/format.ts
    ├── public/data/            # Generert JSON (committes av workflowen)
    ├── types/index.ts
    ├── package.json
    └── ...
```

## 🎯 Bruk
1. Start backend (`python api.py`) og frontend (`npm run dev`).
2. Åpne `http://localhost:3000`.
3. Se value boardet eller velg hjemmelag/bortelag og trykk "Prediker resultat".
4. Oppdater porteføljen fra UI (kun hvis API-et er tilgjengelig) for å hente siste bets.

## 🔁 Automatisk value-tracking
1. **Data lagres i** `NHL/data/bet_history.csv` (opprettes automatisk).
2. **Daglig oppdatering**:
   ```bash
   cd NHL
   python bet_tracker.py
   ```
   - Avregner ferdige kamper og oppdaterer profit.
   - Legger til value-bets med `odds < 4.00` og `value` over sin terskel:
     `0.15` for hjemme/borte, `0.30` for uavgjort (standard stake 100 kr).
3. **To logger, samme skjema og samme avregning**:
   - `data/bet_history.csv` – ekte spill, det som teller i porteføljen.
   - `data/bet_shadow.csv` – kampene vi lot ligge fordi de røk på EV-terskelen
     eller oddstaket, med notionell innsats.

   Begge avregnes med samme logikk, så «tjente vi penger?» og «ligger tersklene
   riktig plassert?» er spørsmål med tall bak. `data/bet_below_threshold.csv` er
   arkiv: den hadde samme rolle som skyggeloggen har nå, og radene derfra ligger
   inne i `bet_shadow.csv`. Fila leses ikke lenger av pipelinen.
4. **Sesong**: hver rad har en `season` (utledet av kampdatoen, skille 1. juli).
   Nøkkeltallene i toppen av denne READMEen viser nyeste sesong med spill, og
   oppdateres av den daglige jobben.
5. **Graf / frontend**: `GET /portfolio` for data (realisert resultat + åpen innsats – stake teller ikke som påfyll). `POST /portfolio/update` kan kalles fra cron/API om du vil trigge via HTTP.
6. **OT/SO-spill legges inn, men med egen terskel (`value > 0.30`).** Norsk
   Tipping holder OT/SO-oddsen fast rundt 3,90, mens hjemme- og borteoddsen
   beveger seg med markedet. Samme EV-terskel betyr derfor to ulike ting: på
   hjemme/borte er den et markedssignal, på uavgjort bare en test av hvor høyt
   modellen tør å gå. Med odds 3,90 krever `value > 0.15` at modellen sier
   p > 29,5 % mot en basisrate på ~22 %; `value > 0.30` krever p > 33,6 %, som
   er den styrken på påstanden som faktisk trengs. Juster med
   `NHL_DRAW_VALUE_MIN`, eller ta dem helt ut med `NHL_ALLOW_DRAW_BETS=0`.
   Hvert utfall vurderes mot sin egen terskel, så en uavgjort som ikke når opp
   hindrer ikke et fullgodt hjemmespill i samme kamp.
7. **Bare grunnserien spilles.** Modellen er trent på NHLs `gameType 2` alene, og
   Elo står stille i preseason og sluttspill. `bet_tracker`
   slår opp kamptypen mot NHL-APIet og hopper over alt annet enn grunnserie.
   Svarer ikke APIet, faller den tilbake på kalenderen: oktober–13. april
   spilles som normalt, resten av året ikke. `NHL_ALLOW_ALL_GAME_TYPES=1`
   skrur filteret av.
8. **Ikke de første kampene i sesongen.** Har et av lagene spilt færre enn
   `NHL_MIN_GAMES_PLAYED` (default 5) grunnseriekamper i sesongen, hoppes kampen
   over (og havner ikke i skyggeloggen). Elo står da på fjorårets tall, mens
   markedet har priset inn sommerens overganger; på kronologisk test slo
   modellen ikke engang basisratene før begge lagene hadde fem kamper. `0` skrur
   sperren av.
9. **Sluttodds (CLV).** `record_closing_odds.py` henter Norsk Tipping-oddsen for
   åpne spill og skyggespill som starter innen tre timer, og fører den i
   `close_odds_home/draw/away`. Workflowen `closing-odds.yml` kjører fire ganger
   i løpet av kvelden. Closing line value (oddsen vi fikk / sluttoddsen − 1) viser
   mye raskere enn ROI om modellen finner priser markedet senere retter seg etter,
   og vises i statuslinja øverst når det finnes data.
    Den samme workflowen fyller inn odds i prognoseloggen, og starter den daglige
    jobben på nytt (`odds_retry.py`, høyst to ganger per dag) når Norsk Tipping har
    lagt ut odds på en kamp som mangler i begge bet-loggene. En omkjøring tar bare
    kampene som mangler og starter før neste daglige kjøring; låste rader røres ikke,
    og skyggestrategien på vinner inkl. OT kjøres ikke. `bet-ledger`-køen holder én
    ventende kjøring, så ingenting startes når noe alt står der. Blir omkjøringen selv
    fortrengt, spør neste closing-kjøring igjen.
10. **Prognoselogg.** `predictions_log.py` fører én prognose per grunnseriekamp, også
    uten odds, og vinneren inkludert overtid i `data/predictions.csv`. Prognosen er den
    fra siste kjøring før kampstart: den regnes fra to døgn før og endres aldri etter
    start. Kampene kobles på NHLs kamp-id. Ligger kampen i en bet-logg, brukes
    sannsynlighetene derfra, hvis spillet er lagt inn av modellen som er i bruk.
    `model` sier hvem som regnet prognosen (tom på rader fra før A7: Random Forest
    før 18. oktober 2026, så M1), og `p_*_m1` er M1s tall ved siden av. Kamper uten prognose etterfylles ikke, men telles med i
    dekningen. Norsk Tippings lag er det med lavest odds; ved lik odds har de ikke
    noe lag, og kampen er ikke med i sammenligningen.
11. **Tilpasninger**: juster stake/value/odds i `bet_tracker.update_daily_bets` eller i body til `/portfolio/update`:
    ```json
    { "days_ahead": 1, "stake_per_bet": 100, "min_value": 0.15, "max_odds": 4.0 }
    ```
12. **GitHub Actions**: `.github/workflows/daily-bet-update.yml` kjører daglig, oppdaterer
    ratingene, eksporterer statisk site-data og committer ny
    `bet_history.csv` + `nhl-frontend/public/data/`. Den regenererer også
    `docs/blalinja/stake_truth.json` rett etter `bet_tracker.py` — fasiten
    `nhl-frontend/lib/analysis.test.mjs` måler seg mot er regnet fra
    `bet_history.csv`, så uten det steget ville den råtnet fra første nye spill.
    Aktiver Actions og sjekk at default branch er korrekt.

## 🐛 Feilsøking
- Backend: `pip install -r NHL/requirements-api.txt`, sjekk at serveren kjører på port 8000.
- Frontend: sett `NEXT_PUBLIC_API_BASE` hvis API ikke er lokalt, og restart med `npm run dev` ved behov. Sjekk nettverkstrafikk i devtools hvis noe feiler.
