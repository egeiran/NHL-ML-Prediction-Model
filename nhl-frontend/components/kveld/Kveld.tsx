'use client';

import { useEffect, useLayoutEffect, useRef, useState } from 'react';
import Link from 'next/link';
import { Hero } from '@/components/ui/Hero';
import { Tilstand } from '@/components/ui/Tilstand';
import { Valgrad } from '@/components/ui/Valgrad';
import { dagMåned, klokke, kveldEtikett, nf, odds, pc, tallord } from '@/lib/format';
import {
    erSnart,
    favoritt,
    kveldslinje,
    lagPåSide,
    nesteKveld,
    prosenter,
    sammenlignbare,
    sikreste,
    uenige,
    type Kveld as Kveldsdata,
} from '@/lib/prognoser';
import { lagNavn } from '@/lib/teams';
import { useData } from '@/lib/use-data';
import type { BacktestData, Prognose, Side, Spill, TreffData } from '@/types';
import { MASKE } from './maske';
import { startOvergang } from './overgang';
import styles from './Kveld.module.css';

/** Flere kamper enn dette gir lave rader. */
const MANGE = 6;

export function Kveld() {
    const prognoser = useData('prognoser');
    const treff = useData('treff');
    const backtest = useData('backtest');
    const portefolje = useData('portefolje');
    const [nå] = useState(() => Date.now());

    const rot = useRef<HTMLDivElement>(null);
    const maske = useRef<HTMLDivElement>(null);
    const kamperRef = useRef<HTMLElement>(null);
    const sti = useRef<SVGPathElement>(null);
    const lerret = useRef<HTMLCanvasElement>(null);
    const rute = useRef<HTMLDivElement>(null);
    const tall = useRef<HTMLSpanElement>(null);
    const [start, setStart] = useState<number>();

    const data = prognoser.data;
    const klar = data !== null && (treff.data !== null || treff.feil);
    const kveld = data ? nesteKveld(data.upcoming, data.next_days, nå) : null;
    const ferdige = data ? sammenlignbare(data.rows) : [];

    // Linja starter rett under haka på masken.
    useLayoutEffect(() => {
        const r = rot.current;
        if (!klar || !r) return;
        const mål = () => {
            const m = maske.current?.getBoundingClientRect();
            const l = sti.current?.ownerSVGElement?.getBoundingClientRect();
            if (!m || !l?.width) return;
            const hake = m.left + MASKE[0][0] * m.width - l.left;
            setStart(Math.round(Math.max(2, Math.min(98, (100 * hake) / l.width)) * 10) / 10);
        };
        mål();
        const observatør = new ResizeObserver(mål);
        observatør.observe(r);
        return () => observatør.disconnect();
    }, [klar]);

    useEffect(() => {
        if (!klar || !rot.current || !maske.current || !lerret.current) return;
        return startOvergang({
            rot: rot.current,
            maske: maske.current,
            lerret: lerret.current,
            sti: sti.current,
            kamper: kamperRef.current,
            rute: rute.current,
            tall: tall.current,
            tom: styles.tom,
            fylt: styles.fylt,
        });
    }, [klar]);

    if (!data || !kveld || !klar) return <Tilstand feil={prognoser.feil} provIgjen={prognoser.provIgjen} />;

    const { kamper } = kveld;
    const spill = new Map(
        (portefolje.data?.bets ?? [])
            .filter((s) => s.status === 'pending' && s.game_id)
            .map((s) => [s.game_id as string, s]),
    );
    const antallSpill = kamper.filter((k) => spill.has(k.game_id)).length;
    const beste = sikreste(kamper);

    return (
        <div ref={rot} className={styles.rot}>
            <Hero
                høy
                tittel={beste ? `${lagNavn(favoritt(beste).lag)} vinner.` : 'En modell som tipper NHL.'}
                stort={beste ? `${favoritt(beste).prosent} %` : null}
                tekst={`${beste ? 'En modell som tipper NHL-kamper. ' : ''}${undertekst(kveld, antallSpill, nå)}`}
                høyre={
                    <div
                        ref={maske}
                        role="img"
                        aria-label="Keepermaske tegnet av prikker"
                        className={styles.maske}
                    >
                        {MASKE.map(([x, y], i) => (
                            <span key={i} style={{ left: `${x * 100}%`, top: `${y * 100}%` }} />
                        ))}
                    </div>
                }
            />
            {kamper.length ? (
                <section ref={kamperRef} aria-label="Kveldens kamper" className={styles.kamper}>
                    {kamper.map((k) => (
                        <Kamprad key={k.game_id} kamp={k} spill={spill.get(k.game_id)} mange={kamper.length > MANGE} />
                    ))}
                    <Linje kamper={kamper} start={start} stiRef={sti} />
                </section>
            ) : null}
            <canvas ref={lerret} aria-hidden="true" className={styles.lerret} />
            {treff.data && ferdige.length ? (
                <Sesongen
                    rader={ferdige}
                    treff={treff.data}
                    backtest={backtest.data}
                    ruteRef={rute}
                    tallRef={tall}
                />
            ) : null}
        </div>
    );
}

