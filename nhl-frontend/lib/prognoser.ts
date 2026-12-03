/**
 * Rene funksjoner over prognosene. Ingen React, ingen I/O, ingen klokke: `nå`
 * sendes inn. Testes av `lib/prognoser.test.mjs`.
 */

import type {
    EloRegnestykke,
    KampDag,
    Modell,
    Modellbytte,
    OppgjorData,
    Prognose,
    Regnestykke,
    Side,
    Spill,
} from '@/types';

const TIME = 3_600_000;

/** Så lenge etter start vises en kamp fortsatt som kveldens. */
const KAMPLENGDE = 4 * TIME;

/** Hele prosent for hjemme- og bortelaget. Summen er alltid 100. */
export function prosenter(p: Pick<Prognose, 'p_ml_home'>): { home: number; away: number } {
    const home = Math.round(p.p_ml_home * 100);
    return { home, away: 100 - home };
}

/** Forkortelsen og prosenten for laget modellen tror vinner. */
export function favoritt(p: Prognose): { lag: string; prosent: number } {
    const { home, away } = prosenter(p);
    return p.pick === 'home' ? { lag: p.home, prosent: home } : { lag: p.away, prosent: away };
}

export function lagPåSide(p: { home: string; away: string }, side: Side): string {
    return side === 'home' ? p.home : p.away;
}

/** Om modellens lag vant. Bare meningsfullt for ferdige kamper. */
export function traff(p: Prognose): boolean {
    return p.winner !== null && p.pick === p.winner;
}

/**
 * Kveldens kamper: første nordamerikanske dag med en kamp som ikke er over.
 * Sortert på starttid.
 */
export function kveldens(kommende: readonly Prognose[], nå: number): Prognose[] {
    const aktuelle = kommende.filter((p) => Date.parse(p.start_time) > nå - KAMPLENGDE);
    const dag = aktuelle.map((p) => p.date).sort()[0];
    return sorter(kommende.filter((p) => p.date === dag));
}

function sorter(kamper: readonly Prognose[]): Prognose[] {
    return kamper
        .slice()
        .sort((a, b) => a.start_time.localeCompare(b.start_time) || a.game_id.localeCompare(b.game_id));
}

export interface Kveld {
    /** Kampene med prognose. */
    kamper: Prognose[];
    /** Antall kamper i programmet den kvelden, også de uten prognose. */
    antall: number;
    /** Starten på kveldens første og siste kamp. `null` når ingen er kjent. */
    første: string | null;
    siste: string | null;
}

/**
 * Den neste kvelden med kamper. Programmet bestemmer hvilken kveld det er, så
 * en kveld uten ferdige prognoser ikke blir borte.
 */
export function nesteKveld(
    kommende: readonly Prognose[],
    program: readonly KampDag[],
    nå: number,
): Kveld {
    const medPrognose = kveldens(kommende, nå);
    const påDag = (dato: string) => sorter(kommende.filter((k) => k.date === dato));
    // En kveld som er i gang uten prognoser, får ingen. Da gjelder neste.
    const dag = program.find(
        (d) =>
            Date.parse(d.last) > nå - KAMPLENGDE &&
            (Date.parse(d.first) > nå || påDag(d.date).length > 0),
    );
    if (!dag || (medPrognose.length && medPrognose[0].date < dag.date)) {
        return {
            kamper: medPrognose,
            antall: medPrognose.length,
            første: medPrognose[0]?.start_time ?? null,
            siste: medPrognose[medPrognose.length - 1]?.start_time ?? null,
        };
    }
    const kamper = påDag(dag.date);
    return { kamper, antall: Math.max(dag.games, kamper.length), første: dag.first, siste: dag.last };
}

/** Om kvelden er så nær at prognosene burde være klare. */
export function erSnart(kveld: Kveld, nå: number): boolean {
    return kveld.første !== null && Date.parse(kveld.første) - nå < 24 * TIME;
}

