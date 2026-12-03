import type { Prognose } from '@/types';
import styles from './Resultater.module.css';

/** `CHI 3–2 WPG`, med «overtid» eller «straffer» når det trengtes. */
export function resultat(
    home: string,
    away: string,
    r: Pick<Prognose, 'home_goals' | 'away_goals' | 'decided_in'>,
) {
    const ekstra = r.decided_in === 'OT' ? 'overtid' : r.decided_in === 'SO' ? 'straffer' : null;
    return (
        <>
            {home} {r.home_goals}–{r.away_goals} {away}
            {ekstra ? <span className={styles.ekstra}> {ekstra}</span> : null}
        </>
    );
}
