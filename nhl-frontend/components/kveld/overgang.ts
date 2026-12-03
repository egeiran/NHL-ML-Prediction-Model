/**
 * Prikkene på forsiden: maske → den blå linja → rutenettet med treff.
 *
 * Rullingen bestemmer når det skjer. Overgangen spilles alltid ferdig, uansett om
 * rullingen stopper, så det finnes ingen mellomtilstand. Under 700 px og med
 * redusert bevegelse står masken, linja og rutenettet stille.
 *
 * Alt går på én tidslinje `v`: 0 er masken, 1 er linja og 2 er rutenettet. Snur
 * rullingen, går `v` samme vei tilbake: prikkene går inn i enden av linja der de
 * kom ut, og ut av toppen til masken. I ro vises de vanlige elementene. I
 * bevegelse tegnes prikkene og linja samlet på et lerret (`lib/strom.ts`).
 *
 * Det kommer én prikk ut av linja for hver kamp, så rutenettet er tomt til de
 * lander, uansett hvor mange kamper det er. Tallet over teller dem som har landet.
 */

import { ruteFor } from '@/lib/prognoser';
import {
    front,
    hel,
    inn,
    innVed,
    langsPunkter,
    mykt,
    rett,
    rettVed,
    samlet,
    stiPunkter,
    ut,
    utVed,
    ved,
    type Bane,
    type Inn,
    type Punkt,
    type Ut,
} from '@/lib/strom';
import { MASKE } from './maske';

type Stilling = 'maske' | 'linje' | 'rute';

export interface Deler {
    rot: HTMLElement;
    maske: HTMLElement;
    lerret: HTMLCanvasElement;
    /** Den blå linja og seksjonen rundt. `null` uten kamper. */
    sti: SVGPathElement | null;
    kamper: HTMLElement | null;
    /** Rutenettet. `null` før sesongens første resultat. */
    rute: HTMLElement | null;
    /** Tallet over rutenettet. `data-fasit` er teksten når alle har landet. */
    tall: HTMLElement | null;
    /** Klassen som skjuler rutene til prikkene har landet. */
    tom: string;
    /** Klassen på en rute der modellen traff. */
    fylt: string;
}

const MIN_BREDDE = 700;
/** Tykkelsen på linja, og diameteren på en prikk i masken. */
const STREK = 4;
const PRIKK = 9;
const TYNN = STREK / PRIKK;
/** Så lenge bruker farten på å endre seg når rullingen starter eller snur. */
const TREGHET = 90;
const TONER = 16;
/** Så nær ruta, i piksler, er en prikk landet. Den telles litt før, så tallet vokser jevnt. */
const LANDET = 3;
const TELLES = 0.9;
const MAKS_PIKSLER = 18e6;

const VED: Record<Stilling, number> = { maske: 0, linje: 1, rute: 2 };

interface Form {
    bredde: number;
    høyde: number;
    hjem: Punkt[];
    linje: Bane | null;
    inn: Inn | null;
    /** Fra enden av linja, eller rett fra masken når det ikke er noen linje. */
    ut: Ut | null;
    /** Ruta hver prikk i `ut` lander i. */
    celler: number[];
    /** Størrelsen i rutenettet, som andel av en prikk i masken. */
    ruteK: number;
}