/** Den daglige kjøringen kan bli over et døgn forsinket. Etter 36 timer sier sida fra. */
export function erForeldet(generert: string, nå: number): boolean {
    return nå - Date.parse(generert) > 36 * TIME;
}

/** Kampen modellen er sikrest på. Ved likhet vinner den som starter først. */
export function sikreste(kamper: readonly Prognose[]): Prognose | null {
    let beste: Prognose | null = null;
    for (const k of kamper) {
        if (!beste || Math.abs(k.p_ml_home - 0.5) > Math.abs(beste.p_ml_home - 0.5)) beste = k;
    }
    return beste;
}

/** Kampene fra siste dag med resultater. */
export function sisteKveld(rader: readonly Prognose[]): Prognose[] {
    const dag = rader.reduce((m, r) => (r.date > m ? r.date : m), '');
    return rader.filter((r) => r.date === dag);
}

/**
 * Kampene der modellen og Norsk Tipping kan sammenlignes: de der Norsk Tipping
 * har en favoritt. Uten odds, eller med lik odds på lagene, har de ikke det.
 */
export function sammenlignbare(rader: readonly Prognose[]): Prognose[] {
    return rader.filter((r) => r.nt_pick !== null);
}

export function uenige(rader: readonly Prognose[]): Prognose[] {
    return sammenlignbare(rader).filter((r) => r.pick !== r.nt_pick);
}

export type Filter = 'alle' | 'traff' | 'bom' | 'uenig';

export function filtrer(rader: readonly Prognose[], filter: Filter): Prognose[] {
    if (filter === 'traff') return rader.filter(traff);
    if (filter === 'bom') return rader.filter((r) => !traff(r));
    if (filter === 'uenig') return uenige(rader);
    return rader.slice();
}

/** Kampene til ett lag, i samme rekkefølge som inn. */
export function kampeneTil(rader: readonly Prognose[], lag: string): Prognose[] {
    return rader.filter((r) => r.home === lag || r.away === lag);
}

/* -------------------------------------------------------------------------- */
/* Modellene                                                                   */
/* -------------------------------------------------------------------------- */

export const MODELLNAVN: Record<Modell, string> = { A7: 'Mål og skudd', M1: 'Elo', RF: 'Random Forest' };

/** Modellene som regner på kommende kamper. */
export type Aktiv = 'A7' | 'M1';

/**
 * Kampen slik `modell` ser den, eller `null` når den ikke har regnet på den.
 * I filer fra før A7 er prognosen M1s.
 */
export function settFra(p: Prognose, modell: Aktiv): Prognose | null {
    if ((p.model ?? 'M1') === modell) return p;
    if (modell === 'A7' || p.p_ml_home_m1 === null || p.p_ml_home_m1 === undefined) return null;
    return {
        ...p,
        p_ml_home: p.p_ml_home_m1,
        pick: p.p_ml_home_m1 >= 0.5 ? 'home' : 'away',
        steps: p.steps_m1 ?? null,
    };
}

/** Sjansen hvert lag har mot resten av ligaen: snittet av alle oppgjør, hjemme og borte. */
export function styrker(oppgjor: OppgjorData['matchups'], modell: Aktiv): Record<string, number> {
    const sum: Record<string, [number, number]> = {};
    const tell = (lag: string, p: number) => {
        const s = (sum[lag] ??= [0, 0]);
        s[0] += p;
        s[1] += 1;
    };
    for (const [par, o] of Object.entries(oppgjor)) {
        const p = modell === 'M1' ? o.prob_ml_home_m1 : o.prob_ml_home;
        if (p === null || p === undefined) continue;
        const [home, away] = par.split('-');
        tell(home, p);
        tell(away, 1 - p);
    }
    return Object.fromEntries(Object.entries(sum).map(([lag, [s, n]]) => [lag, s / n]));
}

