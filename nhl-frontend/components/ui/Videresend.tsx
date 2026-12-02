'use client';

import { useEffect } from 'react';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { Hero } from './Hero';

/** Gamle adresser. Sida er statisk, så videresendingen skjer i nettleseren. */
export function Videresend({ til }: { til: string }) {
    const router = useRouter();
    useEffect(() => {
        router.replace(til);
    }, [router, til]);
    return <Hero tittel="Siden er flyttet." tekst={<Link href={til}>Gå til den nye siden</Link>} />;
}
