/**
 * Regnestykket bak prikkene på forsiden. Rene funksjoner, ingen DOM.
 *
 * Masken, linja og rutenettet er samme strøm. Hvert ledd er en funksjon av tid
 * i millisekunder, så bevegelsen kan snus hvor som helst uten at noe hopper:
 *
 * - Inn: prikkene faller fra masken til toppen av linja, den nederste først, og
 *   følger linja videre. Linja er så lang som den første prikken har kommet.
 * - Ut: prikkene kommer ut av enden på linja og lander i rutenettet. Baklengs
 *   samles de og går inn i linja der de kom ut.
 */

export interface Punkt {
    x: number;
    y: number;
}

/** En kurve som punkter, med avstanden fra starten til hvert punkt. */
export interface Bane {
    x: Float64Array;
    y: Float64Array;
    l: Float64Array;
    lengde: number;
}

const DELER = 24;

const klem = (v: number, min: number, maks: number) => Math.max(min, Math.min(maks, v));

export function mykt(t: number): number {
    const c = klem(t, 0, 1);
    return c * c * (3 - 2 * c);
}

export function langsPunkter(punkter: readonly Punkt[]): Bane {
    const n = punkter.length;
    const bane: Bane = { x: new Float64Array(n), y: new Float64Array(n), l: new Float64Array(n), lengde: 0 };
    punkter.forEach((p, i) => {
        bane.x[i] = p.x;
        bane.y[i] = p.y;
        if (i) bane.l[i] = bane.l[i - 1] + Math.hypot(p.x - punkter[i - 1].x, p.y - punkter[i - 1].y);
    });
    bane.lengde = n ? bane.l[n - 1] : 0;
    return bane;
}

function bezier(p: readonly number[], t: number): Punkt {
    const s = 1 - t;
    const [a, b, c, d] = [s * s * s, 3 * s * s * t, 3 * s * t * t, t * t * t];
    return {
        x: a * p[0] + b * p[2] + c * p[4] + d * p[6],
        y: a * p[1] + b * p[3] + c * p[5] + d * p[7],
    };
}

/**
 * Kurve fra a til b som går loddrett i begge ender. `ut` og `inn` er hvor stor
 * del av høyden den holder seg loddrett i starten og slutten.
 */
export function kurve(a: Punkt, b: Punkt, ut: number, inn: number): Bane {
    const dy = b.y - a.y;
    const p = [a.x, a.y, a.x, a.y + dy * ut, b.x, b.y - dy * inn, b.x, b.y];
    return langsPunkter(Array.from({ length: DELER + 1 }, (_, i) => bezier(p, i / DELER)));
}

/** Punkter langs stien fra `kveldslinje` (M og C), uten å spørre nettleseren. */
export function stiPunkter(d: string, perBue: number): Punkt[] {
    const tall = (d.match(/-?\d+(?:\.\d+)?/g) ?? []).map(Number);
    if (tall.length < 2) return [];
    const ut: Punkt[] = [{ x: tall[0], y: tall[1] }];
    for (let i = 0; i + 8 <= tall.length; i += 6) {
        const p = tall.slice(i, i + 8);
        for (let k = 1; k <= perBue; k += 1) ut.push(bezier(p, k / perBue));
    }
    return ut;
}

/** Punktet `d` inn på banen. */
export function ved(bane: Bane, d: number): Punkt {
    const { x, y, l } = bane;
    const n = l.length;
    if (d <= 0) return { x: x[0], y: y[0] };
    if (d >= bane.lengde) return { x: x[n - 1], y: y[n - 1] };
    let lav = 0;
    let høy = n - 1;
    while (høy - lav > 1) {
        const m = (lav + høy) >> 1;
        if (l[m] <= d) lav = m;
        else høy = m;
    }
    const t = (d - l[lav]) / (l[høy] - l[lav] || 1);
    return { x: x[lav] + (x[høy] - x[lav]) * t, y: y[lav] + (y[høy] - y[lav]) * t };
}

/* -------------------------------------------------------------------------- */

/** Farten i munningen av linja, i piksler per millisekund. */
const FART = 0.9;
/** Hvor lenge masken renner ut: fra første til siste prikk går inn i linja. */
const TAPPING = 640;
/** Så lenge synes den siste prikken i linja før den er like tynn som den. */
const ETTER = 260;

/** Et fall som starter i ro og når munningen med omtrent `FART`. */
interface Fall {
    tid: number;
    potens: number;
}

function etFall(lengde: number, grunn: number, perPx: number, potens: [number, number]): Fall {
    const tid = grunn + perPx * lengde;
    return { tid, potens: klem((FART * tid) / Math.max(1, lengde), ...potens) };
}

