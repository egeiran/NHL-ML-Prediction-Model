'use client';

import Link from 'next/link';
import { useRouter, useSearchParams } from 'next/navigation';
import { useEffect, useState } from 'react';
import { Hero } from '@/components/ui/Hero';
import { Prikk } from '@/components/ui/Prikk';
import { Tilstand } from '@/components/ui/Tilstand';
import { Valgrad } from '@/components/ui/Valgrad';
import { dagMåned, klokke, kveldEtikett, nf, sgnRaw } from '@/lib/format';
import { favoritt, kampeneTil, lagPåSide, nesteKveld, settFra, traff } from '@/lib/prognoser';
import { LAG, lagNavn } from '@/lib/teams';
import { useData } from '@/lib/use-data';
import type { EloData, Prognose, Ratinger, Side } from '@/types';
import styles from './Kamp.module.css';

/** Kampanalysen: `/kamp?id=2026020446`. Uten id vises kveldens første kamp. */
export function Kamp() {
    const router = useRouter();
    const søk = useSearchParams();
    const { data, feil, provIgjen } = useData('prognoser');
    const elo = useData('elo');
    const [nå] = useState(() => Date.now());

    // Gamle lenker hadde lagene i adressen. Det bor på Modellen nå.
    const gammel = søk.get('hjemme') && søk.get('borte') && !søk.get('id');
    useEffect(() => {
        if (gammel) {
            const par = new URLSearchParams({ hjemme: søk.get('hjemme') ?? '', borte: søk.get('borte') ?? '' });
            router.replace(`/modellen?${par}#elo`);
        }
    }, [gammel, router, søk]);

    if (!data || gammel) return <Tilstand feil={feil} provIgjen={provIgjen} />;

    const { kamper } = nesteKveld(data.upcoming, data.next_days, nå);
    const id = søk.get('id');
    const kamp = id ? [...data.upcoming, ...data.rows].find((k) => k.game_id === id) : kamper[0];
    if (!kamp) {
        return (
            <Hero
                tittel={id ? 'Fant ikke kampen.' : 'Ingen prognoser akkurat nå.'}
                tekst={<Link href="/modellen#elo">Sett to lag mot hverandre</Link>}
            />
        );
    }
    const iKveld = kamper.some((k) => k.game_id === kamp.game_id);
    return (
        <>
            <div className={`kant ${styles.faner}`}>
                {iKveld ? (
                    <Valgrad
                        etikett="Kveldens kamper"
                        aktiv={kamp.game_id}
                        velg={(valgt) => router.replace(`/kamp?id=${valgt}`, { scroll: false })}
                        valg={kamper.map((k) => ({ verdi: k.game_id, navn: `${k.home}–${k.away}` }))}
                    />
                ) : (
                    <Link href="/">Kveldens kamper</Link>
                )}
                <Link href={`/modellen?hjemme=${kamp.home}&borte=${kamp.away}#elo`}>
                    Sett to andre lag mot hverandre
                </Link>
            </div>
            {kamp.winner ? <Fasit kamp={kamp} vinner={kamp.winner} /> : <Svar kamp={kamp} />}
            <Etter60 kamp={kamp} />
            {/* Ratingene er dagens, så de vises ikke på en ferdig kamp. */}
            {kamp.final ? null : (
                <Styrke kamp={kamp} ratinger={kamp.model === 'A7' ? (data.ratings ?? null) : null} elo={elo.data} />
            )}
            <Lagtreff kamp={kamp} rader={data.rows} />
        </>
    );
}

/** En ferdig kamp. Lenken skal vise samme kamp dagen etter. */
function Fasit({ kamp, vinner }: { kamp: Prognose; vinner: Side }) {
    const f = favoritt(kamp);
    const [vant, tapte] =
        vinner === 'home' ? [kamp.home_goals, kamp.away_goals] : [kamp.away_goals, kamp.home_goals];
    const m1 = kamp.model === 'A7' ? settFra(kamp, 'M1') : null;
    const gammel = m1 && favoritt(m1);
    const ekstra =
        kamp.decided_in === 'OT' ? ' på overtid' : kamp.decided_in === 'SO' ? ' på straffer' : '';
    return (
        <Hero
            tittel={`${lagNavn(lagPåSide(kamp, vinner))} vant ${vant}–${tapte}.`}
            stort={`${f.lag} ${f.prosent} %`}
            tekst={`${lagNavn(kamp.home)} hjemme mot ${lagNavn(kamp.away)}, ${kveldEtikett(kamp.start_time)}${
                ekstra ? `, avgjort${ekstra}` : ''
            }. Modellen ga ${lagNavn(f.lag)} ${f.prosent} %, og ${traff(kamp) ? 'traff' : 'bommet'}.${
                gammel ? ` Forrige modell, Elo, ga ${lagNavn(gammel.lag)} ${gammel.prosent} %.` : ''
            }`}
        />
    );
}

function Svar({ kamp }: { kamp: Prognose }) {
    const f = favoritt(kamp);
    return (
        <Hero
            tittel={`${lagNavn(f.lag)} vinner.`}
            stort={`${f.prosent} %`}
            tekst={`${lagNavn(kamp.home)} hjemme mot ${lagNavn(kamp.away)}, ${kveldEtikett(
                kamp.start_time,
            )} kl. ${klokke(kamp.start_time)}. Sjansen gjelder medregnet overtid.`}
        />
    );
}

/** Tre hele prosenter som summerer til 100. */
function treprosent(k: Prognose): [number, number, number] {
    const home = Math.round(k.p_home * 100);
    const away = Math.round(k.p_away * 100);
    return [home, 100 - home - away, away];
}