/** Antall kamper før hvert modellbytte, for bytter midt i rekka. */
export function bytteIndekser(rader: readonly Prognose[], bytter: readonly Modellbytte[]): number[] {
    return bytter
        .map((b) => rader.findIndex((r) => r.date >= b.date))
        .filter((i) => i > 0);
}

/* -------------------------------------------------------------------------- */
/* Sesongforløpet                                                              */
/* -------------------------------------------------------------------------- */

/** Antall riktige etter hver kamp, for modellen, Norsk Tipping og hjemmelaget. */
export interface Forlop {
    model: number[];
    nt: number[];
    home: number[];
}

export function forlop(rader: readonly Prognose[]): Forlop {
    const ut: Forlop = { model: [], nt: [], home: [] };
    let m = 0;
    let n = 0;
    let h = 0;
    for (const r of rader) {
        if (r.pick === r.winner) m += 1;
        if (r.nt_pick === r.winner) n += 1;
        if (r.winner === 'home') h += 1;
        ut.model.push(m);
        ut.nt.push(n);
        ut.home.push(h);
    }
    return ut;
}

/** Prosenten riktige etter kamp nummer `i + 1`. */
export function andel(treff: readonly number[], i: number): number {
    return (100 * treff[i]) / (i + 1);
}

/** Skala for prosentkurvene fra kamp `fra` (0-indeksert), i hele partall. */
export function skala(f: Forlop, fra: number): { min: number; maks: number } {
    let min = 50;
    let maks = 50;
    for (const serie of [f.model, f.nt, f.home]) {
        for (let i = fra; i < serie.length; i += 1) {
            const v = andel(serie, i);
            if (v < min) min = v;
            if (v > maks) maks = v;
        }
    }
    return { min: 2 * Math.floor((min - 0.5) / 2), maks: 2 * Math.ceil((maks + 0.5) / 2) };
}

/** SVG-sti for en rekke verdier. */
export function linje(
    verdier: readonly number[],
    bredde: number,
    høyde: number,
    min: number,
    maks: number,
): string {
    const siste = Math.max(1, verdier.length - 1);
    return verdier
        .map((v, i) => {
            const x = (i / siste) * bredde;
            const y = høyde - ((v - min) / (maks - min)) * høyde;
            return `${i ? 'L' : 'M'}${x.toFixed(1)} ${y.toFixed(1)}`;
        })
        .join('');
}

/* -------------------------------------------------------------------------- */
/* Porteføljen                                                                 */
/* -------------------------------------------------------------------------- */

/** Saldoen etter hvert avgjorte spill, med 0 først. */
export function saldo(spill: readonly Spill[]): number[] {
    const ut = [0];
    for (const s of spill) ut.push(ut[ut.length - 1] + s.profit);
    return ut;
}

/** Avgjorte spill på det andre laget enn det modellen trodde mest på. */
export function motFavoritten(spill: readonly Spill[]): Spill[] {
    return spill.filter(
        (s) => s.winner !== null && s.pick !== null && s.selection !== 'draw' && s.selection !== s.pick,
    );
}

/* -------------------------------------------------------------------------- */
/* Tegning                                                                     */
/* -------------------------------------------------------------------------- */

/**
 * Plasserer etiketter så nær sine egne verdier som mulig uten at naboene
 * kommer nærmere enn `avstand[i]` (mellom etikett i−1 og i). `mål` må være
 * stigende. Etiketter som kolliderer, skyves sammen som en gruppe.
 */
export function spre(
    mål: readonly number[],
    avstand: readonly number[],
    min: number,
    maks: number,
): number[] {
    const av = [0];
    for (let i = 1; i < mål.length; i += 1) av.push(av[i - 1] + avstand[i]);
    const grupper = mål.map((v, i) => ({ sum: v - av[i], n: 1 }));
    for (let k = 0; k < grupper.length - 1; ) {
        const a = grupper[k];
        const b = grupper[k + 1];
        if (a.sum / a.n > b.sum / b.n) {
            grupper.splice(k, 2, { sum: a.sum + b.sum, n: a.n + b.n });
            k = Math.max(0, k - 1);
        } else {
            k += 1;
        }
    }
    const tak = maks - av[av.length - 1];
    const ut: number[] = [];
    for (const g of grupper) {
        const basis = Math.max(min, Math.min(tak, g.sum / g.n));
        for (let q = 0; q < g.n; q += 1) ut.push(basis + av[ut.length]);
    }
    return ut;
}

