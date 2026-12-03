import type { Metadata } from 'next';
import { Suspense } from 'react';
import { Resultater } from '@/components/resultater/Resultater';

export const metadata: Metadata = { title: 'Resultater' };

export default function Side() {
    return (
        <Suspense>
            <Resultater />
        </Suspense>
    );
}
