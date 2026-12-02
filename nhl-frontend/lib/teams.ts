/**
 * Kortnavnene sida bruker for de 32 lagene. Forkortelsene er NHLs egne
 * visningsforkortelser (`UTA`, ikke `ARI`); aliasingen skjer i pipelinen.
 *
 * Prototypeløst, så `LAG['constructor']` ikke er et lag.
 */
export const LAG: Readonly<Record<string, string>> = Object.assign(
    Object.create(null) as Record<string, string>,
    {
        ANA: 'Anaheim',
        BOS: 'Boston',
        BUF: 'Buffalo',
        CAR: 'Carolina',
        CBJ: 'Columbus',
        CGY: 'Calgary',
        CHI: 'Chicago',
        COL: 'Colorado',
        DAL: 'Dallas',
        DET: 'Detroit',
        EDM: 'Edmonton',
        FLA: 'Florida',
        LAK: 'Los Angeles',
        MIN: 'Minnesota',
        MTL: 'Montreal',
        NJD: 'New Jersey',
        NSH: 'Nashville',
        NYI: 'NY Islanders',
        NYR: 'NY Rangers',
        OTT: 'Ottawa',
        PHI: 'Philadelphia',
        PIT: 'Pittsburgh',
        SEA: 'Seattle',
        SJS: 'San Jose',
        STL: 'St. Louis',
        TBL: 'Tampa Bay',
        TOR: 'Toronto',
        UTA: 'Utah',
        VAN: 'Vancouver',
        VGK: 'Vegas',
        WPG: 'Winnipeg',
        WSH: 'Washington',
    },
);

/** `lagNavn('STL')` → `St. Louis`. Ukjent forkortelse gir forkortelsen. */
export function lagNavn(abbr: string): string {
    return LAG[abbr] ?? abbr;
}
