'use client';

import { useRef, type ReactNode } from 'react';
import { Hero } from '@/components/ui/Hero';
import { Prikk } from '@/components/ui/Prikk';
import { Tilstand } from '@/components/ui/Tilstand';
import { ds, krp, nf, odds, tallord } from '@/lib/format';
import { lagPåSide, linje, motFavoritten, saldo } from '@/lib/prognoser';
import { useData } from '@/lib/use-data';
import { klipp, useTegning } from '@/lib/use-tegning';
import type { Spill } from '@/types';
import { resultat } from './resultat';
import styles from './Resultater.module.css';

export function Portefolje({ bryter }: { bryter: ReactNode }) {
    const { data, feil, provIgjen } = useData('portefolje');
    if (!data) {
        return (
            <>
                <Tilstand feil={feil} provIgjen={provIgjen} />
                {bryter}
            </>
        );
    }
    const avgjort = data.bets.filter((s) => s.status !== 'pending');
    const åpne = data.bets.length - avgjort.length;
    if (!data.bets.length) {
        return (
            <>
                <Hero tittel="Porteføljen." tekst="Ingen spill så langt i sesongen." />
                {bryter}
            </>
        );
    }
    const vunnet = avgjort.filter((s) => s.status === 'won').length;
    const kjent = avgjort.filter((s) => s.pick !== null && s.winner !== null);
    const riktige = kjent.filter((s) => s.pick === s.winner).length;
    const innsatser = new Set(data.bets.map((s) => s.stake));
    const innsats = innsatser.size === 1 ? ` à ${nf(data.bets[0].stake)} kr` : '';
    const mot = motFavoritten(avgjort);
    const motRiktige = mot.filter((s) => s.pick === s.winner).length;

    return (
        <>
            <Hero
                tittel="Porteføljen."
                stort={krp(avgjort.reduce((sum, s) => sum + s.profit, 0))}
                tekst={`${avgjort.length} avgjorte spill${innsats}. ${stor(tallord(vunnet))} gikk inn. Laget modellen trodde på, vant ${riktige} av ${kjent.length} kamper.${
                    åpne ? ` ${stor(tallord(åpne))} spill er ikke avgjort.` : ''
                }`}
                høyre={
                    <div
                        role="img"
                        aria-label={`${kjent.length} prikker, ${riktige} fylt: kampene der modellens lag vant`}
                        className={`${styles.spillprikker} ${
                            kjent.length > 60 ? styles.mange : kjent.length > 24 ? styles.flere : ''
                        }`}
                    >
                        {kjent.map((s, i) => (
                            <Prikk
                                key={i}
                                fylt={s.pick === s.winner}
                                tittel={`${s.home_abbr} ${s.home_goals}–${s.away_goals} ${s.away_abbr}`}
                                className={styles.spillprikk}
                            />
                        ))}
                    </div>
                }
            />
            {bryter}
            {avgjort.length > 1 ? <Saldo spill={avgjort} /> : null}
            {mot.length ? (
                <section className={`kant ${styles.mot}`}>
                    <h2 className="bred h2">
                        {motRiktige} av {mot.length}
                    </h2>
                    <p className="ingress">
                        I {tallord(mot.length)} spill satset vi mot laget modellen trodde mest på, fordi oddsen var høy.
                        Modellens lag vant{' '}
                        {motRiktige === mot.length ? `alle ${tallord(mot.length)}` : tallord(motRiktige)}. Utvalget er
                        lite. Et spill gjelder 60 minutter, så laget kan vinne på overtid selv om spillet taper.
                    </p>
                </section>
            ) : null}
            <section aria-label="Spillene" className={`kant ${styles.spilliste}`}>
                <ul>
                    {[...data.bets].reverse().map((s, i) => (
                        <Spillrad key={i} spill={s} />
                    ))}
                </ul>
            </section>
        </>
    );
}

function stor(ord: string): string {
    return ord.charAt(0).toUpperCase() + ord.slice(1);
}

function Saldo({ spill }: { spill: readonly Spill[] }) {
    const kurve = useRef<HTMLDivElement>(null);
    const { tegnet } = useTegning(kurve);
    const verdier = saldo(spill);
    const spenn = Math.max(...verdier) - Math.min(...verdier) || 1;
    const min = Math.min(...verdier) - spenn * 0.1;
    const maks = Math.max(...verdier) + spenn * 0.1;
    const null0 = 100 - ((0 - min) / (maks - min)) * 100;
    return (
        <section aria-label="Saldo" className={styles.saldo}>
            <div ref={kurve} className={styles.kurve}>
                <svg viewBox="0 0 1000 400" preserveAspectRatio="none" aria-hidden="true">
                    <path className={styles.strek} d={`M0 ${null0 * 4}H1000`} />
                </svg>
                <span aria-hidden="true" className={styles.akse} style={{ top: `${null0}%` }}>
                    0 kr
                </span>
                <div className={styles.felt} style={{ clipPath: klipp(tegnet) }}>
                    <svg
                        viewBox="0 0 1000 400"
                        preserveAspectRatio="none"
                        role="img"
                        aria-label={`Saldo per spill, fra 0 til ${krp(verdier[verdier.length - 1])}`}
                    >
                        <path className={styles.modell} d={linje(verdier, 1000, 400, min, maks)} />
                    </svg>
                </div>
            </div>
        </section>
    );
}

function Spillrad({ spill: s }: { spill: Spill }) {
    const sider = { home: s.home_abbr, away: s.away_abbr };
    const åpen = s.status === 'pending';
    const treff = s.pick !== null && s.pick === s.winner;
    return (
        <li className={styles.rad}>
            <Prikk fylt={treff} />
            <span className={styles.dato}>{ds(s.start_time ?? s.date)}</span>
            <span className={styles.kamp}>
                {s.home_goals === null ? `${s.home_abbr}–${s.away_abbr}` : resultat(s.home_abbr, s.away_abbr, s)}
            </span>
            <span className={styles.kol190}>
                Spilt: <strong>{s.selection === 'draw' ? 'uavgjort' : lagPåSide(sider, s.selection)}</strong>, odds{' '}
                {odds(s.odds)}
            </span>
            <span className={styles.kol150}>
                Modellen: <strong>{s.pick ? lagPåSide(sider, s.pick) : 'ukjent'}</strong>
            </span>
            <span className={styles.kol110}>
                {s.winner ? (
                    <>
                        Vant: <strong>{lagPåSide(sider, s.winner)}</strong>
                    </>
                ) : null}
            </span>
            <span className={styles.kol150}>
                {s.winner && s.pick ? (
                    <>
                        Vinner: <strong>{treff ? 'Traff' : 'Bom'}</strong>
                    </>
                ) : null}
            </span>
            <strong className={styles.kol92}>{åpen ? 'Åpent' : krp(s.profit)}</strong>
        </li>
    );
}
