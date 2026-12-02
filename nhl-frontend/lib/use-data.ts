'use client';

/**
 * Ett datasett fra `public/data/`:
 *
 *     const { data, feil, provIgjen } = useData('prognoser');
 *
 * `data` er `null` til fila er lastet, og ved feil.
 */

import { useCallback, useEffect, useState } from 'react';
import { hent, type DataNokkel, type Datasett } from '@/lib/data';

export interface DataTilstand<T> {
    data: T | null;
    feil: boolean;
    provIgjen: () => void;
}

export function useData<K extends DataNokkel>(nokkel: K): DataTilstand<Datasett[K]> {
    const [runde, setRunde] = useState(0);
    const [tilstand, setTilstand] = useState<{ data: Datasett[K] | null; feil: boolean }>({
        data: null,
        feil: false,
    });

    useEffect(() => {
        let aktiv = true;
        hent(nokkel).then(
            (data) => aktiv && setTilstand({ data, feil: false }),
            () => aktiv && setTilstand({ data: null, feil: true }),
        );
        return () => {
            aktiv = false;
        };
    }, [nokkel, runde]);

    const provIgjen = useCallback(() => {
        setTilstand({ data: null, feil: false });
        setRunde((r) => r + 1);
    }, []);

    return { ...tilstand, provIgjen };
}
