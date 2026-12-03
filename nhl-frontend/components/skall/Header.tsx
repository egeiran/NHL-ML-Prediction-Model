'use client';

import Link from 'next/link';
import { usePathname } from 'next/navigation';
import { erAktiv, SIDER } from './nav';
import styles from './Skall.module.css';

export function Header() {
    const sti = usePathname();
    return (
        <header className={`kant ${styles.topp}`}>
            <Link href="/" className={`bred ${styles.ordmerke}`}>
                Blålinja
            </Link>
            <nav aria-label="Hovedmeny" className={styles.meny}>
                {SIDER.map((s) => {
                    const aktiv = erAktiv(s, sti);
                    return (
                        <Link
                            key={s.href}
                            href={s.href}
                            className={`${styles.punkt} ${aktiv ? styles.aktiv : ''}`}
                            aria-current={aktiv ? 'page' : undefined}
                        >
                            {s.navn}
                        </Link>
                    );
                })}
            </nav>
        </header>
    );
}
