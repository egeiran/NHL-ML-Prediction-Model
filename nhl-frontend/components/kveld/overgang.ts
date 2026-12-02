/**
 * Prikkene på forsiden: maske → den blå linja → rutenettet med treff.
 *
 * Rullingen bestemmer når det skjer. Overgangen spilles alltid ferdig på under
 * et sekund, uansett om rullingen stopper, så det finnes ingen mellomtilstand.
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

/** Millisekunder per prikk, og hvor lenge etter den første den siste starter. */
const TID = { flyt: 640, spredning: 240, renn: 540, rennSpredning: 260 };
const MYK = 'cubic-bezier(.45,.02,.2,1)';

interface Sted {
    x: number;
    y: number;
    k: number;
}

/**
 * En bue fra a til b som starter og slutter loddrett, som linja selv. Prikkene
 * renner ut av masken i stedet for å skytes i rett strek.
 */
function bue(a: Sted, b: Sted): Sted[] {
    const midt = (a.y + b.y) / 2;
    return Array.from({ length: 11 }, (_, i) => {
        const t = i / 10;
        const v = 1 - t;
        return {
            x: v * v * (v + 3 * t) * a.x + t * t * (t + 3 * v) * b.x,
            y: v * v * v * a.y + 3 * v * t * midt + t * t * t * b.y,
            k: a.k + (b.k - a.k) * t,
        };
    });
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

    let stilling: Stilling = 'maske';
    let spiller = false;
    let iGang = false;
    let løp = 0;
    let ramme = 0;
    let ferdigTid: ReturnType<typeof setTimeout> | undefined;
    let linjeTid: ReturnType<typeof setTimeout> | undefined;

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
        spiller = false;
        stilling = 'maske';
        prikker.forEach((p, i) => {
            animasjoner[i]?.cancel();
            animasjoner[i] = null;
            p.style.cssText = `left:${p.style.left};top:${p.style.top}`;
        });
        if (sti) sti.style.opacity = '';
        rute?.classList.remove(tom);
    }

    function gå(ny: Stilling, straks: boolean) {
        løp += 1;
        const dette = løp;
        clearTimeout(ferdigTid);
        clearTimeout(linjeTid);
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
        let påLinja: ((u: number) => [number, number]) | null = null;
        if (sti?.ownerSVGElement && ny !== 'maske') {
            const b = sti.ownerSVGElement.getBoundingClientRect();
            const vb = sti.ownerSVGElement.viewBox.baseVal;
            const punkter = langsStien(sti).map(([x, y]) => [
                b.left - r.left + (x / vb.width) * b.width,
                b.top - r.top + (y / vb.height) * b.height,
            ]);
            påLinja = (u) => {
                const t = u * (punkter.length - 1);
                const k = Math.min(Math.floor(t), punkter.length - 2);
                const [p0, p1] = [punkter[k], punkter[k + 1]];
                return [p0[0] + (p1[0] - p0[0]) * (t - k), p0[1] + (p1[1] - p0[1]) * (t - k)];
            };
        }
        const ruter =
            ny === 'rute' && rute
                ? Array.from(rute.children, (c) => {
                      const b = c.getBoundingClientRect();
                      return [b.left - r.left + b.width / 2, b.top - r.top + b.height / 2, b.width / PRIKK];
                  })
                : [];

        if (ny !== 'rute') rute?.classList.add(tom);
        if (sti) {
            if (ny === 'maske') sti.style.opacity = '0';
            if (ny === 'rute') sti.style.opacity = '1';
        }

        const starter = straks ? [] : prikker.map((_, i) => her(i));
        let lengst = 0;
        prikker.forEach((p, i) => {
            const [ax, ay] = MASKE[i];
            const x0 = m.left - r.left + ax * m.width;
            const y0 = m.top - r.top + ay * m.height;
            const u = 1 - i / (antall - 1);
            let mål: Sted = { x: 0, y: 0, k: 1 };
            let c = SLATE;
            if (ny === 'linje' && påLinja) {
                const [x, y] = påLinja(u);
                mål = { x: x - x0, y: y - y0, k: 0.45 };
                c = BLÅ;
            } else if (ny === 'rute' && ruter.length) {
                const [x, y, k] = ruter[ruteFor(i, antall, ruter.length)];
                mål = { x: x - x0, y: y - y0, k };
                c = IS;
            }

            animasjoner[i]?.cancel();
            animasjoner[i] = null;
            p.style.transition = '';
            p.style.opacity = '1';
            p.style.transform = flytt(mål);
            p.style.backgroundColor = c;
            if (straks) return;

            const start = starter[i];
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
                bilder.push({ transform: flytt(mål), backgroundColor: c, offset: 1 });
                valg = { duration: TID.renn, delay: rest * TID.rennSpredning, easing: 'linear' };
            } else {
                bilder = bue(start.sted, mål).map((s) => ({ transform: flytt(s) }));
                bilder[0].backgroundColor = start.farge;
                bilder[bilder.length - 1].backgroundColor = c;
                const rekke = ny === 'maske' ? antall - 1 - i : i;
                valg = { duration: TID.flyt, delay: (rekke / antall) * TID.spredning, easing: MYK };
            }
            lengst = Math.max(lengst, Number(valg.duration) + Number(valg.delay));
            animasjoner[i] = p.animate(bilder, { ...valg, fill: 'both' });
        });

        iGang = !straks;
        const ferdig = () => {
            if (dette !== løp) return;
            iGang = false;
            if (ny === 'rute') {
                rute?.classList.remove(tom);
                for (const p of prikker) {
                    p.style.transition = 'opacity .25s';
                    p.style.opacity = '0';
                }
            }
        };
        // Linja tones inn mens de siste prikkene legger seg på den.
        const visLinje = () => {
            if (ny === 'linje' && sti) sti.style.opacity = '1';
        };
        if (straks) {
            visLinje();
            ferdig();
        } else {
            linjeTid = setTimeout(visLinje, lengst - 160);
            ferdigTid = setTimeout(ferdig, lengst + 20);
        }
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
        clearTimeout(ferdigTid);
        clearTimeout(linjeTid);
        hvile();
    };
}