export function startOvergang({ rot, maske, lerret, sti, kamper, rute, tall, tom, fylt }: Deler): () => void {
    const tegner = lerret.getContext('2d');
    const antall = MASKE.length;
    const ro = window.matchMedia('(prefers-reduced-motion: reduce)');
    const stil = getComputedStyle(document.documentElement);
    const [SLATE, BLÅ, IS, RING] = ['--slate', '--bla', '--is', '--ring-mork'].map((navn) => stil.getPropertyValue(navn).trim());
    const tilBlå = toner(SLATE, BLÅ);
    const tilIs = toner(BLÅ, IS);
    const tilIsRett = toner(SLATE, IS);

    let stilling: Stilling = 'maske';
    let v = 0;
    let fart = 0;
    let spiller = false;
    let første = true;
    let form: Form | null = null;
    let rulleramme = 0;
    let ramme = 0;
    let sist = 0;
    let anker = 0;

    const kanSpille = () => !!tegner && !ro.matches && rot.getBoundingClientRect().width >= MIN_BREDDE;

    /** `n` farger fra a til b. */
    function toner(a: string, b: string): string[] {
        const rgb = [a, b].map((f) => {
            if (!tegner) return [0, 0, 0];
            tegner.fillStyle = f;
            const hex = String(tegner.fillStyle);
            return [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16));
        });
        return Array.from({ length: TONER }, (_, i) => {
            const t = i / (TONER - 1);
            return `rgb(${rgb[0].map((x, k) => Math.round(x + (rgb[1][k] - x) * t)).join(' ')})`;
        });
    }

    /** Hvor alt står, regnet fra øverst til venstre i `rot`. */
    function mål(): Form {
        const r = rot.getBoundingClientRect();
        const m = maske.getBoundingClientRect();
        // En prikk er 9 px med margen −4, så midten ligger en halv piksel inn.
        const hjem = MASKE.map(([x, y]) => ({
            x: m.left - r.left + x * m.width + 0.5,
            y: m.top - r.top + y * m.height + 0.5,
        }));
        const ruter = rute
            ? Array.from(rute.children, (c, celle) => {
                  const b = c.getBoundingClientRect();
                  return {
                      x: b.left - r.left + b.width / 2,
                      y: b.top - r.top + b.height / 2,
                      k: b.width / PRIKK,
                      celle,
                  };
              })
            : [];
        const tavle = sti?.ownerSVGElement;
        let linje: Bane | null = null;
        if (sti && tavle) {
            const b = tavle.getBoundingClientRect();
            const vb = tavle.viewBox.baseVal;
            linje = langsPunkter(
                stiPunkter(sti.getAttribute('d') ?? '', 48).map((p) => ({
                    x: b.left - r.left + (p.x / vb.width) * b.width,
                    y: b.top - r.top + (p.y / vb.height) * b.height,
                })),
            );
        }
        const ende = linje ? ved(linje, linje.lengde) : null;
        const ruteK = ruter.length ? ruter[0].k : 1;
        // De ytterste kommer ut først, så de nærmeste går inn i linja først på vei tilbake.
        if (ende) ruter.sort((a, b) => Math.hypot(b.x - ende.x, b.y - ende.y) - Math.hypot(a.x - ende.x, a.y - ende.y));
        // Uten linje kommer prikkene rett fra masken. Da deler noen kamper prikk, eller noen prikker kamp.
        const n = ende ? ruter.length : Math.max(antall, ruter.length);
        const plasser = Array.from({ length: ruter.length ? n : 0 }, (_, i) => ruter[ruteFor(i, n, ruter.length)]);
        const fra = plasser.map((_, i) => hjem[ruteFor(i, n, antall)]);
        return {
            bredde: r.width,
            høyde: r.height,
            hjem,
            linje,
            inn: linje ? inn(hjem, ved(linje, 0), linje.lengde) : null,
            ut: plasser.length ? (ende ? ut(ende, plasser) : rett(fra, plasser)) : null,
            celler: plasser.map((p) => p.celle),
            ruteK,
        };
    }

    /** Millisekunder per enhet av `v` der den er nå. */
    function varighet(f: Form, opp: boolean): number {
        if (!f.inn) return f.ut ? f.ut.tid / 2 : 1;
        return (v < 1 || (v === 1 && !opp) ? f.inn.tid : f.ut?.tid) ?? 1;
    }

    function hvile() {
        cancelAnimationFrame(ramme);
        ramme = 0;
        sist = 0;
        spiller = false;
        stilling = 'maske';
        v = 0;
        fart = 0;
        maske.style.opacity = '';
        lerret.style.display = '';
        if (sti) sti.style.opacity = '';
        rute?.classList.remove(tom);
        visTall();
    }

    /** Tallet over rutenettet: det som har landet, eller fasiten uten argumenter. */
    function visTall(treff = 0, landet = 0, fasit = true) {
        const tekst = tall?.firstChild;
        if (!tall || !tekst) return;
        tall.style.opacity = fasit || landet ? '' : '0';
        tekst.nodeValue = fasit ? (tall.dataset.fasit ?? '') : `${treff} av ${landet}`;
    }

    /** Viser det som står i ro, og lerretet når noe beveger seg. */
    function vis() {
        const iMasken = v <= 0;
        const iRutene = v >= 2;
        const iRo = iMasken || iRutene || (v === 1 && !!sti);
        maske.style.opacity = iMasken ? '' : '0';
        if (sti) sti.style.opacity = v >= 1 ? '' : '0';
        rute?.classList.toggle(tom, !iRutene);
        if (iRutene || v <= 1) visTall(0, 0, iRutene);
        // Lerretet tones ut over rutenettet. Andre veien byttes de i samme bilde.
        lerret.style.display = iRo && !iRutene ? '' : 'block';
        lerret.style.transition = iRutene ? '' : 'none';
        lerret.style.opacity = iRutene ? '0' : '1';
    }

    /** Legger lerretet der det synes. Det følger sida, og flyttes bare ved behov. */
    function plasser(f: Form): number {
        const vh = window.innerHeight;
        const s = -rot.getBoundingClientRect().top;
        const høyde = Math.min(Math.ceil(vh * 1.3), Math.floor(f.høyde));
        const skala = Math.min(window.devicePixelRatio || 1, 2, Math.sqrt(MAKS_PIKSLER / (f.bredde * høyde)));
        const [w, h] = [Math.round(f.bredde * skala), Math.round(høyde * skala)];
        const størst = Math.floor(f.høyde) - høyde;
        const passer = anker <= Math.max(0, s) && Math.min(s + vh, f.høyde) <= anker + høyde + 1 && anker <= størst;
        if (lerret.width !== w || lerret.height !== h) {
            lerret.width = w;
            lerret.height = h;
            lerret.style.height = `${høyde}px`;
        } else if (passer) {
            return skala;
        }
        anker = Math.round(Math.max(0, Math.min(størst, s - vh * 0.15)));
        lerret.style.top = `${anker}px`;
        return skala;
    }

    function tegn(f: Form) {
        if (!tegner) return;
        const skala = plasser(f);
        tegner.setTransform(1, 0, 0, 1, 0, 0);
        tegner.clearRect(0, 0, lerret.width, lerret.height);
        tegner.setTransform(skala, 0, 0, skala, 0, -anker * skala);

        // Prikkene samles etter farge, så det blir få fyllinger.
        const bøtter: [number, number, number][][] = Array.from({ length: TONER }, () => []);
        const prikk = (p: Punkt, k: number, tone: number) =>
            bøtter[Math.round(tone * (TONER - 1))].push([p.x, p.y, (PRIKK / 2) * k]);
        let farger = tilBlå;

        if (f.inn && f.linje && v < 1) {
            const t = v * f.inn.tid;
            tegnLinje(f.linje, hel(f.inn, t));
            const spiss = front(f.inn, t);
            for (let i = 0; i < antall; i += 1) {
                const d = innVed(f.inn, i, t);
                if (d > spiss) continue;
                const bane = f.inn.baner[i];
                const [zf, zk] = [Math.min(260, bane.lengde), Math.min(180, bane.lengde)];
                const p = d < 0 ? ved(bane, bane.lengde + d) : ved(f.linje, d);
                prikk(p, 1 + (TYNN - 1) * mykt((d + zk) / (zk + 180)), mykt((d + zf) / zf));
            }
        } else if (f.ut) {
            const t = f.inn ? (v - 1) * f.ut.tid : (v / 2) * f.ut.tid;
            farger = f.inn ? tilIs : tilIsRett;
            const landet = new Set<number>();
            let treff = 0;
            tegner.strokeStyle = RING;
            tegner.lineWidth = 2;
            tegner.beginPath();
            for (let i = 0; i < f.ut.baner.length; i += 1) {
                const bane = f.ut.baner[i];
                const d = f.inn ? utVed(f.ut, i, t) : rettVed(f.ut, i, t);
                if (f.inn && d <= 0) continue;
                const del = d / (bane.lengde || 1);
                const start = f.inn ? TYNN : 1;
                if (d >= TELLES * bane.lengde) {
                    const celle = f.celler[i];
                    const traff = rute?.children[celle]?.classList.contains(fylt) ?? false;
                    if (traff && !landet.has(celle)) treff += 1;
                    landet.add(celle);
                    if (!traff && bane.lengde - d < LANDET) {
                        // En bom blir en tom ring i det den lander.
                        const p = ved(bane, bane.lengde);
                        const radius = (PRIKK / 2) * f.ruteK - 1;
                        tegner.moveTo(p.x + radius, p.y);
                        tegner.arc(p.x, p.y, radius, 0, 2 * Math.PI);
                        continue;
                    }
                }
                prikk(ved(bane, d), start + (f.ruteK - start) * mykt(del), mykt(d / Math.min(320, bane.lengde || 1)));
            }
            tegner.stroke();
            if (v < 2) visTall(treff, landet.size, false);
        }
        bøtter.forEach((bøtte, i) => {
            if (!bøtte.length) return;
            tegner.fillStyle = farger[i];
            tegner.beginPath();
            for (const [x, y, r] of bøtte) {
                tegner.moveTo(x + r, y);
                tegner.arc(x, y, r, 0, 2 * Math.PI);
            }
            tegner.fill();
        });
    }

    function tegnLinje(linje: Bane, d: number) {
        if (!tegner || d <= 0) return;
        tegner.strokeStyle = BLÅ;
        tegner.lineWidth = STREK;
        tegner.lineJoin = 'round';
        tegner.beginPath();
        tegner.moveTo(linje.x[0], linje.y[0]);
        for (let k = 1; k < linje.l.length && linje.l[k] < d; k += 1) tegner.lineTo(linje.x[k], linje.y[k]);
        const slutt = ved(linje, d);
        tegner.lineTo(slutt.x, slutt.y);
        tegner.stroke();
    }

    /** På vei opp hoppes det over det som skjer nedenfor vinduet, så masken ikke venter. */
    function utenforSyne(f: Form) {
        if (!f.inn || !f.linje || stilling === 'rute') return;
        const bunn = window.innerHeight - rot.getBoundingClientRect().top;
        if (stilling === 'maske' && v > 1 && ved(f.linje, f.linje.lengde).y > bunn + 60) v = 1;
        if (stilling !== 'maske' || v > 1) return;
        const ferdig = samlet(f.inn);
        let t = v * f.inn.tid;
        while (t - 16 > ferdig && ved(f.linje, hel(f.inn, t - 16)).y > bunn + 60) t -= 16;
        v = t / f.inn.tid;
    }

    function steg(nå: number) {
        ramme = 0;
        // Et hakk i nettleseren gjør bevegelsen kortvarig tregere, ikke hakkete.
        const dt = sist ? Math.max(0, Math.min(40, nå - sist)) : 16;
        sist = nå;
        form ??= mål();
        utenforSyne(form);
        const til = VED[stilling];
        const retning = Math.sign(til - v);
        // Er rullingen allerede forbi neste ledd, går det litt raskere dit.
        const ønsket = retning * (sti && Math.abs(til - v) > 1 ? 1.7 : 1);
        fart += (ønsket - fart) * (1 - Math.exp(-dt / TREGHET));
        const ny = v + (fart * dt) / varighet(form, fart > 0);
        if (Math.sign(til - ny) === retning) v = Math.max(0, Math.min(2, ny));
        else {
            v = til;
            fart = 0;
        }
        tegn(form);
        vis();
        if (v !== til) ramme = requestAnimationFrame(steg);
        else sist = 0;
    }

    function gå(ny: Stilling, straks: boolean) {
        stilling = ny;
        if (straks) {
            cancelAnimationFrame(ramme);
            ramme = 0;
            sist = 0;
            v = VED[ny];
            fart = 0;
            // Et halvferdig bilde skal ikke tones ut oppå det nye.
            tegner?.setTransform(1, 0, 0, 1, 0, 0);
            tegner?.clearRect(0, 0, lerret.width, lerret.height);
            vis();
        } else if (!ramme) {
            form = null;
            ramme = requestAnimationFrame(steg);
        }
    }

    function sjekk() {
        rulleramme = 0;
        if (!kanSpille()) {
            if (spiller) hvile();
            return;
        }
        if (!spiller) {
            spiller = true;
            vis();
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
        const straks = første;
        første = false;
        if (ny === stilling) return;
        // Et hopp forbi linja (End, Home, lenker) spilles ikke.
        const hopp = harLinje && ny !== 'linje' && stilling !== 'linje';
        gå(ny, straks || hopp);
    }

    const påRulling = () => {
        if (!rulleramme) rulleramme = requestAnimationFrame(sjekk);
    };
    const påNytt = () => {
        form = null;
        påRulling();
    };

    // Fonten og dataene kan flytte på alt, så målene tas på nytt.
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
        cancelAnimationFrame(rulleramme);
        hvile();
    };
}
