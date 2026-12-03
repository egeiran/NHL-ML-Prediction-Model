'use client';

import { useRouter, useSearchParams } from 'next/navigation';
import { Valgrad } from '@/components/ui/Valgrad';
import { Portefolje } from './Portefolje';
import { Prognoser } from './Prognoser';
import styles from './Resultater.module.css';

type Visning = 'prognoser' | 'portefolje';

const VALG = [
    { verdi: 'prognoser', navn: 'Prognoser' },
    { verdi: 'portefolje', navn: 'Porteføljen' },
] as const satisfies readonly { verdi: Visning; navn: string }[];

/** Visningen ligger i adressen, så den kan lenkes til. */
export function Resultater() {
    const router = useRouter();
    const visning: Visning = useSearchParams().get('visning') === 'portefolje' ? 'portefolje' : 'prognoser';
    const bryter = (
        <div className={`kant ${styles.bryter}`}>
            <Valgrad
                etikett="Visning"
                valg={VALG}
                aktiv={visning}
                velg={(v) =>
                    router.replace(v === 'portefolje' ? '/resultater?visning=portefolje' : '/resultater', {
                        scroll: false,
                    })
                }
            />
        </div>
    );
    return visning === 'portefolje' ? <Portefolje bryter={bryter} /> : <Prognoser bryter={bryter} />;
}
