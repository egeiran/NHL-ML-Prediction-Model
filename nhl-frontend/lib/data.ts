/**
 * Datalasting. Statisk eksport betyr at alt leses klientside fra
 * `public/data/*.json`. Promiset memoiseres, så hver fil hentes høyst én gang
 * per sidelast. Et avvist promise fjernes, så «Prøv igjen» prøver på nytt.
 */

import type {
    BacktestData,
    EloData,
    OppgjorData,
    PortefoljeData,
    PrognoseData,
    TreffData,
} from '@/types';

/** Settes når siten mountes under et underkatalog-prefiks. */
const BASE_PATH = process.env.NEXT_PUBLIC_BASE_PATH ?? '';

export interface Datasett {
    prognoser: PrognoseData;
    treff: TreffData;
    backtest: BacktestData;
    portefolje: PortefoljeData;
    oppgjor: OppgjorData;
    elo: EloData;
}

export type DataNokkel = keyof Datasett;

const FILER: Record<DataNokkel, string> = {
    prognoser: 'predictions.json',
    treff: 'accuracy.json',
    backtest: 'backtest.json',
    portefolje: 'portfolio.json',
    oppgjor: 'matchups.json',
    elo: 'elo.json',
};

const cache = new Map<DataNokkel, Promise<unknown>>();

async function hentJson<T>(fil: string): Promise<T> {
    const svar = await fetch(`${BASE_PATH}/data/${fil}`);
    if (!svar.ok) throw new Error(`${fil}: ${svar.status}`);
    return (await svar.json()) as T;
}

export function hent<K extends DataNokkel>(nokkel: K): Promise<Datasett[K]> {
    const kjent = cache.get(nokkel) as Promise<Datasett[K]> | undefined;
    if (kjent) return kjent;
    const lofte = hentJson<Datasett[K]>(FILER[nokkel]).catch((feil: unknown) => {
        cache.delete(nokkel);
        throw feil;
    });
    cache.set(nokkel, lofte);
    return lofte;
}
