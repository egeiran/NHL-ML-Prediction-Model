import type { ReactNode } from 'react';
import styles from './Ui.module.css';

export interface HeroProps {
    tittel: ReactNode;
    /** Det store blå tallet under tittelen. */
    stort?: ReactNode;
    tekst?: ReactNode;
    høyre?: ReactNode;
    /** Høy er forsiden. */
    høy?: boolean;
}

export function Hero({ tittel, stort, tekst, høyre, høy = false }: HeroProps) {
    return (
        <section className={`kant ${styles.hero} ${høy ? styles.heroHøy : ''}`}>
            <div className={styles.heroTekst}>
                <h1 className="bred h1">{tittel}</h1>
                {stort ? <span className="bred h1 bla">{stort}</span> : null}
                {tekst ? <p className={`ingress ${styles.heroIngress}`}>{tekst}</p> : null}
            </div>
            {høyre}
        </section>
    );
}
