# Blålinja — bindende beslutninger for alle byggeagenter

> **Desember 2026: nytt uttrykk og tre sider.** Utseendet følger ikke lenger
> handoffen i `docs/design_handoff_blalinja_frontend/`. Punkt 2, 3 og 6 og
> avsnittene merket *Utgått* under er erstattet av dette:
>
> - **Målgruppe:** folk som skal se hva modellen kan. Forsiden er kveldens
>   prognoser; porteføljen er en visning i Resultater.
> - **Sider:** `/`, `/resultater`, `/modellen`, pluss `/kamp?id=` fra en kamp.
>   Gamle adresser videresendes i nettleseren (`components/ui/Videresend.tsx`).
> - **Treff** = laget modellen trodde mest på, vant inkludert overtid. Modellen
>   vises aldri uten Norsk Tipping på de samme kampene, og backtest merkes som
>   backtest. Tallene kommer fra `accuracy.json`.
> - **Prognoser** vises for alle grunnseriekamper, også uten odds. Prognosen er den
>   fra siste kjøring før kampstart (`NHL/data/predictions.csv`) og etterfylles ikke.
> - **Samme kamper** betyr kampene der Norsk Tipping har en favoritt. Lik odds på
>   lagene er ikke et valg.
> - **Fjernet:** EV-slideren, innsatssimulatoren, kurvelabben, skygge- og
>   markedsskjermen. `lib/analysis.ts` og fasittesten står, fordi den daglige
>   jobben bruker dem.
> - **Uttrykk:** én bred, lett skrift (Mona Sans), lys flate, ett mørkt felt, blått
>   bare for modellen. Fylt prikk = traff, tom ring = bom; ingen rødfarge. Alle
>   farger står i `app/globals.css`. Ingen NHL-logoer.
> - **Modellen:** toppen er regnestykket bak en av kveldens prognoser (`steps` i
>   `predictions.json`, bare når det gir prosenten i loggen). Lista under viser hva
>   som er i bruk og hva som er testet, fra `candidates` i `backtest.json`. Bare
>   tester som står i `docs/model_eval.md` er med.
> - **Footeren:** angrepssonen i riktige NHL-mål, teknikken på den andre siden.
> - **Bevegelse:** rullingen bestemmer når en overgang skjer, men den spilles
>   ferdig. Ingen mellomtilstand å stoppe i. Prikkene og linja er samme strøm: de
>   går inn i toppen av linja og ut av enden, og samme vei tilbake. Under 700 px og
>   med redusert bevegelse står alt stille.

Les dette FØRST. Det overstyrer alt annet ved konflikt, bortsett fra der det
eksplisitt peker videre til handoffen.

## Kilder

