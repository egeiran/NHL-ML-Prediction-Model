'use client';

import { useSearchParams } from 'next/navigation';
import { useMemo, useState } from 'react';
import { Knapp, Tilstand } from '@/components/ui/Tilstand';
import { dagMåned, heltallProsent } from '@/lib/format';
import { prosenter, spre, styrker, type Aktiv } from '@/lib/prognoser';
import { LAG, lagNavn } from '@/lib/teams';
import { useData } from '@/lib/use-data';
import type { EloData, OppgjorData, Ratinger } from '@/types';
import styles from './Modellen.module.css';

type Lag = readonly [abbr: string, verdi: number];
interface Par {
    home: string;
    away: string;
}

/** Alle lagene på én linje etter styrke. To av dem kan settes mot hverandre. */
export function Laglinje({ modell, ratinger }: { modell: Aktiv; ratinger: Ratinger | null }) {
    const elo = useData('elo');
    const oppgjor = useData('oppgjor');
    if (!elo.data || !oppgjor.data) {
        return (
            <Tilstand
                feil={elo.feil || oppgjor.feil}
                provIgjen={() => {
                    elo.provIgjen();
                    oppgjor.provIgjen();
                }}
            />
        );
    }
    return <Linje elo={elo.data} oppgjor={oppgjor.data} modell={modell} ratinger={ratinger} />;
}

function Linje({
    elo,
    oppgjor,
    modell,
    ratinger,
}: {
    elo: EloData;
    oppgjor: OppgjorData;
    modell: Aktiv;
    ratinger: Ratinger | null;
}) {
    const søk = useSearchParams();
    // Filer fra før A7 har bare M1s sjanser, i `prob_ml_home`.
    const felt: Aktiv = modell === 'M1' && harM1(oppgjor) ? 'M1' : 'A7';
    const verdier = useMemo(
        () => (modell === 'A7' ? styrker(oppgjor.matchups, 'A7') : elo.ratings),
        [elo, oppgjor, modell],
    );
    const lag: Lag[] = Object.entries(verdier)
        .filter(([abbr]) => abbr in LAG)
        .sort((a, b) => a[1] - b[1]);
    const vis = (v: number) => (modell === 'A7' ? heltallProsent(v) : String(Math.round(v)));
    const [par, setPar] = useState<Par>(() => fraAdressen(søk, lag));

    const velg = (abbr: string) => {
        if (abbr !== par.home && abbr !== par.away) setPar({ home: abbr, away: par.home });
    };
    const oppgjøret = oppgjor.matchups[`${par.home}-${par.away}`];
    const sjanse = (felt === 'M1' ? oppgjøret?.prob_ml_home_m1 : oppgjøret?.prob_ml_home) ?? null;
    const p = sjanse === null ? null : prosenter({ p_ml_home: sjanse });
    const hjemmeVinner = sjanse !== null && sjanse >= 0.5;

    return (
        <section className={`kant ${styles.elo}`}>
            <div className={styles.eloTopp}>
                <h2 className="bred h2" aria-live="polite">
                    {p ? (
                        <>
                            {lagNavn(hjemmeVinner ? par.home : par.away)} vinner.{' '}
                            <span className="bla">{heltallProsent((hjemmeVinner ? p.home : p.away) / 100)}</span>
                        </>
                    ) : (
                        'Ingen prognose for dette paret.'
                    )}
                </h2>
                <div className={styles.eloValg}>
                    <span>
                        {lagNavn(par.home)} hjemme mot {lagNavn(par.away)}, uten kamp dagen før
                    </span>
                    <Knapp onClick={() => setPar({ home: par.away, away: par.home })}>Bytt hjemmelag</Knapp>
                </div>
            </div>
            <Vannrett lag={lag} par={par} velg={velg} vis={vis} />
            <Loddrett lag={lag} par={par} velg={velg} vis={vis} />
            <p>
                {modell === 'A7'
                    ? `Sjansen mot resten av ligaen, snittet av hjemme og borte${
                          ratinger ? `, per ${dagMåned(ratinger.through)}` : ''
                      }.`
                    : `Elo-rating per ${dagMåned(elo.meta.through)}.`}{' '}
                Klikk et lag for å sette det på hjemmebane, og et til for å
                bytte motstander.
            </p>
        </section>
    );
}

function harM1(oppgjor: OppgjorData): boolean {
    return Object.values(oppgjor.matchups).some((o) => typeof o.prob_ml_home_m1 === 'number');
}

