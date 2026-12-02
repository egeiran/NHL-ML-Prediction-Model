import Link from 'next/link';
import { Hero } from '@/components/ui/Hero';

export default function IkkeFunnet() {
    return <Hero tittel="Siden finnes ikke." tekst={<Link href="/">Gå til kveldens kamper</Link>} />;
}
