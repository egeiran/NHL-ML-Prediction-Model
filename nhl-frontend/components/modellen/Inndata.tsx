import { Prikk } from '@/components/ui/Prikk';
import { nf } from '@/lib/format';
import type { BacktestData, Kandidat } from '@/types';
import styles from './Modellen.module.css';

const I_BRUK = ['Elo-forskjellen mellom lagene', 'Hvem som spilte i går'];

/** Det som er testet i `NHL/evaluate_models.py`, med koden derfra. M4–M6 bygger på raden over. */
const TESTET: readonly (readonly [string, string])[] = [
    ['M2', 'Regne ut vinneren direkte'],
    ['M3', 'Finjustert Elo'],
    ['M4', '+ hviledager, reise og tidssoner'],
    ['M5', '+ skudd, målsjanser (xG) og keeper'],
    ['M6', '+ en mer avansert modelltype'],
];

function resultat(k: Kandidat): string {
    return k.sure ? `Bedre i ${k.better} av ${k.seasons} sesonger` : 'Ingen sikker bedring';
}

/** Hva modellen bruker, og hva som er prøvd. */
export function Inndata({ backtest }: { backtest: BacktestData | null }) {
    const testet = TESTET.flatMap(([kode, navn]) => {
        const k = backtest?.candidates?.find((x) => x.code === kode);
        return k ? [{ navn, status: resultat(k) }] : [];
    });
    return (
        <section className={`kant ${styles.inndata}`}>
            <p className="ingress">
                {testet.length && backtest
                    ? `Fylte prikker er i bruk. Resten er testet på ${nf(backtest.n)} kamper modellen ikke hadde sett. Med + er alt fra raden over også med.`
                    : 'Dette bruker modellen.'}{' '}
                Ut kommer sjansen for hvert lag etter 60 minutter og for overtid, regnet om til hvem som vinner kampen.
            </p>
            <ul>
                {I_BRUK.map((navn) => (
                    <Ledd key={navn} navn={navn} status="I bruk" iBruk />
                ))}
                {testet.map((t) => (
                    <Ledd key={t.navn} {...t} />
                ))}
            </ul>
        </section>
    );
}

function Ledd({ navn, status, iBruk = false }: { navn: string; status: string; iBruk?: boolean }) {
    return (
        <li className={styles.ledd}>
            <span className={`bred ${styles.leddNavn}`}>
                <Prikk fylt={iBruk} />
                {navn}
            </span>
            <span className={styles.leddStatus}>{status}</span>
        </li>
    );
}
