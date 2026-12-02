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
        <span className={styles.oppdatert}>
            Oppdatert {dagMåned(data.generated_at)} kl. {klokke(data.generated_at)}.
        </span>
    );
}

/** Sier fra øverst når den daglige kjøringen har uteblitt. */
export function Foreldet() {
    const { data } = useData('prognoser');
    const [nå] = useState(() => Date.now());
    if (!data || !erForeldet(data.generated_at, nå)) return null;
    return (
        <p role="status" className={`kant ${styles.foreldet}`}>
            Tallene er fra {dagMåned(data.generated_at)}. De er ikke oppdatert siden.
        </p>
    );
}