/**
 * Den blå linja gjennom kveldens kamper. Den lener mot favoritten, og starter
 * `start` prosent fra venstre.
 */
export function kveldslinje(
    bortePst: readonly number[],
    radHøyde: number,
    luft: number,
    start = 81,
): { sti: string; høyde: number } {
    const høyde = 2 * luft + bortePst.length * radHøyde;
    const punkter = bortePst.map((p, i) => [p, luft + radHøyde * (i + 0.5)] as const);
    let sti = `M${start} 0`;
    let [px, py] = [start, 0];
    for (const [x, y] of [...punkter, [55.5, høyde] as const]) {
        const midt = (py + y) / 2;
        sti += ` C${px} ${midt} ${x} ${midt} ${x} ${y}`;
        [px, py] = [x, y];
    }
    return { sti, høyde };
}

/** Hvilken rute i rutenettet prikk `i` av `antall` flyr til. */
export function ruteFor(i: number, antall: number, ruter: number): number {
    if (ruter <= 1 || antall <= 1) return 0;
    return Math.round((i * (ruter - 1)) / (antall - 1));
}

export interface Steg {
    navn: string;
    /** Laget sin sjanse etter steget, i hele prosent. */
    nivå: number;
    /** Endringen fra steget før. */
    endring: number;
}

/** Stegene som handler om hvor gode lagene er, med tallet bak. */
function styrke(r: Regnestykke | EloRegnestykke, fortegn: 1 | -1): [string, number][] {
    if ('elo' in r) {
        const elo = Math.round(fortegn * r.elo_diff);
        return [[elo ? `${Math.abs(elo)} ${elo > 0 ? 'mer' : 'mindre'} i Elo` : 'Like i Elo', r.elo]];
    }
    const tall = (x: number) => x.toFixed(1).replace('.', ',');
    const mål = Math.round(fortegn * r.goals_diff * 10);
    const skudd = Math.round(fortegn * r.shots_diff);
    return [
        [mål ? `${tall(Math.abs(mål) / 10)} mål ${mål > 0 ? 'bedre' : 'svakere'}` : 'Like på mål', r.goals],
        [skudd ? `${Math.abs(skudd)} pp ${skudd > 0 ? 'mer' : 'mindre'} av skuddene` : 'Like på skudd', r.shots],
    ];
}

/**
 * Regnestykket sett fra laget på `side`: fra 50 til prosenten på forsiden.
 * Rundes som `prosenter`, så summen alltid går opp.
 */
export function regnestykke(
    r: Regnestykke | EloRegnestykke,
    side: Side,
    navn: { home: string; away: string },
): Steg[] {
    const hjemme = side === 'home';
    const pst = (p: number) => (hjemme ? Math.round(p * 100) : 100 - Math.round(p * 100));
    const slitne = [r.home_b2b && navn.home, r.away_b2b && navn.away].filter(Boolean);
    const nivåer: [string, number][] = [
        ['To like lag', 50],
        [hjemme ? 'Spiller hjemme' : 'Spiller borte', pst(r.home)],
        ...styrke(r, hjemme ? 1 : -1).map(([tekst, p]): [string, number] => [tekst, pst(p)]),
        [
            slitne.length === 2 ? 'Begge spilte i går' : slitne.length ? `${slitne[0]} spilte i går` : 'Ingen spilte i går',
            pst(r.rest),
        ],
    ];
    return nivåer.map(([tekst, nivå], i) => ({
        navn: tekst,
        nivå,
        endring: i ? nivå - nivåer[i - 1][1] : 0,
    }));
}