/** `?hjemme=BOS&borte=TOR`, ellers det beste laget hjemme mot det svakeste. */
function fraAdressen(søk: { get(navn: string): string | null }, lag: readonly Lag[]): Par {
    const finnes = (v: string | null) => {
        const abbr = v?.trim().toUpperCase() ?? '';
        return lag.some(([k]) => k === abbr) ? abbr : null;
    };
    const home = finnes(søk.get('hjemme'));
    const away = finnes(søk.get('borte'));
    if (home && away && home !== away) return { home, away };
    return { home: lag[lag.length - 1]?.[0] ?? '', away: lag[0]?.[0] ?? '' };
}

/** De tre øverste og de tre nederste skrives større. */
const erStor = (i: number, n: number) => i < 3 || i > n - 4;

interface Linjeprops {
    lag: readonly Lag[];
    par: Par;
    velg: (abbr: string) => void;
    vis: (verdi: number) => string;
}

function Vannrett({ lag, par, velg, vis }: Linjeprops) {
    const n = lag.length;
    const lav = lag[0]?.[1] ?? 0;
    const høy = lag[n - 1]?.[1] ?? 1;
    const mål = lag.map(([, r]) => 3 + ((r - lav) / (høy - lav || 1)) * 94);
    const avstand = lag.map((_, i) => {
        const a = erStor(i, n);
        const b = erStor(i - 1, n);
        return a && b ? 4.7 : a || b ? 3.8 : 2.5;
    });
    const x = spre(mål, avstand, 2, 98);
    const strek = (i: number) => `M${(mål[i] * 10).toFixed(1)} 44V76L${(x[i] * 10).toFixed(1)} 156`;
    return (
        <div className={styles.vannrett}>
            <div className={styles.vannrettFelt}>
                <svg viewBox="0 0 1000 300" preserveAspectRatio="none" aria-hidden="true">
                    <path className={styles.akselinje} d="M0 60H1000" />
                    <path className={styles.strek} d={lag.map((_, i) => strek(i)).join('')} />
                    <path
                        className={styles.valgt}
                        d={lag.map(([k], i) => (k === par.home || k === par.away ? strek(i) : '')).join('')}
                    />
                </svg>
                {lag.map(([k, r], i) => {
                    const valgt = k === par.home || k === par.away;
                    const stor = erStor(i, n);
                    return (
                        <button
                            key={k}
                            type="button"
                            onClick={() => velg(k)}
                            title={`${lagNavn(k)}, ${vis(r)}`}
                            aria-label={`${lagNavn(k)}, ${vis(r)}`}
                            aria-pressed={valgt}
                            className={`${styles.lag} ${stor ? styles.stor : ''}`}
                            style={{ left: `${x[i].toFixed(2)}%` }}
                        >
                            <span>{k}</span>
                            <span className={styles.rating}>{stor || valgt ? vis(r) : ''}</span>
                        </button>
                    );
                })}
            </div>
        </div>
    );
}

const HØYDE = 1060;

function Loddrett({ lag, par, velg, vis }: Linjeprops) {
    const rader = [...lag].reverse();
    const n = rader.length;
    const høy = rader[0]?.[1] ?? 1;
    const lav = rader[n - 1]?.[1] ?? 0;
    const radhøyde = (i: number) => (erStor(i, n) ? 40 : 27);
    const mål = rader.map(([, r]) => 24 + ((høy - r) / (høy - lav || 1)) * 1012);
    const avstand = rader.map((_, i) => (i ? (radhøyde(i - 1) + radhøyde(i)) / 2 : 0));
    const y = spre(mål, avstand, 22, HØYDE - 22);
    const strek = (i: number) => `M12 ${mål[i].toFixed(1)}H38L132 ${y[i].toFixed(1)}`;
    return (
        <div className={styles.loddrett} style={{ height: HØYDE }}>
            <svg viewBox={`0 0 350 ${HØYDE}`} preserveAspectRatio="none" aria-hidden="true">
                <path className={styles.akselinje} d={`M24 0V${HØYDE}`} />
                <path className={styles.strek} d={rader.map((_, i) => strek(i)).join('')} />
                <path
                    className={styles.valgt}
                    d={rader.map(([k], i) => (k === par.home || k === par.away ? strek(i) : '')).join('')}
                />
            </svg>
            {rader.map(([k, r], i) => (
                <button
                    key={k}
                    type="button"
                    onClick={() => velg(k)}
                    aria-label={`${lagNavn(k)}, ${vis(r)}`}
                    aria-pressed={k === par.home || k === par.away}
                    className={`${styles.lagLoddrett} ${erStor(i, n) ? styles.stor : ''}`}
                    style={{ top: y[i] - radhøyde(i) / 2, height: radhøyde(i) }}
                >
                    <span>{k}</span>
                    <span className={styles.rating}>{vis(r)}</span>
                </button>
            ))}
        </div>
    );
}
