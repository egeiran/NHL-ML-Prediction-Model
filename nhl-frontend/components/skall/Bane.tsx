import styles from './Skall.module.css';

/** NHL-mål i fot. x er avstanden fra blålinja mot målet, y er fra midten av banen. */
const LENGDE = 75;
const HALV = 42.5;
const HJØRNE = 28;
const MÅLLINJE = 64;
const SIRKEL = { x: 44, y: 22, r: 15 };
/** Så mye av isen på den andre siden av blålinja er med i tegningen. */
const FØR = 20;
/** Blålinja er 1 fot i virkeligheten. Her er den tykkere, for den er merket vårt. */
const LINJE = 4;

/** Høyden på mållinja der den møter hjørnet. */
const inniHjørnet = HALV - HJØRNE + Math.sqrt(HJØRNE ** 2 - (MÅLLINJE - (LENGDE - HJØRNE)) ** 2);

/** Angrepssonen i riktige mål, med blålinja til venstre, eller øverst når `stående`. */
export function Bane({ stående = false }: { stående?: boolean }) {
    return (
        <svg
            viewBox={
                stående
                    ? `${-HALV} ${-LINJE / 2} ${2 * HALV} ${LENGDE + LINJE / 2}`
                    : `${-FØR} ${-HALV} ${FØR + LENGDE} ${2 * HALV}`
            }
            // Fast bredde: blir footeren høyere enn 620 px, strekkes banen framfor å gå over teksten.
            preserveAspectRatio={stående ? undefined : 'none'}
            aria-hidden="true"
            className={stående ? styles.baneStående : styles.bane}
        >
            <g transform={stående ? 'matrix(0 1 1 0 0 0)' : undefined}>
                <path
                    className={styles.isflate}
                    d={`M${-FØR} ${-HALV}H${LENGDE - HJØRNE}A${HJØRNE} ${HJØRNE} 0 0 1 ${LENGDE} ${HJØRNE - HALV}V${
                        HALV - HJØRNE
                    }A${HJØRNE} ${HJØRNE} 0 0 1 ${LENGDE - HJØRNE} ${HALV}H${-FØR}Z`}
                />
                <g className={styles.merking}>
                    <path d={`M${MÅLLINJE} ${-inniHjørnet}V${inniHjørnet}`} />
                    {[-1, 1].map((s) => (
                        <g key={s}>
                            <circle cx={SIRKEL.x} cy={s * SIRKEL.y} r={SIRKEL.r} />
                            <circle cx={SIRKEL.x} cy={s * SIRKEL.y} r="1" className={styles.punktIs} />
                            <path d={`M${MÅLLINJE} ${s * 11}L${LENGDE} ${s * 14}`} />
                        </g>
                    ))}
                    <path d={`M${MÅLLINJE} -4H${MÅLLINJE - 4.5}A6 6 0 0 0 ${MÅLLINJE - 4.5} 4H${MÅLLINJE}`} />
                    <path d={`M${MÅLLINJE} -3H${MÅLLINJE + 3.3}V3H${MÅLLINJE}`} className={styles.mål} />
                </g>
                <rect x={-LINJE / 2} y={-HALV} width={LINJE} height={2 * HALV} className={styles.blålinje} />
            </g>
        </svg>
    );
}
