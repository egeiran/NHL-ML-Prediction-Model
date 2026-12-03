'use client';

import { useState, type ReactNode } from 'react';
import { Hero } from '@/components/ui/Hero';
import { Valgrad } from '@/components/ui/Valgrad';
import { kveldEtikett } from '@/lib/format';
import { favoritt, nesteKveld, regnestykke, settFra, sikreste, type Aktiv, type Steg } from '@/lib/prognoser';
import { lagNavn } from '@/lib/teams';
import type { PrognoseData } from '@/types';
import styles from './Modellen.module.css';

/** Regnestykket bak en av kveldens prognoser, eller et eksempel når ingen er klare. */
export function Topp({
    prognoser,
    modell,
    velger,
}: {
    prognoser: PrognoseData;
    modell: Aktiv;
    /** Valget mellom modellene. Tomt før det er to å velge mellom. */
    velger: ReactNode;
}) {
    const [nå] = useState(() => Date.now());
    const [valgt, setValgt] = useState<string | null>(null);
    const kveld = nesteKveld(prognoser.upcoming, prognoser.next_days, nå);
    const kamper = kveld.kamper.flatMap((k) => {
        const sett = settFra(k, modell);
        return sett?.steps ? [sett] : [];
    });
    // Samme kamp når modellen byttes.
    const først = sikreste(kveld.kamper)?.game_id;
    const kamp =
        kamper.find((k) => k.game_id === valgt) ?? kamper.find((k) => k.game_id === først) ?? sikreste(kamper);

    if (!kamp?.steps) {
        const eksempel = modell === 'M1' && prognoser.model ? prognoser.example_m1 : prognoser.example;
        const steg = eksempel
            ? regnestykke(eksempel, 'home', { home: 'Hjemmelaget', away: 'Bortelaget' })
            : null;
        return (
            <>
                <Hero
                    tittel="Slik regner den"
                    stort={steg ? `${steg[steg.length - 1].nivå} %` : null}
                    tekst={
                        steg
                            ? 'Et eksempel: Et lag på hjemmebane møter et svakere lag som spilte i går.'
                            : 'Modellen starter på 50 % og flytter seg for hver ting den vet.'
                    }
                    høyre={steg ? <Linje steg={steg} /> : null}
                />
                {velger ? <div className={`kant ${styles.kampvalg}`}>{velger}</div> : null}
            </>
        );
    }

    const { lag, prosent } = favoritt(kamp);
    return (
        <>
            <Hero
                tittel={`Slik blir ${lag}`}
                stort={`${prosent} %`}
                tekst={`${lagNavn(kamp.home)} hjemme mot ${lagNavn(kamp.away)}, ${kveldEtikett(
                    kamp.start_time,
                )}. Modellen starter på 50 og flytter seg for hver ting den vet.`}
                høyre={<Linje steg={regnestykke(kamp.steps, kamp.pick, kamp)} />}
            />
            <div className={`kant ${styles.kampvalg}`}>
                {velger}
                {kamper.length > 1 ? (
                    <Valgrad
                        etikett="Velg kamp"
                        aktiv={kamp.game_id}
                        velg={setValgt}
                        valg={kamper.map((k) => ({ verdi: k.game_id, navn: `${k.home}–${k.away}` }))}
                    />
                ) : null}
            </div>
        </>
    );
}

const RAD = 140;
const TOPP = 30;

function Linje({ steg }: { steg: readonly Steg[] }) {
    const høyest = Math.max(80, ...steg.map((s) => s.nivå + 2));
    const x = (nivå: number) => Math.round(30 + ((nivå - 40) / (høyest - 40)) * 440);
    const y = (i: number) => TOPP + i * RAD;
    let sti = `M${x(steg[0].nivå)} 0`;
    let [px, py] = [x(steg[0].nivå), 0];
    steg.forEach((s, i) => {
        const midt = (py + y(i)) / 2;
        sti += ` C${px} ${midt} ${x(s.nivå)} ${midt} ${x(s.nivå)} ${y(i)}`;
        [px, py] = [x(s.nivå), y(i)];
    });
    const tall = (s: Steg, i: number) =>
        i === 0 ? `${s.nivå} %` : s.endring > 0 ? `+${s.endring}` : s.endring < 0 ? `−${-s.endring}` : '0';
    const siste = steg.length - 1;
    return (
        <svg
            viewBox={`0 0 720 ${y(siste) + 32}`}
            role="img"
            aria-label={`${steg.map((s, i) => `${s.navn}: ${tall(s, i)}`).join('. ')}. Til sammen ${steg[siste].nivå} prosent.`}
            className={styles.regnestykke}
        >
            <path d={sti} />
            {steg.map((s, i) => {
                // På mobil er skriften større, så teksten står på den siden det er plass.
                const bredde = 34 + 17 * s.navn.length;
                const snu = x(s.nivå) + bredde > 720 && x(s.nivå) > 360;
                return (
                    <g key={i}>
                        <circle cx={x(s.nivå)} cy={y(i)} r={i === siste ? 14 : 9} />
                        <g className={styles.bredTekst}>
                            <text x={x(s.nivå) + 34} y={y(i) + 2}>{tall(s, i)}</text>
                            <text x={x(s.nivå) + 34} y={y(i) + 30} className={styles.navn}>{s.navn}</text>
                        </g>
                        <g className={styles.smalTekst} textAnchor={snu ? 'end' : 'start'}>
                            <text x={x(s.nivå) + (snu ? -34 : 34)} y={y(i) + 4}>{tall(s, i)}</text>
                            <text x={x(s.nivå) + (snu ? -34 : 34)} y={y(i) + 44} className={styles.navn}>{s.navn}</text>
                        </g>
                    </g>
                );
            })}
        </svg>
    );
}
