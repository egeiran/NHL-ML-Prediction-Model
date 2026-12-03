# Blålinja — NHL-frontend (Next.js 15)

Statisk Next.js-app som viser kveldens NHL-prognoser og hvor ofte modellen treffer.
All data leses fra ferdiggenerert JSON i `public/data/`, som den daglige GitHub
Actions-workflowen i repo-rota committer. Se rotas `README.md` for modellen og
pipelinen.

## 📦 Kom i gang
Krav: Node 20+.
```bash
npm install
npm run dev
```
Appen kjører på `http://localhost:3000`.

## 🔌 Datakilde
`next.config.ts` står på `output: 'export'` — appen er statisk, uten server
actions, route handlers eller `fs` i komponenter. `lib/data.ts` henter
`public/data/*.json` klientside.

| Miljøvariabel | Virkning |
| --- | --- |
| `NEXT_PUBLIC_BASE_PATH` | Prefiks når siten mountes under en underkatalog. Leses av både `next.config.ts` og `lib/data.ts`. |

## 🖥️ Sidene
`components/skall/nav.ts` er eneste kilde for menyen.

| Rute | Viser |
| --- | --- |
| `/` | Kveldens prognoser og sesongens treff |
| `/resultater` | Alle prognosene, og porteføljen med `?visning=portefolje` |
| `/modellen` | Regnestykket bak kveldens prognoser, det som er i bruk og testet, kalibrering, Elo-linja med fri kampanalyse (`?hjemme=BOS&borte=TOR`), uenighetene med Norsk Tipping |
| `/kamp?id=` | Kampanalysen for én av kveldens kamper |

## 📂 Viktige filer
- `app/` – én mappe per rute; innholdet ligger i `components/`.
- `app/globals.css` – alle farger og skriftstørrelser.
- `components/kveld/overgang.ts` – prikkene fra maske til linje til rutenett, på én
  tidslinje. `lib/strom.ts` er regnestykket bak.
- `lib/prognoser.ts` – rene funksjoner over prognosene.
- `lib/data.ts`, `lib/use-data.ts` – datalasting.
- `lib/format.ts` – all tallformatering. Ingen komponent formaterer selv.
- `lib/analysis.ts` – kalibrering og innsatsregler. Brukes av fasittesten, ikke av sidene.
- `types/index.ts` – typene for JSON-filene.

## 🛠️ Scripts
- `npm run dev` – utviklingsserver.
- `npm run build` – statisk eksport til `out/`. Det er hele produksjonsbygget; det finnes ingen `npm start` for en `output: 'export'`-app.
- `npm run lint` – ESLint. `npm run typecheck` – `tsc --noEmit`.
- `npm test` – enhetstestene. `test:prognoser` tester reglene og at `predictions.json` og `accuracy.json` er enige. `test:analysis` måler `lib/analysis.ts` mot fasiten i `docs/blalinja/stake_truth.json`, som regenereres av den daglige workflowen.

## 🧰 Stack
Next.js 15 (App Router), React 19, TypeScript strict, Tailwind CSS v4 og CSS
Modules. Skrifta (Mona Sans) er selvhostet via `next/font/google`.
