import { nf } from '@/lib/format';
import type { Kalibreringspunkt } from '@/types';
import styles from './Modellen.module.css';

const SIDE = 520;
const MIN = 48;
const SPENN = 30;

const pos = (andel: number) => ((andel * 100 - MIN) / SPENN) * SIDE;
const pst = (andel: number) => nf(andel * 100, 1);

/** Sjansen modellen ga mot hvor ofte det skjedde. Linja er perfekt. */
export function Kalibrering({ punkter }: { punkter: readonly Kalibreringspunkt[] }) {
    return (
        <svg
            className={styles.kalibrering}
            viewBox={`-12 -12 ${SIDE + 120} ${SIDE + 24}`}
            role="img"
            aria-label={`Kalibrering i backtest. ${punkter
                .map((p) => `Modellen sa ${pst(p.p)} prosent, ${pst(p.won)} prosent vant`)
                .join('. ')}.`}
        >
            <path d={`M0 ${SIDE}L${SIDE} 0`} />
            {punkter.map((p) => (
                <g key={p.p}>
                    <circle cx={pos(p.p)} cy={SIDE - pos(p.won)} r="11" />
                    <text x={pos(p.p) + 22} y={SIDE - pos(p.won) + 26}>
                        {pst(p.p)} → {pst(p.won)}
                    </text>
                </g>
            ))}
        </svg>
    );
}
