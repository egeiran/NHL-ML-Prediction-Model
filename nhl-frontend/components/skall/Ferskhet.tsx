'use client';

import { useState } from 'react';
import { dagMåned, klokke } from '@/lib/format';
import { erForeldet } from '@/lib/prognoser';
import { useData } from '@/lib/use-data';
import styles from './Skall.module.css';

/** «Oppdatert 2. desember kl. 16:43.» i footeren. */
export function Oppdatert() {
    const { data } = useData('prognoser');
    if (!data) return null;
    return (
        <span>
            Oppdatert {dagMåned(data.updated_at)} kl. {klokke(data.updated_at)}.
        </span>
    );
}

/** Sier fra øverst når den daglige kjøringen har uteblitt, eller når ratingene henger etter. */
export function Foreldet() {
    const { data } = useData('prognoser');
    const [nå] = useState(() => Date.now());
    if (!data) return null;
    const gammel = erForeldet(data.updated_at, nå);
    if (!gammel && !data.ratings?.stale) return null;
    return (
        <p role="status" className={`kant ${styles.foreldet}`}>
            {gammel
                ? `Tallene er fra ${dagMåned(data.updated_at)}. De er ikke oppdatert siden.`
                : `Prognosene bygger på kamper til og med ${dagMåned(data.ratings?.through)}. Nyere kamper er ikke med ennå.`}
        </p>
    );
}