function Etter60({ kamp }: { kamp: Prognose }) {
    const [home, ot, away] = treprosent(kamp);
    const hjemmeFavoritt = kamp.pick === 'home';
    return (
        <section aria-label="Etter 60 minutter" className={styles.etter60}>
            <div className={`kant ${styles.lagene}`}>
                <span className={`bred ${hjemmeFavoritt ? styles.favoritt : ''}`}>{kamp.home}</span>
                <span className={`bred ${hjemmeFavoritt ? '' : styles.favoritt}`}>{kamp.away}</span>
            </div>
            <div className={styles.linje} aria-hidden="true">
                <span style={{ left: `${home}%` }} />
                <span style={{ left: `${home + ot}%` }} />
            </div>
            <div className={styles.andeler}>
                <span style={{ width: `${home}%` }}>
                    <strong>{home} %</strong>
                    <br />
                    {kamp.home} etter 60 minutter
                </span>
                <span>
                    <strong>{ot} %</strong>
                    <br />
                    Overtid
                </span>
                <span style={{ width: `${away}%` }}>
                    <strong>{away} %</strong>
                    <br />
                    {kamp.away} etter 60 minutter
                </span>
            </div>
        </section>
    );
}

function iGår(k: Prognose): string | null {
    if (k.home_b2b === null || k.away_b2b === null) return null;
    if (k.home_b2b && k.away_b2b) return 'Begge lagene spilte i går.';
    if (k.home_b2b) return `${lagNavn(k.home)} spilte i går.`;
    if (k.away_b2b) return `${lagNavn(k.away)} spilte i går.`;
    return 'Ingen av lagene spilte i går.';
}

/** Lagene på modellens to ratinger, eller på Elo i filer fra før A7. */
function Styrke({ kamp, ratinger, elo }: { kamp: Prognose; ratinger: Ratinger | null; elo: EloData | null }) {
    const mål = (v: number) => `${sgnRaw(v, 1)}`;
    const skudd = (v: number) => `${nf(50 + v, 0)} %`;
    const m1 = kamp.model === 'A7' ? settFra(kamp, 'M1') : null;
    const f = m1 && favoritt(m1);
    if (!ratinger && !elo) return null;
    return (
        <section className={`kant ${styles.styrke}`}>
            {ratinger ? (
                <>
                    <Akse
                        tittel="Mål per kamp"
                        kamp={kamp}
                        verdier={Object.entries(ratinger.teams).map(([k, t]) => [k, t.goals])}
                        vis={mål}
                    />
                    <Akse
                        tittel="Andel av skuddene"
                        kamp={kamp}
                        verdier={Object.entries(ratinger.teams).map(([k, t]) => [k, t.shots])}
                        vis={skudd}
                    />
                </>
            ) : elo ? (
                <Akse
                    tittel="Elo"
                    kamp={kamp}
                    verdier={Object.entries(elo.ratings).filter(([k]) => k in LAG)}
                    vis={(v) => String(Math.round(v))}
                />
            ) : null}
            <p>
                {iGår(kamp)} {ratinger ? 'Målforskjell og skudd er justert for motstanderne.' : null}
                {f ? ` Forrige modell, Elo, gir ${lagNavn(f.lag)} ${f.prosent} %.` : null}
            </p>
        </section>
    );
}

function Akse({
    tittel,
    kamp,
    verdier,
    vis,
}: {
    tittel: string;
    kamp: Prognose;
    verdier: readonly (readonly [string, number])[];
    vis: (v: number) => string;
}) {
    const alle = verdier.map(([, v]) => v);
    const lav = Math.min(...alle);
    const høy = Math.max(...alle);
    const x = (v: number) => ((v - lav) / (høy - lav || 1)) * 1000;
    const home = verdier.find(([k]) => k === kamp.home)?.[1];
    const away = verdier.find(([k]) => k === kamp.away)?.[1];
    if (home === undefined || away === undefined) return null;
    return (
        <div className={styles.akse}>
            <h2 className="bred h3">
                {tittel}: {vis(home)} mot {vis(away)}
            </h2>
            <div className={styles.elolinje} aria-hidden="true">
                <svg viewBox="0 0 1000 80" preserveAspectRatio="none">
                    <path className={styles.akselinje} d="M0 40H1000" />
                    <path className={styles.strek} d={alle.map((v) => `M${x(v).toFixed(1)} 22V58`).join('')} />
                    <path className={styles.valgt} d={`M${x(home)} 12V68M${x(away)} 12V68`} />
                </svg>
                <span style={{ left: `${x(home) / 10}%` }}>{kamp.home}</span>
                <span style={{ left: `${x(away) / 10}%` }}>{kamp.away}</span>
            </div>
        </div>
    );
}

function Lagtreff({ kamp, rader }: { kamp: Prognose; rader: readonly Prognose[] }) {
    return (
        <section className={`kant ${styles.lagtreff}`}>
            {[kamp.home, kamp.away].map((lag) => {
                const egne = kampeneTil(rader, lag);
                return (
                    <div key={lag}>
                        <h2 className="bred h3">
                            {lag} {egne.filter(traff).length} av {egne.length}
                        </h2>
                        <div className={styles.prikker}>
                            {egne.map((r) => (
                                <Prikk
                                    key={r.game_id}
                                    fylt={traff(r)}
                                    tittel={`${r.home} ${r.home_goals}–${r.away_goals} ${r.away}, ${dagMåned(
                                        r.start_time,
                                    )}: ${traff(r) ? 'traff' : 'bom'}`}
                                    className={styles.prikk}
                                />
                            ))}
                        </div>
                    </div>
                );
            })}
            <p>Så ofte har modellen truffet vinneren i kampene til hvert lag i år.</p>
        </section>
    );
}
