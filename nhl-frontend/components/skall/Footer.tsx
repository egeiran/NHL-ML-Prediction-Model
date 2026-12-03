'use client';

import Link from 'next/link';
import { usePathname } from 'next/navigation';
import { Bane } from './Bane';
import { Oppdatert } from './Ferskhet';
import { GITHUB, SIDER } from './nav';
import styles from './Skall.module.css';

/** Isen sett ovenfra: angrepssonen på den ene siden av blålinja, sida på den andre. */
export function Footer() {
    const forside = usePathname() === '/';
    return (
        <footer className={styles.bunn}>
            <div className={styles.is} />
            <Bane />
            <div className={`kant ${styles.bunnInnhold}`}>
                <div className={styles.bunnTopp}>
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
                <div className={styles.bunnBunn}>
                    <dl className={styles.teknikk}>
                        <div>
                            <dt>Modell</dt>
                            <dd>Python og scikit-learn</dd>
                        </div>
                        <div>
                            <dt>Kjører daglig</dt>
                            <dd>GitHub Actions</dd>
                        </div>
                        <div>
                            <dt>Nettside</dt>
                            <dd>Next.js på Vercel</dd>
                        </div>
                        <div>
                            <dt>Data</dt>
                            <dd>NHL og Norsk Tipping</dd>
                        </div>
                    </dl>
                    <p className={styles.kilder}>
                        <Oppdatert />
                        {forside ? (
                            <span>
                                Prikkemaske etter{' '}
                                <a href="https://commons.wikimedia.org/wiki/File:Plante_Mask.jpg">foto av Horge</a>,{' '}
                                <a href="https://creativecommons.org/licenses/by/3.0/">CC BY 3.0</a>
                            </span>
                        ) : null}
                    </p>
                </div>
            </div>
            <Bane stående />
        </footer>
    );
}
