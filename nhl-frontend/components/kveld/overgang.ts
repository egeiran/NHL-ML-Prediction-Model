/**
 * Prikkene på forsiden: maske → den blå linja → rutenettet med treff.
 *
 * Rullingen bestemmer når det skjer. Overgangen spilles alltid ferdig på rundt
 * et sekund, uansett om rullingen stopper, så det finnes ingen mellomtilstand.
 *
 * Masken tømmes nedenfra. Prikkene faller til toppen av linja og går inn i den,
 * og linja fylles ovenfra. Snur rullingen, spilles det samme baklengs.
 *
 * Under 700 px og med redusert bevegelse står masken, linja og rutenettet stille.
 *
 * Prikkene flyttes med transform. De ligger over innholdet og er bare pynt.
 */

import { ruteFor } from '@/lib/prognoser';
import { MASKE } from './maske';

type Stilling = 'maske' | 'linje' | 'rute';

export interface Deler {
    rot: HTMLElement;
    maske: HTMLElement;
    /** Den blå linja og seksjonen rundt. `null` uten kamper. */
    sti: SVGPathElement | null;
    kamper: HTMLElement | null;
    /** Rutenettet. `null` før sesongens første resultat. */
    rute: HTMLElement | null;
    /** Klassen som tømmer rutene mens prikkene flyr. */
    tom: string;
}

const MIN_BREDDE = 700;
const PRIKK = 9;

/**
 * Millisekunder. `fall` er fra masken til toppen av linja, `linje` er tiden det
 * tar å fylle den (etter høyden, men innenfor grensene). Resten gjelder prikkene
 * til rutenettet og tilbake.
 */
const TID = {
    fall: 420,
    linjePerPx: 0.7,
    linjeMin: 520,
    linjeMaks: 800,
    flyt: 640,
    spredning: 240,
    renn: 540,
    rennSpredning: 260,
};
const MYK = 'cubic-bezier(.45,.02,.2,1)';
const TOM_LINJE = 'inset(0 0 100% 0)';

interface Sted {
    x: number;
    y: number;
    k: number;
}

/** Punktet `t` (0–1) på en bue fra a til b som starter og slutter loddrett. */
function bue(a: Sted, b: Sted, t: number): Sted {
    const v = 1 - t;
    const midt = (a.y + b.y) / 2;
    return {
        x: v * v * (v + 3 * t) * a.x + t * t * (t + 3 * v) * b.x,
        y: v * v * v * a.y + 3 * v * t * midt + t * t * t * b.y,
        k: a.k + (b.k - a.k) * t,
    };
}

/** Hvor langt ned linja er fylt etter andelen `t` av tiden. Rolig start og slutt. */
function fylt(t: number): number {
    return 0.35 * t + 0.65 * t * t * (3 - 2 * t);
}

/** Andelen av tiden det tar å fylle linja til `andel`. */
function nårFylt(andel: number): number {
    let lav = 0;
    let høy = 1;
    for (let i = 0; i < 24; i += 1) {
        const midt = (lav + høy) / 2;
        if (fylt(midt) < andel) lav = midt;
        else høy = midt;
    }
    return høy;
}

/** Punkter i jevn avstand langs stien. Å spørre stien per prikk er for tregt. */
function langsStien(sti: SVGPathElement): [number, number][] {
    const lengde = sti.getTotalLength();
    return Array.from({ length: 241 }, (_, i) => {
        const q = sti.getPointAtLength((lengde * i) / 240);
        return [q.x, q.y];
    });
}

