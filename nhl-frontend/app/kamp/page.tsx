import type { Metadata } from 'next';
import { Suspense } from 'react';
import { Kamp } from '@/components/kamp/Kamp';

export const metadata: Metadata = { title: 'Kampanalyse' };

export default function Side() {
    return (
        <Suspense>
            <Kamp />
        </Suspense>
    );
}
