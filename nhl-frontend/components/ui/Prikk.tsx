import styles from './Ui.module.css';

/** Fylt prikk = traff, tom ring = bom. Teksten ved siden av sier det samme. */
export function Prikk({
    fylt,
    tittel,
    className = '',
}: {
    fylt: boolean;
    tittel?: string;
    className?: string;
}) {
    return (
        <span
            aria-hidden={tittel ? undefined : true}
            title={tittel}
            data-fylt={fylt}
            className={`${styles.prikk} ${fylt ? styles.fylt : ''} ${className}`}
        />
    );
}