export function startOvergang({ rot, maske, sti, kamper, rute, tom }: Deler): () => void {
    const prikker = Array.from(maske.children) as HTMLElement[];
    const antall = prikker.length;
    const stil = getComputedStyle(document.documentElement);
    const farge = (navn: string) => stil.getPropertyValue(navn).trim();
    const SLATE = farge('--slate');
    const BLÅ = farge('--bla');
    const IS = farge('--is');
    const ro = window.matchMedia('(prefers-reduced-motion: reduce)');
    const animasjoner: (Animation | null)[] = prikker.map(() => null);
    const tavle = sti?.ownerSVGElement ?? null;
    let fylling: Animation | null = null;

    let stilling: Stilling = 'maske';
    let spiller = false;
    let iGang = false;
    /** Strømmen mellom masken og linja spilles nå, og kan snus. */
    let strømmer = false;
    let løp = 0;
    let ramme = 0;

    const kanSpille = () =>
        !ro.matches && rot.getBoundingClientRect().width >= MIN_BREDDE && typeof maske.animate === 'function';

    const flytt = ({ x, y, k }: Sted) =>
        `translate(${x.toFixed(1)}px,${y.toFixed(1)}px) scale(${k.toFixed(3)})`;

    /**
     * Der prikken står nå. Leses for alle før noe skrives: å lese og skrive om
     * hverandre gir én layout per prikk.
     */
    function her(i: number): { sted: Sted; farge: string } {
        const p = prikker[i];
        const s = animasjoner[i]?.playState === 'running' ? getComputedStyle(p) : p.style;
        const m = new DOMMatrix(s.transform || undefined);
        return { sted: { x: m.e, y: m.f, k: m.a }, farge: s.backgroundColor || SLATE };
    }

    function hvile() {
        løp += 1;
        spiller = false;
        iGang = false;
        strømmer = false;
        stilling = 'maske';
        prikker.forEach((p, i) => {
            animasjoner[i]?.cancel();
            animasjoner[i] = null;
            p.style.cssText = `left:${p.style.left};top:${p.style.top}`;
        });
        settLinje('');
        rute?.classList.remove(tom);
    }

    /** Setter linja uten bevegelse: '' er fylt, `TOM_LINJE` er tom. */
    function settLinje(klipp: string) {
        fylling?.cancel();
        fylling = null;
        if (tavle) tavle.style.clipPath = klipp;
    }

    /** Kjører `ferdig` når alt har landet, hvis ikke noe nytt har startet. */
    function etterpå(dette: number, ferdig: () => void) {
        void Promise.allSettled(animasjoner.map((a) => a?.finished)).then(() => {
            if (dette === løp) ferdig();
        });
    }

    function gå(ny: Stilling, straks: boolean) {
        løp += 1;
        const dette = løp;
        if (!kanSpille()) {
            hvile();
            return;
        }
        spiller = true;
        const fra = stilling;
        const varIRo = !iGang;
        stilling = ny;

        const r = rot.getBoundingClientRect();
        const m = maske.getBoundingClientRect();
        const hjem = MASKE.map(([ax, ay]) => [m.left - r.left + ax * m.width, m.top - r.top + ay * m.height]);
        const langs = (i: number) => 1 - i / (antall - 1);

        let påLinja: ((u: number) => [number, number]) | null = null;
        let nedover: ((u: number) => number) | null = null;
        let linjehøyde = 0;
        if (sti && tavle) {
            const b = tavle.getBoundingClientRect();
            const vb = tavle.viewBox.baseVal;
            const punkter = langsStien(sti);
            const ved = (u: number): [number, number] => {
                const t = Math.max(0, Math.min(1, u)) * (punkter.length - 1);
                const k = Math.min(Math.floor(t), punkter.length - 2);
                const [p0, p1] = [punkter[k], punkter[k + 1]];
                return [p0[0] + (p1[0] - p0[0]) * (t - k), p0[1] + (p1[1] - p0[1]) * (t - k)];
            };
            påLinja = (u) => {
                const [x, y] = ved(u);
                return [b.left - r.left + (x / vb.width) * b.width, b.top - r.top + (y / vb.height) * b.height];
            };
            nedover = (u) => ved(u)[1] / vb.height;
            linjehøyde = b.height;
        }
        const ruter =
            ny === 'rute' && rute
                ? Array.from(rute.children, (c) => {
                      const b = c.getBoundingClientRect();
                      return [b.left - r.left + b.width / 2, b.top - r.top + b.height / 2, b.width / PRIKK];
                  })
                : [];

        const mål = prikker.map((_, i): Sted => {
            const [x0, y0] = hjem[i];
            if (ny === 'linje' && påLinja) {
                const [x, y] = påLinja(langs(i));
                return { x: x - x0, y: y - y0, k: 0.45 };
            }
            if (ny === 'rute' && ruter.length) {
                const [x, y, k] = ruter[ruteFor(i, antall, ruter.length)];
                return { x: x - x0, y: y - y0, k };
            }
            return { x: 0, y: 0, k: 1 };
        });
        const c = ny === 'linje' ? BLÅ : ny === 'rute' ? IS : SLATE;

        if (ny !== 'rute') rute?.classList.add(tom);

        const ferdig = () => {
            iGang = false;
            if (strømmer) {
                strømmer = false;
                animasjoner.forEach((a, i) => {
                    a?.cancel();
                    animasjoner[i] = null;
                });
                settLinje(ny === 'maske' ? TOM_LINJE : '');
            }
            if (ny === 'rute') {
                rute?.classList.remove(tom);
                for (const p of prikker) {
                    p.style.transition = 'opacity .25s';
                    p.style.opacity = '0';
                }
            }
        };
        const legg = (i: number) => {
            const p = prikker[i];
            p.style.transition = '';
            p.style.opacity = '1';
            p.style.transform = flytt(mål[i]);
            p.style.backgroundColor = c;
        };

        if (straks) {
            prikker.forEach((_, i) => {
                animasjoner[i]?.cancel();
                animasjoner[i] = null;
                legg(i);
            });
            settLinje(ny === 'maske' ? TOM_LINJE : '');
            ferdig();
            return;
        }

        // Rullingen snudde mens prikkene strømmer: spill det samme baklengs.
        if (strømmer && ny !== 'rute') {
            prikker.forEach((_, i) => {
                legg(i);
                animasjoner[i]?.reverse();
            });
            if (tavle) tavle.style.clipPath = ny === 'maske' ? TOM_LINJE : '';
            fylling?.reverse();
            etterpå(dette, ferdig);
            return;
        }

        const mellomMaskeOgLinje = ny !== 'rute' && fra !== 'rute' && varIRo;
        iGang = true;
        strømmer = false;

        if (mellomMaskeOgLinje && påLinja && nedover && tavle) {
            strømmer = true;
            const tid = Math.max(TID.linjeMin, Math.min(TID.linjeMaks, linjehøyde * TID.linjePerPx));
            const hele = TID.fall + tid;
            const [tx, ty] = påLinja(0);
            prikker.forEach((p, i) => {
                const [x0, y0] = hjem[i];
                const start = nårFylt(1 - langs(i)) * tid;
                const iMasken: Sted = { x: 0, y: 0, k: 1 };
                const øverst: Sted = { x: tx - x0, y: ty - y0, k: 0.45 };
                const inneI = (start + TID.fall) / hele;
                const hjemme = { transform: flytt(iMasken), backgroundColor: SLATE, opacity: 1 };
                const bilder: Keyframe[] = [{ ...hjemme, offset: 0 }];
                if (start > 0) bilder.push({ ...hjemme, offset: start / hele });
                for (let k = 1; k <= 7; k += 1) {
                    bilder.push({
                        transform: flytt(bue(iMasken, øverst, (k / 7) ** 1.7)),
                        offset: (start + (TID.fall * k) / 7) / hele,
                        ...(k === 7 ? { backgroundColor: BLÅ, opacity: 1 } : {}),
                    });
                }
                // Inne i linja synes ikke prikken. Den ligger klar på plassen sin etterpå.
                const inne = { transform: flytt(øverst), backgroundColor: BLÅ, opacity: 0 };
                if (inneI < 0.98) bilder.push({ ...inne, offset: inneI + 0.015 }, { ...inne, offset: 1 });
                bilder[bilder.length - 1].offset = 1;
                animasjoner[i]?.cancel();
                legg(i);
                animasjoner[i] = p.animate(bilder, { duration: hele, fill: 'both' });
                if (ny === 'maske') animasjoner[i]?.reverse();
            });
            const dybde = nedover;
            const klipp = (u: number) => `inset(0 0 ${(100 * (1 - dybde(u))).toFixed(2)}% 0)`;
            fylling?.cancel();
            tavle.style.clipPath = ny === 'maske' ? TOM_LINJE : '';
            fylling = tavle.animate(
                [
                    { clipPath: TOM_LINJE, offset: 0 },
                    ...Array.from({ length: 25 }, (_, k) => ({
                        clipPath: klipp(fylt(k / 24)),
                        offset: (TID.fall + (tid * k) / 24) / hele,
                    })),
                ],
                { duration: hele, fill: 'both' },
            );
            if (ny === 'maske') fylling.reverse();
            etterpå(dette, ferdig);
            return;
        }

        const starter = prikker.map((_, i) => her(i));
        prikker.forEach((p, i) => {
            const [x0, y0] = hjem[i];
            const u = langs(i);
            const start = starter[i];
            animasjoner[i]?.cancel();
            legg(i);
            let bilder: Keyframe[];
            let valg: KeyframeAnimationOptions;
            if (ny === 'rute' && fra === 'linje' && varIRo && påLinja && ruter.length) {
                // Prikkene renner ned langs linja og sprer seg i rutenettet.
                const slutt = påLinja(1);
                const [gx, gy] = ruter[ruteFor(i, antall, ruter.length)];
                const rest = 1 - u;
                const del = 0.1 + 0.3 * rest;
                bilder = [{ transform: flytt(start.sted), backgroundColor: start.farge }];
                for (const q of [0.14, 0.28, 0.42, 0.56, 0.7, 0.85, 1]) {
                    const [x, y] = påLinja(u + rest * q);
                    bilder.push({
                        transform: flytt({ x: x - x0, y: y - y0, k: 0.45 }),
                        backgroundColor: BLÅ,
                        offset: del * q,
                    });
                }
                bilder.push({
                    transform: flytt({
                        x: slutt[0] + (gx - slutt[0]) * 0.12 - x0,
                        y: slutt[1] + (gy - slutt[1]) * 0.55 - y0,
                        k: 0.5,
                    }),
                    backgroundColor: c,
                    offset: del + (1 - del) * 0.5,
                    easing: 'cubic-bezier(.2,.6,.3,1)',
                });
                bilder.push({ transform: flytt(mål[i]), backgroundColor: c, offset: 1 });
                valg = { duration: TID.renn, delay: rest * TID.rennSpredning, easing: 'linear' };
            } else {
                bilder = Array.from({ length: 11 }, (_, k) => ({
                    transform: flytt(bue(start.sted, mål[i], k / 10)),
                }));
                bilder[0].backgroundColor = start.farge;
                bilder[bilder.length - 1].backgroundColor = c;
                const rekke = ny === 'maske' ? antall - 1 - i : i;
                valg = { duration: TID.flyt, delay: (rekke / antall) * TID.spredning, easing: MYK };
            }
            animasjoner[i] = p.animate(bilder, { ...valg, fill: 'both' });
        });
        // Mot rutenettet får linja fylles ferdig. Ellers følger den prikkene.
        if (tavle && ny !== 'rute') {
            fylling?.cancel();
            const før = fra === 'maske' ? TOM_LINJE : 'inset(0 0 0% 0)';
            tavle.style.clipPath = ny === 'maske' ? TOM_LINJE : '';
            fylling = tavle.animate(
                [{ clipPath: før }, { clipPath: ny === 'maske' ? TOM_LINJE : 'inset(0 0 0% 0)' }],
                { duration: TID.flyt + TID.spredning, easing: MYK, fill: 'both' },
            );
        } else if (tavle) {
            tavle.style.clipPath = '';
            if (fylling && fylling.playbackRate < 0) fylling.reverse();
        }
        etterpå(dette, ferdig);
    }

    function sjekk() {
        ramme = 0;
        if (!kanSpille()) {
            if (spiller) hvile();
            return;
        }
        const r = rot.getBoundingClientRect();
        const s = -r.top;
        const vh = window.innerHeight;
        const topp = (e: Element) => e.getBoundingClientRect().top - r.top;
        const harLinje = !!(sti && kamper);
        const tilLinje = harLinje && kamper ? Math.max(120, topp(kamper) + 150 - vh * 0.85) : 0;
        const tilRute = rute ? Math.max(harLinje ? tilLinje + 160 : 120, topp(rute) + 110 - vh) : Infinity;

        let ny: Stilling = 'maske';
        if (s >= tilRute || (stilling === 'rute' && s > tilRute - 90)) ny = 'rute';
        else if (harLinje && (s >= tilLinje || (stilling !== 'maske' && s > tilLinje - 70))) ny = 'linje';
        if (ny === stilling) return;
        // Et hopp forbi linja (End, Home, lenker) spilles ikke.
        const hopp = harLinje && ny !== 'linje' && stilling !== 'linje';
        gå(ny, hopp);
    }

    const påRulling = () => {
        if (!ramme) ramme = requestAnimationFrame(sjekk);
    };
    const påNytt = () => {
        gå(stilling, true);
        påRulling();
    };

    // Fonten og dataene kan flytte på alt, så stillingen legges på nytt.
    const observatør = new ResizeObserver(påNytt);
    observatør.observe(rot);
    window.addEventListener('scroll', påRulling, { passive: true });
    window.addEventListener('resize', påNytt);
    ro.addEventListener('change', påNytt);

    return () => {
        observatør.disconnect();
        window.removeEventListener('scroll', påRulling);
        window.removeEventListener('resize', påNytt);
        ro.removeEventListener('change', påNytt);
        cancelAnimationFrame(ramme);
        hvile();
    };
}
