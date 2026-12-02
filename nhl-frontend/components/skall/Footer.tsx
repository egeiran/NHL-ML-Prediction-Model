'use client';

import Link from 'next/link';
import { usePathname } from 'next/navigation';
import { Oppdatert } from './Ferskhet';
import { GITHUB, SIDER } from './nav';
import styles from './Skall.module.css';

/** Isen sett ovenfra, med den blå linja på tvers. */
export function Footer() {
    const forside = usePathname() === '/';
    return (
        <footer className={styles.bunn}>
            <svg
                viewBox="0 0 1360 620"
                preserveAspectRatio="xMidYMax slice"
                aria-hidden="true"
                className={styles.is}
            >
                <g>
                    <circle cx="1050" cy="395" r="130" />
                    <circle cx="250" cy="395" r="130" />
                    <circle className={styles.punktIs} cx="1050" cy="395" r="6" />
                    <circle className={styles.punktIs} cx="250" cy="395" r="6" />
                </g>
            </svg>
            <svg viewBox="0 0 240 620" preserveAspectRatio="none" aria-hidden="true" className={styles.linje}>
                <path d="M0 0h110l130 620H130z" />
            </svg>
            <div className={`kant ${styles.bunnTopp}`}>
                <span className={`bred ${styles.stortOrdmerke}`}>Blålinja</span>
                <nav aria-label="Sider" className={styles.bunnMeny}>
                    {SIDER.map((s) => (
                        <Link key={s.href} href={s.href}>
                            {s.navn}
                        </Link>
                    ))}
                    <a href={GITHUB}>GitHub</a>
                </nav>
            </div>
            <div className={`kant ${styles.kilder}`}>
                <span>
                    Data fra NHL. Odds fra Norsk Tipping.
                    <Oppdatert />
                </span>
                {forside ? (
                    <span>
                        Prikkemaske etter{' '}
                        <a href="https://commons.wikimedia.org/wiki/File:Plante_Mask.jpg">foto av Horge</a>,{' '}
                        <a href="https://creativecommons.org/licenses/by/3.0/">CC BY 3.0</a>
                    </span>
                ) : null}
            </div>
        </footer>
    );
}
