import { Prikk } from '@/components/ui/Prikk';
import { nf } from '@/lib/format';
import type { Aktiv } from '@/lib/prognoser';
import type { BacktestData, Kandidat } from '@/types';
import styles from './Modellen.module.css';

const I_BRUK: Record<Aktiv, readonly string[]> = {
    A7: ['Målforskjellen til lagene', 'Andelen av skuddene de tar', 'Hvem som spilte i går'],
    M1: ['Elo-forskjellen mellom lagene', 'Hvem som spilte i går'],
};

/** Det som ble testet mot M1. Kandidatene mot A7 har navnet i fila. */
const TESTET_M1: Record<string, string> = {
    M2: 'Regne ut vinneren direkte',
    M3: 'Finjustert Elo',
    M4: 'Finjustert Elo, hviledager, reise og tidssoner',
};

function resultat(k: Kandidat): string {
    return k.sure ? `Bedre i ${k.better} av ${k.seasons} sesonger` : 'Ingen sikker bedring';
}

/** Hva modellen bruker, og hva som er prøvd mot den. */
export function Inndata({
    backtest,
    modell,
    iBruk,
}: {
    backtest: BacktestData | null;
    modell: Aktiv;
    iBruk: boolean;
}) {
    const testet = (backtest?.candidates ?? []).flatMap((k) => {
        const navn = k.label ?? TESTET_M1[k.code];
        return (k.ref ?? 'M1') === modell && navn ? [{ navn, status: resultat(k) }] : [];
    });
    const mot = modell === 'A7' ? backtest?.models?.A7?.vs_m1 : undefined;
    return (
        <section className={`kant ${styles.inndata}`}>
            <p className="ingress">
                {testet.length && backtest
                    ? `Fylte prikker ${iBruk ? 'er' : 'var'} i bruk. Resten er testet på ${nf(backtest.n)} kamper modellen ikke hadde sett.`
                    : iBruk ? 'Dette bruker modellen.' : 'Dette brukte modellen.'}{' '}
                {mot ? `Den er bedre enn den forrige i ${mot.better} av ${mot.seasons} sesonger. ` : ''}
                Ut kommer sjansen for hvert lag etter 60 minutter og for overtid, regnet om til hvem som vinner kampen.
            </p>
            <ul>
                {I_BRUK[modell].map((navn) => (
                    <Ledd key={navn} navn={navn} status={iBruk ? 'I bruk' : 'Brukt'} fylt />
                ))}
                {testet.map((t) => (
                    <Ledd key={t.navn} {...t} />
                ))}
            </ul>
        </section>
    );
}

export function Ledd({ navn, status, fylt = false }: { navn: string; status: string; fylt?: boolean }) {
    return (
        <li className={styles.ledd}>
            <span className={`bred ${styles.leddNavn}`}>
                <Prikk fylt={fylt} />
                {navn}
            </span>
            <span className={styles.leddStatus}>{status}</span>
        </li>
    );
}