export interface Inn {
    baner: Bane[];
    fall: Fall[];
    /** Når hver prikk går inn i linja. */
    ankomst: number[];
    linje: number;
    /** Tiden linja bruker fra toppen til enden. */
    tegnetid: number;
    tid: number;
}

/** Fra masken (nederste prikk først) til munningen av en linje som er `linje` px. */
export function inn(hjem: readonly Punkt[], munning: Punkt, linje: number): Inn {
    const baner = hjem.map((h) => kurve(h, munning, 0.3, 0.45));
    const fall = baner.map((b) => etFall(b.lengde, 320, 0.5, [1.7, 3.2]));
    const n = baner.length;
    const forst = Math.max(0, ...fall.map((f, i) => f.tid - (n > 1 ? (TAPPING * i) / (n - 1) : 0)));
    const ankomst = fall.map((_, i) => forst + (n > 1 ? (TAPPING * i) / (n - 1) : 0));
    const tegnetid = klem(linje / 2.8, 760, 1500);
    return { baner, fall, ankomst, linje, tegnetid, tid: forst + Math.max(TAPPING + ETTER, tegnetid) };
}

/** Hvor langt ned linja noe har kommet `t` ms etter at det gikk inn. */
export function nedLinja(s: Inn, t: number): number {
    const u = klem(t / s.tegnetid, 0, 1);
    const m0 = Math.min(1.1, (FART * s.tegnetid) / Math.max(1, s.linje));
    const m1 = 0.3;
    return s.linje * ((u * u * u - 2 * u * u + u) * m0 + u * u * (3 - 2 * u) + (u * u * u - u * u) * m1);
}

/** Avstanden langs fallet og linja, målt fra munningen. Negativ er over linja. */
export function innVed(s: Inn, i: number, t: number): number {
    const igjen = s.ankomst[i] - t;
    if (igjen <= 0) return nedLinja(s, -igjen);
    const { tid, potens } = s.fall[i];
    const u = klem(1 - igjen / tid, 0, 1);
    return s.baner[i].lengde * (u ** potens - 1);
}

/** Enden av linja. */
export function front(s: Inn, t: number): number {
    return nedLinja(s, t - s.ankomst[0]);
}

/**
 * Så langt ned er linja hel. Foran går de første prikkene som perler, og de tas
 * igjen når linja er ferdig.
 */
export function hel(s: Inn, t: number): number {
    const inne = t - s.ankomst[0];
    return nedLinja(s, inne - 70 * (1 - mykt((inne / s.tegnetid - 0.55) / 0.45)));
}

/** Når alle prikkene er borte i linja. Etter dette er det bare enden som vokser. */
export function samlet(s: Inn): number {
    return Math.min(s.tid, s.ankomst[s.ankomst.length - 1] + ETTER);
}

/* -------------------------------------------------------------------------- */

export interface Ut {
    baner: Bane[];
    fall: Fall[];
    /** Når hver prikk kommer ut av linja. */
    avgang: number[];
    tid: number;
}

const SPREDNING = 620;

/** Fra enden av linja til rutene. */
export function ut(ende: Punkt, ruter: readonly Punkt[]): Ut {
    const baner = ruter.map((r) => kurve(ende, r, 0.45, 0.35));
    const fall = baner.map((b) => etFall(b.lengde, 380, 0.28, [1.9, 3]));
    const n = baner.length;
    const avgang = baner.map((_, i) => (n > 1 ? (SPREDNING * i) / (n - 1) : 0));
    return { baner, fall, avgang, tid: Math.max(0, ...fall.map((f, i) => f.tid + avgang[i])) };
}

/** Hvor langt prikk `i` har kommet fra enden av linja. 0 er inne i den. */
export function utVed(s: Ut, i: number, t: number): number {
    const { tid, potens } = s.fall[i];
    const u = klem((t - s.avgang[i]) / tid, 0, 1);
    return s.baner[i].lengde * (1 - (1 - u) ** potens);
}

/** Rett fra masken til rutenettet, når det ikke er kamper og ingen linje. */
export function rett(hjem: readonly Punkt[], ruter: readonly Punkt[]): Ut {
    const baner = hjem.map((h, i) => kurve(h, ruter[i], 0.4, 0.4));
    const n = baner.length;
    const avgang = baner.map((_, i) => (n > 1 ? (260 * i) / (n - 1) : 0));
    return { baner, fall: baner.map(() => ({ tid: 820, potens: 1 })), avgang, tid: n ? 820 + avgang[n - 1] : 0 };
}

export function rettVed(s: Ut, i: number, t: number): number {
    return s.baner[i].lengde * mykt((t - s.avgang[i]) / s.fall[i].tid);
}
