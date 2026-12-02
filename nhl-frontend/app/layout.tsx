import type { Metadata } from 'next';
import { Mona_Sans } from 'next/font/google';
import { Foreldet } from '@/components/skall/Ferskhet';
import { Footer } from '@/components/skall/Footer';
import { Header } from '@/components/skall/Header';
import './globals.css';

const mona = Mona_Sans({
    variable: '--font-mona',
    subsets: ['latin'],
    axes: ['wdth'],
    display: 'swap',
});

export const metadata: Metadata = {
    title: {
        default: 'Blålinja',
        template: '%s · Blålinja',
    },
    description: 'En modell som tipper NHL-kamper. Kveldens prognoser, og hvor ofte den treffer.',
    applicationName: 'Blålinja',
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
    return (
        <html lang="nb" className={mona.variable}>
            <body>
                <a className="hopp" href="#innhold">
                    Hopp til innholdet
                </a>
                <div className="side">
                    <Header />
                    <Foreldet />
                    <main id="innhold">{children}</main>
                    <Footer />
                </div>
            </body>
        </html>
    );
}
