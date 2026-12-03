'use client';

import { useMemo, useRef, useState, type ReactNode } from 'react';
import { Hero } from '@/components/ui/Hero';
import { Prikk } from '@/components/ui/Prikk';
import { Knapp, Tilstand } from '@/components/ui/Tilstand';
import { Valgrad } from '@/components/ui/Valgrad';
import { dagMåned, ds, kveldEtikett, nf } from '@/lib/format';
import {
    andel,
    bytteIndekser,
    favoritt,
    filtrer,
    forlop,
    lagPåSide,
    linje,
    sammenlignbare,
    sisteKveld,
    skala,
    traff,
    uenige,
    type Filter,
} from '@/lib/prognoser';
import { useData } from '@/lib/use-data';
import { klipp, useTegning } from '@/lib/use-tegning';
import type { Modellbytte, Prognose, TreffData } from '@/types';
import { resultat } from './resultat';
import styles from './Resultater.module.css';

/** Kurvene starter her. De første kampene svinger for mye til å si noe. */
const START = 40;
const FØRST_VIST = 12;

export function Prognoser({ bryter }: { bryter: ReactNode }) {
    const prognoser = useData('prognoser');
    const treff = useData('treff');
    if (!prognoser.data || !treff.data) {
        return (
            <>
                <Tilstand
                    feil={prognoser.feil || treff.feil}
                    provIgjen={() => {
                        prognoser.provIgjen();
                        treff.provIgjen();
                    }}
                />
                {bryter}
            </>
        );
    }
    const { rows, season } = prognoser.data;
    if (!rows.length) {
        return (
            <>
                <Hero tittel="Ingen resultater ennå." tekst="Den første prognosen er ikke avgjort." />
                {bryter}
            </>
        );
    }
    return (
        <>
            <SisteKveld rader={rows} treff={treff.data} />
            {bryter}
            <Sesongen rader={sammenlignbare(rows)} bytter={treff.data.model_changes ?? []} />
            <Liste rader={rows} treff={treff.data} sesong={season} />
        </>
    );
}

/* -------------------------------------------------------------------------- */

function SisteKveld({ rader, treff }: { rader: readonly Prognose[]; treff: TreffData }) {
    const kveld = sisteKveld(rader);
    const siste = kveld[kveld.length - 1];
    const { finished, predicted } = treff.coverage;
    return (
        <Hero
            tittel={`${dagMåned(siste.start_time)}.`}
            stort={`${kveld.filter(traff).length} av ${kveld.length}`}
            tekst={`Riktige vinnere ${kveldEtikett(siste.start_time)}, medregnet overtid. ${
                predicted < finished
                    ? `${predicted} av ${finished} spilte kamper i år har prognose.`
                    : `Alle ${finished} spilte kamper i år har prognose.`
            }`}
            høyre={
                <ul className={`${styles.kveld} ${kveld.length > 8 ? styles.kveldMange : ''}`}>
                    {kveld.map((k) => {
                        const f = favoritt(k);
                        return (
                            <li key={k.game_id}>
                                <Prikk fylt={traff(k)} className={styles.stor} />
                                <span>
                                    <strong>
                                        {f.lag} {f.prosent} %
                                    </strong>
                                    <br />
                                    {k.home}–{k.away}
                                    <br />
                                    {k.home_goals}–{k.away_goals}
                                    <span className={styles.skjult}>{traff(k) ? ', traff' : ', bom'}</span>
                                </span>
                            </li>
                        );
                    })}
                </ul>
            }
        />
    );
}

/* -------------------------------------------------------------------------- */

const SERIER = [
    { nøkkel: 'model', navn: 'Modellen', klasse: styles.modell },
    { nøkkel: 'nt', navn: 'Norsk Tipping', klasse: styles.nt },
    { nøkkel: 'home', navn: 'Hjemmelaget', klasse: styles.hjemme },
] as const;

