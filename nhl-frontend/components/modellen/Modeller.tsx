import { dagMåned, dagFør } from '@/lib/format';
import { MODELLNAVN } from '@/lib/prognoser';
import type { Modell, ModellBacktest, Modellbytte, ModellTreff, TreffData } from '@/types';
import { Ledd } from './Inndata';
import styles from './Modellen.module.css';

/** Modellene som er brukt i sesongen, den nyeste først. Bare når det er flere. */
export function Modeller({
    treff,
    backtest,
}: {
    treff: TreffData;
    backtest: Partial<Record<Modell, ModellBacktest>> | undefined;
}) {
    const bytter = treff.model_changes ?? [];
    if (!bytter.length || !treff.models) return null;
    const koder: Modell[] = [...bytter.map((b) => b.to).reverse(), bytter[0].from];
    const siste = koder[0];
    const duell = treff.head_to_head;
    return (
        <section className={`kant ${styles.modeller}`}>
            <h2 className="bred hstor">Modellene i år</h2>
            <ul>
                {koder.map((kode) => (
                    <Ledd
                        key={kode}
                        navn={MODELLNAVN[kode]}
                        status={status(periode(kode, bytter), treff.models?.find((m) => m.code === kode), backtest?.[kode])}
                        fylt={kode === siste}
                    />
                ))}
            </ul>
            <p>
                Tallene er riktige vinnere i kampene der Norsk Tipping hadde en favoritt. Alle prognosene som ble gitt før
                kampstart, teller, uansett modell.
                {duell?.n
                    ? ` På de ${duell.n} kampene begge har regnet på, har ${duell.models
                          .map((m) => `${MODELLNAVN[m]} ${duell.hits[m]?.hits ?? 0}`)
                          .join(' og ')} riktige.`
                    : ''}
            </p>
        </section>
    );
}

function periode(kode: Modell, bytter: readonly Modellbytte[]): string {
    const fra = bytter.find((b) => b.to === kode)?.date;
    const til = bytter.find((b) => b.from === kode)?.date;
    if (!fra) return til ? `til ${dagMåned(dagFør(til))}` : '';
    return til ? `${dagMåned(fra)}–${dagMåned(dagFør(til))}` : `fra ${dagMåned(fra)}`;
}

function status(når: string, t: ModellTreff | undefined, b: ModellBacktest | undefined): string {
    const n = t?.in_use.n ?? 0;
    const iÅr = t && n ? `${t.in_use.model.hits} av ${n}, Norsk Tipping ${t.in_use.nt.hits}` : 'ingen avgjorte kamper';
    const før = b ? `. Backtest ${((100 * b.model_hits) / b.n).toFixed(1).replace('.', ',')} %` : '';
    return `${når[0]?.toUpperCase() ?? ''}${når.slice(1)}: ${iÅr}${før}`;
}
