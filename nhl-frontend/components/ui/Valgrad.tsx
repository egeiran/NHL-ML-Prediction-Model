'use client';

import styles from './Ui.module.css';

export interface Valg<T extends string> {
    verdi: T;
    navn: string;
    tall?: string;
}

/** En rad med valg der ett er aktivt. */
export function Valgrad<T extends string>({
    etikett,
    valg,
    aktiv,
    velg,
    mørk = false,
}: {
    etikett: string;
    valg: readonly Valg<T>[];
    aktiv: T;
    velg: (verdi: T) => void;
    mørk?: boolean;
}) {
    return (
        <div role="group" aria-label={etikett} className={`${styles.valgrad} ${mørk ? styles.mørk : ''}`}>
            {valg.map((v) => (
                <button
                    key={v.verdi}
                    type="button"
                    aria-pressed={v.verdi === aktiv}
                    onClick={() => velg(v.verdi)}
                    className={styles.valg}
                >
                    <span>{v.navn}</span>
                    {v.tall ? <span>{v.tall}</span> : null}
                </button>
            ))}
        </div>
    );
}
