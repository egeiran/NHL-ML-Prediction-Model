'use client';

import { useEffect, useState, type RefObject } from 'react';
import { mykt } from '@/lib/strom';

const TID = 1600;

/**
 * Hvor mye av en graf som er tegnet, 0–1. Den tegnes én gang, når den kommer til
 * syne. `ref` er rammen rundt: det som er klippet bort, regnes ikke som synlig.
 * `fullfør` viser alt med en gang.
 */
export function useTegning(ref: RefObject<Element | null>): { tegnet: number; fullfør: () => void } {
    const [tegnet, setTegnet] = useState(0);
    const [ferdig, setFerdig] = useState(false);

    useEffect(() => {
        const el = ref.current;
        if (!el || ferdig) return;
        let ramme = 0;
        let start = 0;
        const steg = (nå: number) => {
            start ||= nå;
            const t = Math.min(1, (nå - start) / TID);
            setTegnet(mykt(t));
            if (t < 1) ramme = requestAnimationFrame(steg);
            else setFerdig(true);
        };
        const rolig = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
        const vakt = new IntersectionObserver(
            ([møte]) => {
                if (!møte.isIntersecting) return;
                vakt.disconnect();
                if (rolig) setFerdig(true);
                else ramme = requestAnimationFrame(steg);
            },
            { threshold: 0.35 },
        );
        vakt.observe(el);
        return () => {
            vakt.disconnect();
            cancelAnimationFrame(ramme);
        };
    }, [ref, ferdig]);

    return { tegnet: ferdig ? 1 : tegnet, fullfør: () => setFerdig(true) };
}

/** Klippet som viser venstre del av en graf, med plass til streken utenfor kanten. */
export function klipp(tegnet: number): string | undefined {
    return tegnet < 1 ? `inset(-20px ${(100 * (1 - tegnet)).toFixed(2)}% -20px -20px)` : undefined;
}
