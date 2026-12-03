'use client';

import { Suspense } from 'react';
import { Prikk } from '@/components/ui/Prikk';
import { Tilstand } from '@/components/ui/Tilstand';
import { dagMåned, nf, pc } from '@/lib/format';
import { lagPåSide, traff, uenige } from '@/lib/prognoser';
import { useData } from '@/lib/use-data';
import type { BacktestData, PrognoseData, TreffData } from '@/types';
import { EloLinje } from './EloLinje';
import { Inndata } from './Inndata';
import { Kalibrering } from './Kalibrering';
import { Topp } from './Topp';
import styles from './Modellen.module.css';

export function Modellen() {
    const backtest = useData('backtest');
    const prognoser = useData('prognoser');
    const treff = useData('treff');

    return (
        <>
            {prognoser.data ? <Topp prognoser={prognoser.data} /> : <Tilstand {...prognoser} />}
            <Inndata backtest={backtest.data} />
            {backtest.data ? <Treffsikker backtest={backtest.data} /> : backtest.feil ? <Tilstand {...backtest} /> : null}
            {/* Ankeret står i den statiske siden, så lenker hit virker før tallene er lastet. */}
            <div id="elo">
                <Suspense>
                    <EloLinje />
                </Suspense>
            </div>
            {prognoser.data && treff.data ? (
                <Uenighet prognoser={prognoser.data} treff={treff.data} backtest={backtest.data} />
            ) : null}
        </>
    );
}

function Treffsikker({ backtest }: { backtest: BacktestData }) {
    const år = (sesong: number, del: 0 | 1) => String(sesong).slice(del * 4, del * 4 + 4);
    return (
        <section className={`kant ${styles.stemmer}`}>
            <div className={styles.stemmerTekst}>
                <h2 className="bred hstor">Stemmer prosenten?</h2>
                <p className="ingress">
                    Backtest på {nf(backtest.n)} kamper, {år(backtest.first_season, 0)}–{år(backtest.last_season, 1)}.
                    Hver prikk er kamper der modellen var omtrent like sikker. På linja vant lagene like ofte som
                    modellen sa.
                </p>
            </div>
            <Kalibrering punkter={backtest.calibration} />
        </section>
    );
}

function Uenighet({
    prognoser,
    treff,
    backtest,
}: {
    prognoser: PrognoseData;
    treff: TreffData;
    backtest: BacktestData | null;
}) {
    const rader = uenige(prognoser.rows);
    const { same } = treff;
    if (!rader.length) return null;
    return (
        <section className={`kant pa-mork ${styles.mørk}`}>
            <div className={styles.mørkTopp}>
                <h2 className="bred hstor">
                    {same.disagree.model.hits} av {same.disagree.n}
                </h2>
                <p className={`ingress ${styles.dempet}`}>
                    Så ofte har modellen rett når den og Norsk Tipping peker på hvert sitt lag.
                </p>
            </div>
            <div
                role="img"
                aria-label={`${rader.length} prikker, ${same.disagree.model.hits} fylt`}
                className={styles.uenige}
            >
                {rader.map((r) => (
                    <Prikk
                        key={r.game_id}
                        fylt={traff(r)}
                        tittel={`${r.home} ${r.home_goals}–${r.away_goals} ${r.away}, ${dagMåned(
                            r.start_time,
                        )}. Modellen ${lagPåSide(r, r.pick)}, Norsk Tipping ${r.nt_pick ? lagPåSide(r, r.nt_pick) : ''}`}
                    />
                ))}
            </div>
            <p className={`${styles.dempet} ${styles.bred720}`}>
                Der Norsk Tipping har en favoritt, treffer de {same.nt.hits} av {same.n} og modellen {same.model.hits}.
                {backtest
                    ? ` I backtesten treffer modellen ${pc(backtest.model_hits / backtest.n)}, mot ${pc(
                          backtest.home_hits / backtest.n,
                      )} for alltid hjemmelaget.`
                    : ''}
            </p>
        </section>
    );
}