function Sesongen({ rader, bytter }: { rader: readonly Prognose[]; bytter: readonly Modellbytte[] }) {
    const n = rader.length;
    const f = useMemo(() => forlop(rader), [rader]);
    const { min, maks } = skala(f, START - 1);
    const stier = useMemo(
        () =>
            [...SERIER].reverse().map((s) => ({
                nøkkel: s.nøkkel,
                klasse: s.klasse,
                d: linje(f[s.nøkkel].map((_, k) => andel(f[s.nøkkel], k)).slice(START - 1), 1000, 400, min, maks),
            })),
        [f, min, maks],
    );
    const [kamp, setKamp] = useState(n);
    const kurve = useRef<HTMLDivElement>(null);
    const { tegnet, fullfør } = useTegning(kurve);
    if (n <= START) return null;

    // Tallene følger spissen mens kurvene tegnes.
    const i = (tegnet < 1 ? START + Math.round(tegnet * (n - START)) : Math.min(kamp, n)) - 1;
    const sett = (v: number) => {
        fullfør();
        setKamp(Math.max(START, Math.min(n, v)));
    };
    const y = (v: number) => 100 - ((v - min) / (maks - min)) * 100;
    const streker: number[] = [];
    for (let v = Math.ceil((min + 1) / 10) * 10; v < maks; v += 10) streker.push(v);
    const xFor = (kamp: number) => ((kamp - START) / (n - START)) * 1000;
    const x = xFor(i + 1);
    const byttet = bytteIndekser(rader, bytter).filter((k) => k > START);

    return (
        <section aria-label="Sesongen" className={styles.sesong}>
            <div className={`kant ${styles.tallrad}`}>
                {SERIER.map((s) => (
                    <div key={s.nøkkel} className={`${styles.tallgruppe} ${s.klasse}`}>
                        <span className={`bred ${styles.tall}`}>{nf(andel(f[s.nøkkel], i), 1)} %</span>
                        <span>
                            <span aria-hidden="true" className={styles.nøkkel} />
                            {s.navn}, {f[s.nøkkel][i]} av {i + 1}
                        </span>
                    </div>
                ))}
                <span className={styles.tidspunkt}>
                    {i + 1 < n ? `Til og med ${dagMåned(rader[i].start_time)}` : 'Hele sesongen så langt'}
                </span>
            </div>
            <div ref={kurve} className={styles.kurve}>
                <svg viewBox="0 0 1000 400" preserveAspectRatio="none" aria-hidden="true">
                    {streker.map((v) => (
                        <path key={v} className={styles.strek} d={`M0 ${y(v) * 4}H1000`} />
                    ))}
                </svg>
                {streker.map((v) => (
                    <span key={v} aria-hidden="true" className={styles.akse} style={{ top: `${y(v)}%` }}>
                        {v} %
                    </span>
                ))}
                <div
                    className={styles.felt}
                    style={{ clipPath: klipp(tegnet) }}
                    onPointerMove={(e) => {
                        // Musa kan ligge over kurven mens den tegnes.
                        if (tegnet < 1) return;
                        const r = e.currentTarget.getBoundingClientRect();
                        sett(START + Math.round(((e.clientX - r.left) / r.width) * (n - START)));
                    }}
                    onPointerLeave={() => setKamp(n)}
                >
                    <svg
                        viewBox="0 0 1000 400"
                        preserveAspectRatio="none"
                        role="img"
                        aria-label={`Andel riktige vinnere gjennom sesongen. ${SERIER.map(
                            (s) => `${s.navn} står på ${nf(andel(f[s.nøkkel], n - 1), 1)} prosent`,
                        ).join(', ')}.`}
                    >
                        {byttet.map((k) => (
                            <path key={k} className={styles.bytte} d={`M${xFor(k).toFixed(1)} 0V400`} />
                        ))}
                        {stier.map((s) => (
                            <path key={s.nøkkel} className={s.klasse} d={s.d} />
                        ))}
                        {tegnet === 1 && i + 1 < n ? (
                            <path className={styles.markør} d={`M${x.toFixed(1)} 0V400`} />
                        ) : null}
                    </svg>
                </div>
            </div>
            <p className={`kant ${styles.kurvenote}`}>
                Andel riktige vinnere fra kamp {START}, i kampene der Norsk Tipping hadde en favoritt. Skalaen går fra {min} til {maks} %.
                {byttet.length
                    ? ` Stiplet der modellen ble byttet: ${bytter
                          .filter((b) => byttet.includes(rader.findIndex((r) => r.date >= b.date)))
                          .map((b) => dagMåned(b.date))
                          .join(' og ')}.`
                    : ''}
            </p>
            <label className={`kant ${styles.skyver}`}>
                Etter kamp
                <input type="range" min={START} max={n} value={i + 1} onChange={(e) => sett(Number(e.target.value))} />
            </label>
        </section>
    );
}

