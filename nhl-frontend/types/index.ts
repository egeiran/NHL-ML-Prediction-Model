/**
 * Formene på `public/data/*.json`, slik `NHL/export_site_data.py` og
 * `NHL/evaluate_models.py` skriver dem. Bare filene sida leser står her.
 */

export type Side = 'home' | 'away';

/* -------------------------------------------------------------------------- */
/* predictions.json                                                            */
/* -------------------------------------------------------------------------- */

/** Modellen som regnet en prognose. Random Forest, så M1 (Elo), så A7. */
export type Modell = 'RF' | 'M1' | 'A7';

/**
 * Regnestykket bak en prosent, sett fra hjemmelaget: sjansen mellom to like lag,
 * så med målratingen, så med skuddandelen, så med hvem som spilte i går. Det
 * siste er `p_ml_home`.
 */
export interface Regnestykke {
    /** Mål per kamp, hjemme minus borte. */
    goals_diff: number;
    /** Prosentpoeng av skuddene ved like mange på isen, hjemme minus borte. */
    shots_diff: number;
    home_b2b: number;
    away_b2b: number;
    home: number;
    goals: number;
    shots: number;
    rest: number;
}

/** M1s regnestykke. I filer fra før A7 er det `steps`. */
export interface EloRegnestykke {
    elo_diff: number;
    home_b2b: number;
    away_b2b: number;
    home: number;
    elo: number;
    rest: number;
}

/** Ratingene bak A7, og hvor langt de er bak kampene som skulle vært med. */
export interface Ratinger {
    /** Siste kampdag som er med, `YYYY-MM-DD`. */
    through: string;
    last_game: string;
    days_behind: number;
    stale_after_days: number;
    /** Mer enn `stale_after_days` bak: si fra. */
    stale: boolean;
    updated_at: string | null;
    /** Per lag: mål per kamp og prosentpoeng av skuddene over snittet. */
    teams: Record<string, { goals: number; shots: number }>;
}

/** Et modellbytte. `date` er første kampdag med den nye. */
export interface Modellbytte {
    date: string;
    from: Modell;
    to: Modell;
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
    steps?: Regnestykke | EloRegnestykke | null;
    /** Modellen som regnet prognosen. Mangler i filer fra før A7. */
    model?: Modell;
    /** M1s tall for samme kamp, `null` når det ikke er logget. */
    p_ml_home_m1?: number | null;
    /** M1s regnestykke, bare på kommende kamper. */
    steps_m1?: EloRegnestykke | null;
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
    /** 0,4 mål og 5 prosentpoeng av skuddene bedre hjemme, mot et lag som spilte i går. */
    example?: Regnestykke | EloRegnestykke | null;
    /** Det samme for M1, med 100 i Elo. */
    example_m1?: EloRegnestykke | null;
    /** Modellen i bruk. */
    model?: Modell;
    ratings?: Ratinger | null;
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
    /** Byttene i sesongen, eldste først. Mangler i filer fra før A7. */
    model_changes?: Modellbytte[];
    /** Én post per modell som er logget i sesongen. */
    models?: ModellTreff[];
    /** A7 og M1 på nøyaktig de samme kampene. */
    head_to_head?: Duell;
}

/** Tallene for én modell. */
export interface ModellTreff {
    code: Modell;
    /** Første og siste kampdag den ga prognosen på sida. */
    first: string | null;
    last: string | null;
    /** Kampene der den ga prognosen. */
    in_use: Sammenligning;
    /** Alle kampene den har tall på, med Norsk Tipping og hjemmelaget på de samme. */
    logged: Sammenligning;
    /** Det samme, også uten odds. */
    all: Treff;
    log_loss: number | null;
    calibration: Kalibreringspunkt[];
}

export interface Duell {
    n: number;
    models: [Modell, Modell];
    hits: Partial<Record<Modell, Treff>>;
    log_loss: Partial<Record<Modell, number | null>>;
    disagree: { n: number } & Partial<Record<Modell, Treff>>;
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
    /** Det som er testet, mot A7 eller M1 (`ref`). Mangler i eldre filer. */
    candidates?: Kandidat[];
    /** Modellen tallene over gjelder. Mangler i filer fra før A7, da er det M1. */
    model?: Modell;
    models?: Partial<Record<Modell, ModellBacktest>>;
}

export interface ModellBacktest {
    first_season: number;
    last_season: number;
    n: number;
    model_hits: number;
    home_hits: number;
    calibration: Kalibreringspunkt[];
    /** Log loss per kamp: vinner medregnet overtid, og etter 60 minutter. */
    log_loss: number;
    log_loss_reg: number;
    per_season: { season: number; n: number; hits: number; log_loss: number }[];
    /** Bare på A7. */
    vs_m1?: Omit<Kandidat, 'code' | 'ref' | 'label'>;
}

/** Noe som er prøvd mot A7 eller M1, på vinner medregnet overtid. */
export interface Kandidat {
    code: string;
    /** Modellen den er målt mot. Mangler i eldre filer. */
    ref?: 'A7' | 'M1';
    /** Bare på kandidatene mot A7. */
    label?: string;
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
    matchups: Record<string, { prob_ml_home?: number; prob_ml_home_m1?: number | null }>;
}

export interface EloData {
    generated_at: string;
    meta: { through: string };
    ratings: Record<string, number>;
}
