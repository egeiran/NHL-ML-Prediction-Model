/**
 * Formene på `public/data/*.json`, slik `NHL/export_site_data.py` og
 * `NHL/evaluate_models.py` skriver dem. Bare filene sida leser står her.
 */

export type Side = 'home' | 'away';

/* -------------------------------------------------------------------------- */
/* predictions.json                                                            */
/* -------------------------------------------------------------------------- */

/**
 * Regnestykket bak en prosent, sett fra hjemmelaget: sjansen mellom to like lag,
 * så med Elo, så med hvem som spilte i går.
 */
export interface Regnestykke {
    elo_diff: number;
    home_b2b: number;
    away_b2b: number;
    home: number;
    elo: number;
    rest: number;
}

/** Én kamp i prognoseloggen. */
export interface Prognose {
    game_id: string;
    /** Nordamerikansk kampdato, `YYYY-MM-DD`. Én «kveld» er én slik dato. */
    date: string;
    start_time: string;
    home: string;
    away: string;
    /** Sjansen for at hjemmelaget vinner, medregnet overtid og straffer. */
    p_ml_home: number;
    /** Sjansene etter 60 minutter. */
    p_home: number;
    p_draw: number;
    p_away: number;
    home_b2b: number | null;
    away_b2b: number | null;
    /** Laget modellen tror vinner. */
    pick: Side;
    /** Norsk Tippings favoritt, `null` når kampen manglet odds. */
    nt_pick: Side | null;
    final: boolean;
    home_goals: number | null;
    away_goals: number | null;
    decided_in: 'REG' | 'OT' | 'SO' | null;
    /** Laget som vant, medregnet overtid og straffer. */
    winner: Side | null;
    /** Bare på kommende kamper. `null` når regnestykket ikke gir prosenten. */
    steps?: Regnestykke | null;
}

/** Antall kamper én nordamerikansk dag. */
export interface KampDag {
    date: string;
    games: number;
    first: string;
    last: string;
}

export interface PrognoseData {
    generated_at: string;
    /** Når prognoseloggen sist ble ført. Eldre enn `generated_at` når den feilet. */
    updated_at: string;
    season: string;
    /** Ferdige kamper med prognose, eldste først. */
    rows: Prognose[];
    upcoming: Prognose[];
    /** 100 bedre i Elo hjemme, mot et lag som spilte i går. */
    example?: Regnestykke | null;
    next_days: KampDag[];
}

/* -------------------------------------------------------------------------- */
/* accuracy.json                                                               */
/* -------------------------------------------------------------------------- */

export interface Treff {
    hits: number;
    n: number;
    low: number | null;
    high: number | null;
}

/** Modellen, Norsk Tipping og hjemmelaget på de samme `n` kampene. */
export interface Sammenligning {
    n: number;
    model: Treff;
    nt: Treff;
    home: Treff;
    disagree: { n: number; model: Treff };
}

export interface Kalibreringspunkt {
    /** Snittet av sjansen modellen ga laget sitt. */
    p: number;
    /** Andelen som vant. */
    won: number;
    n: number;
}

export interface TreffData {
    generated_at: string;
    season: string;
    coverage: { finished: number; predicted: number };
    same: Sammenligning;
}

/* -------------------------------------------------------------------------- */
/* backtest.json                                                               */
/* -------------------------------------------------------------------------- */

export interface BacktestData {
    generated_at: string;
    /** NHLs sesongnummer, f.eks. 20152016. */
    first_season: number;
    last_season: number;
    n: number;
    model_hits: number;
    home_hits: number;
    calibration: Kalibreringspunkt[];
    /** Det som er testet mot dagens modell. Mangler i eldre filer. */
    candidates?: Kandidat[];
}

/** En modell fra `docs/model_eval.md`, mot dagens på vinner medregnet overtid. */
export interface Kandidat {
    code: string;
    /** Endring i log loss per kamp, med 95 %-intervall. Under null er bedre. */
    delta: number;
    low: number;
    high: number;
    /** Hele intervallet er under null. */
    sure: boolean;
    /** Antall sesonger den var bedre, av `seasons`. */
    better: number;
    seasons: number;
}

/* -------------------------------------------------------------------------- */
/* portfolio.json                                                              */
/* -------------------------------------------------------------------------- */

/** Ett spill. Et spill gjelder resultatet etter 60 minutter. */
export interface Spill {
    date: string;
    start_time?: string | null;
    home_abbr: string;
    away_abbr: string;
    selection: Side | 'draw';
    odds: number;
    stake: number;
    status: 'pending' | 'won' | 'lost';
    profit: number;
    /** Kampen i prognoseloggen. `null` når den ikke står der. */
    game_id: string | null;
    pick: Side | null;
    winner: Side | null;
    home_goals: number | null;
    away_goals: number | null;
    decided_in: Prognose['decided_in'];
}

export interface PortefoljeData {
    summary: { total_bets: number; open_bets: number; profit: number };
    bets: Spill[];
}

/* -------------------------------------------------------------------------- */
/* matchups.json og elo.json                                                   */
/* -------------------------------------------------------------------------- */

/** Nøklene er `"HJEMME-BORTE"`. Alle 32 × 31 par finnes. */
export interface OppgjorData {
    matchups: Record<string, { prob_ml_home?: number }>;
}

export interface EloData {
    generated_at: string;
    meta: { through: string };
    ratings: Record<string, number>;
}