function antallKamper(n: number): string {
    return `${n} ${n === 1 ? 'kamp' : 'kamper'}`;
}

function undertekst({ kamper, antall, ...kveld }: Kveldsdata, spill: number, nå: number): string {
    if (!kveld.siste) return 'Ingen kamper den neste uka.';
    const når = kveldEtikett(kveld.siste);
    const medSpill = spill ? `, ${tallord(spill)} spill over terskel` : '';
    if (kamper.length === antall) return `${antallKamper(antall)} ${når}${medSpill}.`;
    if (kamper.length) return `Prognose for ${kamper.length} av ${antallKamper(antall)} ${når}${medSpill}.`;
    return erSnart({ kamper, antall, ...kveld }, nå)
        ? `${antallKamper(antall)} ${når}. Prognosene er ikke klare ennå.`
        : `Ingen kamper i natt. Neste: ${antallKamper(antall)} ${når}.`;
}

/* -------------------------------------------------------------------------- */

function Kamprad({ kamp, spill, mange }: { kamp: Prognose; spill?: Spill; mange: boolean }) {
    const p = prosenter(kamp);
    const hjemmeFavoritt = kamp.pick === 'home';
    // Et spill over terskel sier mer enn at de peker på hvert sitt lag.
    const markedet = !spill && uenige([kamp]).length ? lagPåSide(kamp, kamp.nt_pick!) : null;
    return (
        <Link
            href={`/kamp?id=${kamp.game_id}`}
            aria-label={`${lagNavn(kamp.home)} hjemme mot ${lagNavn(kamp.away)}${
                markedet ? `, Norsk Tipping tror ${lagNavn(markedet)}` : ''
            }, åpne kampanalyse`}
            className={`kant ${styles.rad} ${mange ? styles.lav : ''}`}
        >
            <span className={`${styles.lag} ${hjemmeFavoritt ? styles.favoritt : ''}`}>
                <span className={`bred ${styles.forkortelse}`}>{kamp.home}</span>
                <span className={styles.prosent}>{p.home} %</span>
            </span>
            <span className={`${styles.lag} ${hjemmeFavoritt ? '' : styles.favoritt}`}>
                <span className={styles.prosent}>{p.away} %</span>
                <span className={`bred ${styles.forkortelse}`}>{kamp.away}</span>
            </span>
            <span className={styles.tid}>
                {klokke(kamp.start_time)}
                {spill ? (
                    <span className={styles.spill}>
                        <span className={styles.lang}>
                            Spill over terskel: {utfall(spill, kamp)} etter 60 minutter, odds {odds(spill.odds)}
                        </span>
                        <span className={styles.kort}>
                            Spill: {utfall(spill, kamp)} {odds(spill.odds)}
                        </span>
                    </span>
                ) : null}
                {markedet ? (
                    <span className={styles.uenig}>
                        <span className={styles.lang}>Norsk Tipping</span>
                        <span className={styles.kort}>NT</span> tror {markedet}
                    </span>
                ) : null}
            </span>
        </Link>
    );
}