/* -------------------------------------------------------------------------- */

function Liste({ rader, treff, sesong }: { rader: readonly Prognose[]; treff: TreffData; sesong: string }) {
    const [filter, setFilter] = useState<Filter>('alle');
    const [vist, setVist] = useState(FØRST_VIST);
    const utvalg = useMemo(() => filtrer(rader, filter).reverse(), [rader, filter]);
    const riktige = rader.filter(traff).length;
    const { same } = treff;

    const forklaring: Record<Filter, string> = {
        alle:
            same.n < rader.length
                ? `Modellen traff ${riktige} av ${rader.length}. I de ${same.n} kampene der Norsk Tipping hadde en favoritt, traff modellen ${same.model.hits} og Norsk Tipping ${same.nt.hits}.`
                : `Riktige vinnere: modellen ${same.model.hits}, Norsk Tipping ${same.nt.hits}.`,
        traff: 'Laget modellen pekte på, vant.',
        bom: 'Det andre laget vant.',
        uenig: `De pekte på hvert sitt lag. Modellen hadde rett i ${same.disagree.model.hits}.`,
    };

    return (
        <section aria-label={`Prognosene i ${sesong}`} className={`kant ${styles.liste}`}>
            <Valgrad
                etikett="Filter"
                aktiv={filter}
                velg={(v) => {
                    setFilter(v);
                    setVist(FØRST_VIST);
                }}
                valg={[
                    { verdi: 'alle', navn: 'Alle', tall: nf(rader.length) },
                    { verdi: 'traff', navn: 'Traff', tall: nf(riktige) },
                    { verdi: 'bom', navn: 'Bom', tall: nf(rader.length - riktige) },
                    { verdi: 'uenig', navn: 'Uenig med Norsk Tipping', tall: nf(uenige(rader).length) },
                ]}
            />
            <p>{forklaring[filter]}</p>
            <ul>
                {utvalg.slice(0, vist).map((r) => {
                    const f = favoritt(r);
                    return (
                        <li key={r.game_id} className={styles.rad}>
                            <Prikk fylt={traff(r)} />
                            <span className={styles.dato}>{ds(r.start_time)}</span>
                            <span className={styles.kamp}>{resultat(r.home, r.away, r)}</span>
                            <span className={styles.kol190}>
                                Modellen: <strong>{f.lag}</strong>, {f.prosent} %
                            </span>
                            <span className={styles.kol170}>
                                Norsk Tipping: {r.nt_pick ? lagPåSide(r, r.nt_pick) : 'ingen'}
                            </span>
                            <span className={styles.kol110}>
                                Vant: <strong>{r.winner ? lagPåSide(r, r.winner) : ''}</strong>
                            </span>
                            <strong className={styles.kol52}>{traff(r) ? 'Traff' : 'Bom'}</strong>
                        </li>
                    );
                })}
            </ul>
            {utvalg.length > vist ? <Knapp onClick={() => setVist(vist + 20)}>Vis 20 til</Knapp> : null}
        </section>
    );
}
