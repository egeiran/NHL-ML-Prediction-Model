/** Sidene i menyen. Kampanalysen åpnes fra en kamp og hører til «I kveld». */
export const SIDER = [
    { href: '/', navn: 'I kveld', også: '/kamp' },
    { href: '/resultater', navn: 'Resultater' },
    { href: '/modellen', navn: 'Modellen' },
] as const;

export const GITHUB = 'https://github.com/egeiran/NHL-ML-Prediction-Model';

export function erAktiv(side: (typeof SIDER)[number], sti: string): boolean {
    const rein = sti.replace(/(.)\/$/, '$1');
    return rein === side.href || ('også' in side && rein === side.også);
}
