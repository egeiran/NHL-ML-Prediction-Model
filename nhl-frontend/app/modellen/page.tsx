import type { Metadata } from 'next';
import { Modellen } from '@/components/modellen/Modellen';

export const metadata: Metadata = { title: 'Modellen' };

export default function Side() {
    return <Modellen />;
}