function utfall(spill: Spill, kamp: Prognose): string {
    if (spill.selection === 'draw') return 'uavgjort';
    return spill.selection === 'home' ? kamp.home : kamp.away;
}

function Linje({
    kamper,
    start,
    stiRef,
}: {
    kamper: readonly Prognose[];
    start?: number;
    stiRef: React.RefObject<SVGPathElement | null>;
}) {
    const radHøyde = kamper.length > MANGE ? 92 : 190;
    const { sti, høyde } = kveldslinje(
        kamper.map((k) => prosenter(k).away),
        radHøyde,
        110,
        start,
    );
    return (
        <svg viewBox={`0 0 100 ${høyde}`} preserveAspectRatio="none" aria-hidden="true" className={styles.linje}>
            <path ref={stiRef} d={sti} vectorEffect="non-scaling-stroke" />
        </svg>
    );
}

/* -------------------------------------------------------------------------- */

type Hvem = 'model' | 'nt' | 'home';

function Sesongen({
    rader,
    treff,
    backtest,
    ruteRef,
    tallRef,
}: {
    rader: readonly Prognose[];
    treff: TreffData;
    backtest: BacktestData | null;
    ruteRef: React.RefObject<HTMLDivElement | null>;
    tallRef: React.RefObject<HTMLSpanElement | null>;
}) {
    const [hvem, setHvem] = useState<Hvem>('model');
    const { same } = treff;
    const fasit = `${same[hvem].hits} av ${same.n}`;
    const valgt = (r: Prognose): Side | null => (hvem === 'model' ? r.pick : hvem === 'nt' ? r.nt_pick : 'home');
    return (
        <section className={`kant pa-mork ${styles.sesong}`}>
            <div className={styles.sesongTopp}>
                {/* Tallet teller opp mens prikkene lander (`overgang.ts`). Skjermlesere får fasiten. */}
                <h2 className="bred hstor" aria-label={fasit}>
                    <span ref={tallRef} aria-hidden="true" data-fasit={fasit}>
                        {fasit}
                    </span>
                </h2>
                <Valgrad
                    etikett="Riktige vinnere i år"
                    mørk
                    aktiv={hvem}
                    velg={setHvem}
                    valg={[
                        { verdi: 'model', navn: 'Modellen', tall: nf(same.model.hits) },
                        { verdi: 'nt', navn: 'Norsk Tipping', tall: nf(same.nt.hits) },
                        { verdi: 'home', navn: 'Hjemmelaget', tall: nf(same.home.hits) },
                    ]}
                />
            </div>
            <div
                ref={ruteRef}
                role="img"
                aria-label={`${same.n} prikker, ${same[hvem].hits} er fylt: kampene der vinneren ble truffet`}
                className={`${styles.rute} ${rader.length > 900 ? styles.tettest : rader.length > 560 ? styles.tett : ''}`}
            >
                {rader.map((r) => {
                    const riktig = valgt(r) === r.winner;
                    return (
                        <span
                            key={r.game_id}
                            title={`${r.home} ${r.home_goals}–${r.away_goals} ${r.away}, ${dagMåned(r.start_time)}: ${
                                riktig ? 'traff' : 'bom'
                            }`}
                            className={riktig ? styles.fylt : ''}
                        />
                    );
                })}
            </div>
            <p className={styles.sesongTekst}>
                Riktige vinnere i år, medregnet overtid
                {same.n < treff.coverage.predicted
                    ? `, i de ${same.n} kampene der Norsk Tipping hadde en favoritt.`
                    : '.'}
                {backtest
                    ? ` Backtest på ${nf(backtest.n)} historiske kamper: ${pc(backtest.model_hits / backtest.n)}, mot ${pc(
                          backtest.home_hits / backtest.n,
                      )} for hjemmelaget.`
                    : ''}
            </p>
        </section>
    );
}