| Kilde | Rolle |
| --- | --- |
| `docs/design_handoff_blalinja_frontend/README.md` | Designfasit: tokens, typografi, layout, skjermspesifikasjoner. Autoritativ på **utseende**. |
| `docs/design_handoff_blalinja_frontend/NHL Modell.dc.html` | Fungerende prototype. Les for eksakte verdier og SVG-geometri. **Ikke kopier koden** — den er i et proprietært komponentformat. |
| `docs/design_handoff_blalinja_frontend/screenshots/*.png` | Rendret fasit per skjerm. |
| [GitHub issue #7](https://github.com/egeiran/NHL-ML-Prediction-Model/issues/7) | Autoritativ på **kalibrering, EV/odds-bøtter, innsatssimulator og matematikk**. |
| `docs/blalinja/stake_truth.json` | Fasit-tall dumpet fra `NHL/analyze_stake_sizing.py`. Frontend MÅ reprodusere disse. Nøkkel `all` = hele historikken, `no_draw` = uten OT/SO. Regenereres automatisk av `Daily Bet Update` rett etter `bet_tracker.py`, så den følger `bet_history.csv` — les antall og tall derfra, ikke herfra. |
| `PROBLEMS.md` | Åpne modellfunn som vises på Modell-skjermen. |

## Beslutninger tatt med eier

1. **Ingen database, ingen hostet API.** Next.js `output: 'export'`, statisk på
   Vercel. All data leses fra `public/data/*.json` med `fetch`. Ingen route
   handlers, ingen server actions, ingen `fs` i komponenter.
2. *Utgått.* **Full erstatning.** Dagens `app/page.tsx` og alt i `components/` slettes.
   Ingen bakoverkompatibilitet, ingen `/gammel`-rute.
3. *Utgått.* **Sju ekte ruter:** `/`, `/verdi`, `/kamp`, `/historikk`, `/elo`, `/modell`,
   `/skygge`. Ikke lokal state for navigasjon.
4. **Kvantilbøtter, ikke faste bøtter**, i all kalibrering. Issue #7 vinner over
   handoffens `bins = [[.25,.32], ...]`. Begrunnelse: utvalget er skjevt, faste
   bøtter gir n=4 i enkelte bøtter.
5. **Utah/ARI aliases i eksport-steget**, ikke i frontend. `public/data/elo.json`
   skrives med visningsforkortelser (UTA). Frontend skal IKKE ha aliaslogikk.

   *Endret etter avklaring med eier:* Elo-skjermen hadde opprinnelig et
   forklaringsnotat om Utah-vinduet, og Skyggeloggen et eget panel. Begge er
   tatt ut. Feilen er rettet i `live/live_feature_builder.py`, låst av
   `test_site_export.py::utah_alias_form`, lå i formberegningen og ikke i Elo,
   og berørte aldri ratingene i tabellen — så notatene forklarte noe skjermene
   ikke viser. Post-mortemen står i `PROBLEMS.md`, som er stedet for den slags.
   Frontend skal ikke ha noe Utah-spesifikt igjen utover lagnavnet i
   `lib/teams.ts`.
6. *Slideren er utgått; Python er fortsatt sannheten.* **EV-terskel**: Python er sannheten (`NHL_VALUE_MIN`, default `0.15`).
   Eksporteres til `meta.json` som `value_min`. Frontend bruker den som
   *default* for brukerinnstillingen, som er en slider 5–45 %, steg 1,
   persistert i `localStorage`. Når brukerens verdi avviker fra pipelinens skal
   UI si fra at siten da viser noe annet enn `bet_history.csv`.

   **Slideren står bare på /verdi.** Verdien er fortsatt delt og persistert, så
   den styrer taggingen på Oversikt og Kampanalyse også — de to skjermene viser
   den med `<EvTerskelNotis>` i kickeren, med samme avviksnotis og
   Tilbakestill-knapp. Tre kontroller for én verdi var støy; kravet over er at
   avviket er synlig, ikke at det er justerbart overalt.

   **OT/SO har sin egen, høyere terskel** (`NHL_DRAW_VALUE_MIN`, default `0.30`,
   eksportert som `draw_value_min`) fordi NT holder OT/SO-oddsen fast rundt
   3,90 — se `evTerskelFor()` i `lib/spill.ts`. Den er en pipelineregel, ikke et
   brukervalg: slideren kan skjerpe den, aldri slakke.
7. **Én PR, logiske commits** i handoffens anbefalte rekkefølge.

## Tekniske rammer — ufravikelige

- **Ingen nye npm-avhengigheter.** Ikke recharts, ikke d3, ikke framer-motion,
  ikke clsx, ikke date-fns. Alle grafer er håndskrevet inline SVG.
  `lucide-react` skal FJERNES fra `package.json` — designet har ingen ikoner.
- **Tailwind v4 er allerede satt opp** (`@import "tailwindcss"` i globals.css,
  ingen tailwind.config-fil). Designet er hårfin-linje- og typografidrevet;
  bruk **CSS Modules** (`Foo.module.css`) for alt som blir stygt som
  utility-suppe. Det er eksplisitt tillatt av handoffen. Tokens ligger som CSS
  custom properties i `globals.css`.
- *Utgått.* **Fonter via `next/font/google`**, selvhostet: Instrument Serif (400, 400
  italic), IBM Plex Sans (400, 500, 600), IBM Plex Mono (400, 500). Ikke
  `<link>` til Google Fonts.
- **TypeScript strict.** Ingen `any`, ingen `@ts-ignore`, ingen
  `eslint-disable` uten begrunnelse i kommentar.
- **`npm run lint` og `npm run build` må passere.** Verifiser før du melder
  ferdig.
- *Utgått.* **Ingen `border-radius`. Ingen `box-shadow`** (unntatt `inset 0 -2px 0` som
  nav-understrek). Alle hjørner er 0.
- *Utgått (fargen er `--bla`, 3px).* **`:focus-visible { outline: 2px solid #0E4B47; outline-offset: 2px }`** på
  alt interaktivt. Aldri nettleserens default fjernet uten erstatning.
- Minimum tap-target 44px på mobil.

## Utgått: filsoneiering — IKKE rør filer utenfor din sone

Flere agenter jobber samtidig. Å skrive i en annen agents fil ødelegger arbeidet
deres. Hvis du trenger en endring i en delt fil: **ikke gjør den** — rapporter
den i sluttrapporten din, så tar orkestratoren den.

Delte filer (kun grunnmur-agenten eier disse):
`app/layout.tsx`, `app/globals.css`, `app/tokens.css`, `lib/format.ts`,
`lib/data.ts`, `lib/config.ts`, `types/index.ts`, `components/shell/*`,
`components/chart/*`, `next.config.ts`, `package.json`

## Tallformatering — nb-NO, sentralt i `lib/format.ts`

- `Intl.NumberFormat('nb-NO')` overalt. Mellomrom som tusenskille, komma som
  desimalskille.
- **Negative tall bruker ekte minustegn U+2212 (−), aldri bindestrek.**
  `Intl` gir allerede U+2212 for `nb-NO`; ikke bygg tall med strengkonkatenering
  som innfører `-`.
- Fortegnsatte verdier alltid eksplisitt fortegnet: `+35 kr`, `−575 kr`,
  `+21,8 %`.
- Mellomrom foran `%`: `33,7 %`.
- Penger får ` kr` som suffiks i brødtekst; i tabellkolonner ligger enheten i
  kolonneoverskriften.
- *Utgått.* **Hvert eneste tall settes i IBM Plex Mono.** Unntak: bevisste
  display-figurer i Instrument Serif (hero-total, EV på spillkort, de tre
  kalibreringstallene, sannsynlighetene i Kampanalyse, Skyggelogg-tallene).

## Utledede formler — implementer ordrett

```
implied_prob      = 1 / odds
EV                = model_prob * odds - 1          // IKKE model_prob - implied_prob
is_value          = EV >= evTerskel                // evTerskel lagres som brøk
roi               = profit / total_staked

// portfolio.timeseries[].value er KUMULATIV NETTOGEVINST, ikke saldo
daily_pnl[i]      = value[i] - value[i-1]          // value[-1] behandles som 0
window_net        = value[siste] - value[indeks før vindusstart]
cumulative_staked = løpende sum av timeseries[].invested

expected_hits_model  = sum(bets[].model_prob)
expected_hits_market = sum(bets[].implied_prob)
actual_hits          = antall bets[].status == "won"
```

Referansetall å sjekke mot står i `docs/blalinja/stake_truth.json` og
`nhl-frontend/public/data/portfolio.json:summary`. Begge regenereres av den
daglige workflowen, så de følger `bet_history.csv` — en tabell her ville stått
og løyet fra første nye spill. `npm test` i `nhl-frontend` er den ekte sjekken.

De 20 sluttspillkampene er fjernet fra historikken: Elo oppdateres bare på
grunnserien, så modellen predikerte der på frosne ratings. Se `PROBLEMS.md`.

## Datatilstand du må håndtere

- `value-report.json` er **tom array** akkurat nå (sesongpause). Den ekte
  tomtilstanden er hovedtilstanden — bygg den godt, ikke som et ettertanke.
- `bet_shadow.csv` har **345 rader**: kampene vi ikke tok fordi de røk på
  EV-terskelen eller oddstaket. Skyggelogg-skjermen stiller dem mot porteføljen.
  Er `shadow.json` tom, skal skjermen si det — ikke vise et tomt panel som om
  det var et svar.
- `portfolio.json` har topp-nivå `{timeseries, summary, bets}`. Ingen
  `season`/`seasons`/`all_time` — ikke anta at de finnes.
- `matchups.json` har 992 nøkler `"HOME-AWAY"` og 32 lag med `last_5` + `stats`.
- `bets[]` har `created_at`/`updated_at` i tillegg til feltene i `BetEntry`.
- Alle spill har `stake = 100`. Derfor ingen innsatskolonne i Historikk.

## Utgått: undertrykkingsregler på Oversikt — ikke «forbedre» dem

Designet er bygget for å ikke smigre dataen. Dette er bevisst:

- Vis `+35 kr siden start` **kun** når `|profit| >= tallTerskel` (1000 kr).
- Vis ROI-figuren **kun** når `|roi * 100| >= roiTerskel` (5 %).
- **Skjul vindusnettoen når den er negativ.** Etiketten og kurven blir stående;
  det røde tallet gjør ikke. Formen bærer den dårlige nyheten.

`NEXT_PUBLIC_TALL_TERSKEL=1000`, `NEXT_PUBLIC_ROI_TERSKEL=5`.

## Tone

Norsk gjennomgående. Appen skal aldri føles mer triumferende enn dataen
forsvarer. Hvis en endring gjør den det, går den feil vei.
