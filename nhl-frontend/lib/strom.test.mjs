/** Test av lib/strom.ts: node --experimental-strip-types lib/strom.test.mjs */
import assert from 'node:assert/strict';
import * as S from './strom.ts';

const nær = (a, b, tol, hva) => assert.ok(Math.abs(a - b) <= tol, `${hva}: ${a} mot ${b}`);
const N = 433;
const hjem = Array.from({ length: N }, (_, i) => ({ x: 1237 + 160 * Math.sin(i * 2.4), y: 600 - (i / (N - 1)) * 500 }));
const munning = { x: 1237, y: 700 };

/** Ingen prikk snur eller hopper: største steg på 1 ms. */
function jevn(f, tid, maks, hva) {
    let før = f(0);
    for (let t = 1; t <= tid + 1; t += 1) {
        const nå = f(t);
        assert.ok(nå >= før - 1e-6, `${hva} går bakover ved ${t}`);
        assert.ok(nå - før <= maks, `${hva} hopper ${nå - før} px ved ${t}`);
        før = nå;
    }
}

for (const linje of [600, 900, 2000, 4500, 9000]) {
    const s = S.inn(hjem, munning, linje);
    for (let i = 0; i < N; i += 1) {
        nær(S.innVed(s, i, 0), -s.baner[i].lengde, 1e-6, `prikk ${i} starter i masken`);
        assert.ok(S.innVed(s, i, s.tid) >= 0, `prikk ${i} er inne i linja`);
    }
    nær(S.front(s, 0), 0, 1e-9, 'linja er tom');
    nær(S.front(s, s.tid), linje, 1e-6, 'linja er full');
    nær(S.hel(s, s.tid), linje, 1e-6, 'linja er hel');
    // Linja slutter der den første prikken er, og ingen prikk er foran.
    for (let t = 0; t <= s.tid; t += 10) {
        const front = S.front(s, t);
        let først = -Infinity;
        for (let i = 0; i < N; i += 1) først = Math.max(først, S.innVed(s, i, t));
        nær(front, Math.max(0, først), 1e-6, `fronten ved ${t}`);
        assert.ok(S.hel(s, t) <= front + 1e-6, 'hel bak fronten');
    }
    for (let i = 1; i < N; i += 1) assert.ok(s.ankomst[i] > s.ankomst[i - 1], 'nederst først');
    const fart = linje / s.tegnetid;
    for (const i of [0, 60, 216, 432]) jevn((t) => S.innVed(s, i, t), s.tid, Math.max(3.2, fart * 2.2), `prikk ${i}`);
    jevn((t) => S.front(s, t), s.tid, fart * 2.2, 'fronten');
    jevn((t) => S.hel(s, t), s.tid, fart * 3, 'hel');
    // Fallet tar tid også når linja er lang, og de første 400 px av linja synes.
    for (const f of s.fall) assert.ok(f.tid >= 320, 'fallet er ikke for raskt');
    let t400 = 0;
    while (S.front(s, t400) < 400) t400 += 1;
    assert.ok(t400 - s.ankomst[0] > 90, `400 px på ${t400 - s.ankomst[0]} ms`);
    assert.ok(s.ankomst[N - 1] < 1300, `masken er tom etter ${s.ankomst[N - 1]} ms`);
    assert.ok(S.samlet(s) > s.ankomst[N - 1] && S.samlet(s) <= s.tid);
    for (let i = 0; i < N; i += 1) assert.ok(S.innVed(s, i, S.samlet(s)) >= 180, `prikk ${i} er like tynn som linja`);
    assert.ok(s.tid < 2100, `hele tar ${s.tid} ms`);
}

const ruter = Array.from({ length: N }, (_, i) => ({ x: 70 + (i % 41) * 33, y: 1300 + Math.floor(i / 41) * 33 }));
const ut = S.ut({ x: 815, y: 1000 }, ruter);
const rett = S.rett(hjem, ruter);
for (let i = 0; i < N; i += 1) {
    assert.equal(S.utVed(ut, i, 0), 0);
    assert.equal(S.rettVed(rett, i, 0), 0);
    for (const [s, f] of [[ut, S.utVed], [rett, S.rettVed]]) {
        const p = S.ved(s.baner[i], f(s, i, s.tid));
        nær(p.x, ruter[i].x, 1e-6, 'x');
        nær(p.y, ruter[i].y, 1e-6, 'y');
    }
}
// Alle kommer ut av, og går inn igjen i, enden av linja.
for (const b of ut.baner) assert.deepEqual(S.ved(b, 0), { x: 815, y: 1000 });
for (const i of [0, 216, 432]) {
    jevn((t) => S.utVed(ut, i, t), ut.tid, 5, 'ut');
    jevn((t) => S.rettVed(rett, i, t), rett.tid, 5, 'rett');
}
assert.ok(ut.tid < 1300 && rett.tid < 1300);

const b = S.kurve({ x: 0, y: 0 }, { x: 100, y: 200 }, 0.3, 0.45);
assert.deepEqual(S.ved(b, -1), { x: 0, y: 0 });
assert.deepEqual(S.ved(b, 1e9), { x: 100, y: 200 });

const p = S.stiPunkter('M81 0 C81 102.5 40 102.5 40 205 C40 300 -5.5 300 55.5 600', 10);
assert.equal(p.length, 21);
assert.deepEqual([p[0], p[10], p[20]], [{ x: 81, y: 0 }, { x: 40, y: 205 }, { x: 55.5, y: 600 }]);
nær(p[5].x, 60.5, 1e-9, 'midt');
assert.deepEqual(S.stiPunkter('', 4), []);
console.log('Alle tester passerte');
