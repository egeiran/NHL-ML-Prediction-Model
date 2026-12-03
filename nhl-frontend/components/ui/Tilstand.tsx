import styles from './Ui.module.css';

/** Vises mens fila lastes, eller når den ikke kunne hentes. */
export function Tilstand({ feil, provIgjen }: { feil: boolean; provIgjen: () => void }) {
    return (
        <section className={`kant ${styles.tilstand}`} aria-live="polite">
            {feil ? (
                <>
                    <h1 className="bred h3">Fikk ikke hentet tallene.</h1>
                    <Knapp onClick={provIgjen}>Prøv igjen</Knapp>
                </>
            ) : (
                <span className={styles.laster}>Laster …</span>
            )}
        </section>
    );
}

export function Knapp(props: React.ComponentProps<'button'>) {
    return <button type="button" {...props} className={styles.knapp} />;
}
