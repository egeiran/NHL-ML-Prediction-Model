/**
 * Test av lib/prognoser.ts. Bare Node:
 *
 *     node --experimental-strip-types lib/prognoser.test.mjs
 *
 * Reglene testes på egne rader. Til slutt sjekkes det at tallene
 * sida regner ut av predictions.json, er de samme som i accuracy.json.
 */

import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import * as P from './prognoser.ts';
import { dagMåned, kveldEtikett, heltallProsent, tallord } from './format.ts';

const kamp = (id, date, start, p, over = {}) => ({
    game_id: id, date, start_time: start, home: 'STL', away: 'PIT', p_ml_home: p,
    p_home: 0.4, p_draw: 0.2, p_away: 0.4, home_b2b: 0, away_b2b: 0,
    pick: p >= 0.5 ? 'home' : 'away', nt_pick: 'home', final: false,
    home_goals: null, away_goals: null, decided_in: null, winner: null, ...over,
});
const nå = Date.parse('2026-12-02T16:00:00Z');
const tester = [];
const test = (navn, fn) => tester.push([navn, fn]);

test('kveldens kamper er én nordamerikansk dag, også etter midnatt', () => {
    const rader = [
        kamp('3', '2026-12-03', '2026-12-04T00:00:00Z', 0.5),
        kamp('2', '2026-12-02', '2026-12-03T02:30:00Z', 0.6),
        kamp('1', '2026-12-02', '2026-12-03T00:30:00Z', 0.4),
    ];
    assert.deepEqual(P.kveldens(rader, nå).map((r) => r.game_id), ['1', '2']);
    // Første kamp er over, siste pågår: kvelden vises fortsatt samlet.
    assert.deepEqual(P.kveldens(rader, Date.parse('2026-12-03T05:00:00Z')).map((r) => r.game_id), ['1', '2']);
    // Alt er over, men resultatene er ikke ført: neste dag.
    assert.deepEqual(P.kveldens(rader, Date.parse('2026-12-03T07:00:00Z')).map((r) => r.game_id), ['3']);
    assert.deepEqual(P.kveldens([], nå), []);
});

test('sikreste kamp og prosenter', () => {
    const rader = [kamp('1', 'd', 's', 0.45), kamp('2', 'd', 's', 0.604), kamp('3', 'd', 's', 0.39)];
    assert.equal(P.sikreste(rader).game_id, '3');
    assert.deepEqual(P.favoritt(rader[2]), { lag: 'PIT', prosent: 61 });
    assert.deepEqual(P.favoritt(rader[1]), { lag: 'STL', prosent: 60 });
    assert.equal(P.sikreste([]), null);
    for (const p of [0.4986, 0.5, 0.5002, 0.005]) {
        const { home, away } = P.prosenter({ p_ml_home: p });
        assert.equal(home + away, 100);
    }
    // Modellens lag vises aldri under 50 %.
    for (const p of [0.499, 0.4951, 0.5, 0.5004]) assert.ok(P.favoritt(kamp('1', 'd', 's', p)).prosent >= 50);
});

test('kvelden følger programmet, også når prognosene mangler', () => {
    const program = [
        { date: '2026-12-01', games: 2, first: '2026-12-02T00:00:00Z', last: '2026-12-02T03:00:00Z' },
        { date: '2026-12-02', games: 3, first: '2026-12-03T00:30:00Z', last: '2026-12-03T02:30:00Z' },
        { date: '2026-12-03', games: 12, first: '2026-12-04T00:00:00Z', last: '2026-12-04T03:00:00Z' },
    ];
    const tre = ['1', '2', '3'].map((id) => kamp(id, '2026-12-02', '2026-12-03T01:00:00Z', 0.6));
    const alt = P.nesteKveld(tre, program, nå);
    assert.deepEqual([alt.kamper.length, alt.antall], [3, 3]);
    // Bare én av tre har prognose.
    const en = P.nesteKveld(tre.slice(0, 1), program, nå);
    assert.deepEqual([en.kamper.length, en.antall], [1, 3]);
    // Ingen av kveldens kamper har prognose, men morgendagens har: kvelden er fortsatt i kveld.
    const ingen = P.nesteKveld([kamp('9', '2026-12-03', '2026-12-04T00:00:00Z', 0.6)], program, nå);
    assert.deepEqual([ingen.kamper.length, ingen.antall, ingen.siste], [0, 3, '2026-12-03T02:30:00Z']);
    assert.equal(P.erSnart(ingen, nå), true);
    assert.equal(P.erSnart(P.nesteKveld([], program.slice(2), nå), nå), false);
    // Kvelden er i gang uten prognoser: da gjelder den neste.
    const iGang = Date.parse('2026-12-03T01:00:00Z');
    const neste = P.nesteKveld([kamp('9', '2026-12-03', '2026-12-04T00:00:00Z', 0.6)], program, iGang);
    assert.deepEqual([neste.kamper.length, neste.antall, neste.siste], [1, 12, '2026-12-04T03:00:00Z']);
    // En tidlig kamp er over og en sen mangler prognose: kvelden står.
    const lørdag = [{ date: '2026-12-05', games: 2, first: '2026-12-05T18:00:00Z', last: '2026-12-06T03:00:00Z' }];
    const tidlig = [kamp('5', '2026-12-05', '2026-12-05T18:00:00Z', 0.6)];
    const sent = P.nesteKveld(tidlig, lørdag, Date.parse('2026-12-06T01:00:00Z'));
    assert.deepEqual([sent.kamper.length, sent.antall], [1, 2]);
    // Programmet svarte ikke.
    assert.equal(P.nesteKveld(tre, [], nå).antall, 3);
    const tom = P.nesteKveld([], [], nå);
    assert.deepEqual([tom.kamper.length, tom.antall, tom.siste], [0, 0, null]);
    assert.equal(P.erSnart(tom, nå), false);
});

test('gamle tall oppdages', () => {
    assert.equal(P.erForeldet('2026-12-02T05:41:42.388845+00:00', nå), false);
    assert.equal(P.erForeldet('2026-12-01T03:00:00+00:00', nå), true);
});

test('traff, filter og uenighet', () => {
    const rader = [
        kamp('1', '2026-11-30', 'a', 0.6, { winner: 'home' }),
        kamp('2', '2026-11-30', 'b', 0.4, { winner: 'home' }),
        kamp('3', '2026-12-01', 'c', 0.4, { winner: 'away', nt_pick: null }),
        kamp('4', '2026-12-01', 'd', 0.4, { winner: 'away' }),
    ];
    const id = (r) => r.map((x) => x.game_id).join('');
    assert.equal(id(P.filtrer(rader, 'traff')), '134');
    assert.equal(id(P.filtrer(rader, 'bom')), '2');
    assert.equal(id(P.filtrer(rader, 'uenig')), '24');
    assert.equal(id(P.filtrer(rader, 'alle')), '1234');
    assert.equal(id(P.sammenlignbare(rader)), '124');
    assert.equal(id(P.sisteKveld(rader)), '34');
    assert.equal(P.traff(kamp('9', 'd', 's', 0.6)), false);
    const f = P.forlop(P.sammenlignbare(rader));
    assert.deepEqual(f, { model: [1, 1, 2], nt: [1, 2, 2], home: [1, 2, 2] });
    assert.equal(Math.round(P.andel(f.model, 2)), 67);
});

test('skalaen dekker alle kurvene og 50 prosent', () => {
    const f = { model: [1, 2, 2, 3], nt: [0, 1, 2, 3], home: [1, 1, 1, 2] };
    const { min, maks } = P.skala(f, 1);
    assert.ok(min <= 33 && maks >= 100);
    assert.equal(min % 2, 0);
    const flat = P.skala({ model: [], nt: [], home: [] }, 0);
    assert.ok(flat.min < 50 && flat.maks > 50);
    assert.ok(!P.linje([1], 10, 10, 0, 2).includes('NaN'));
    assert.equal(P.linje([0, 2], 10, 10, 0, 2), 'M0.0 10.0L10.0 0.0');
});

test('spill mot modellens lag', () => {
    const s = (selection, pick, winner, profit) => ({ selection, pick, winner, profit });
    const spill = [
        s('home', 'home', 'home', 135), s('home', 'away', 'away', -100),
        s('draw', 'home', 'home', -100), s('away', 'home', null, 0), s('away', null, 'home', -100),
    ];
    assert.equal(P.motFavoritten(spill).length, 1);
    assert.deepEqual(P.saldo(spill.slice(0, 2)), [0, 135, 35]);
});

test('etikettene holder avstand og rekkefølge', () => {
    const mål = [3, 4, 4.2, 20, 50, 50, 50, 97];
    const avstand = mål.map(() => 3);
    const ut = P.spre(mål, avstand, 2, 98);
    for (let i = 1; i < ut.length; i += 1) assert.ok(ut[i] - ut[i - 1] >= 3 - 1e-9);
    assert.ok(ut[0] >= 2 && ut[ut.length - 1] <= 98);
    assert.equal(ut[3], 20);
    assert.deepEqual(P.spre([], [], 0, 1), []);
});

test('kveldslinja går gjennom hver kamp', () => {
    const { sti, høyde } = P.kveldslinje([40, 61], 190, 110);
    assert.equal(høyde, 600);
    assert.ok(sti.startsWith('M81 0') && sti.includes(' 40 205') && sti.includes(' 61 395') && sti.endsWith('55.5 600'));
    assert.ok(P.kveldslinje([40], 190, 110, 84.2).sti.startsWith('M84.2 0 C84.2 '));
});

test('regnestykket går fra 50 til prosenten på forsiden', () => {
    const r = {
        goals_diff: 0.8, shots_diff: 14, home_b2b: 0, away_b2b: 0, home: 0.5363, goals: 0.6811, shots: 0.7961, rest: 0.7961,
    };
    const navn = { home: 'WSH', away: 'VAN' };
    assert.deepEqual(P.regnestykke(r, 'home', navn), [
        { navn: 'To like lag', nivå: 50, endring: 0 },
        { navn: 'Spiller hjemme', nivå: 54, endring: 4 },
        { navn: '0,8 mål bedre', nivå: 68, endring: 14 },
        { navn: '14 pp mer av skuddene', nivå: 80, endring: 12 },
        { navn: 'Ingen spilte i går', nivå: 80, endring: 0 },
    ]);
    const borte = P.regnestykke({ ...r, goals_diff: -0.04, shots_diff: -2.6, home_b2b: 1, rest: 0.365 }, 'away', navn);
    assert.deepEqual(borte.map((s) => s.navn), [
        'To like lag', 'Spiller borte', 'Like på mål', '3 pp mer av skuddene', 'WSH spilte i går',
    ]);
    assert.equal(borte[4].nivå, P.prosenter({ p_ml_home: 0.365 }).away);
    const svak = P.regnestykke({ ...r, goals_diff: -0.26, shots_diff: 0.4 }, 'home', navn);
    assert.deepEqual([svak[2].navn, svak[3].navn], ['0,3 mål svakere', 'Like på skudd']);
});

test('regnestykket fra M1 vises fortsatt', () => {
    const r = { elo_diff: 25.9, home_b2b: 0, away_b2b: 1, home: 0.5388, elo: 0.5862, rest: 0.637 };
    const navn = { home: 'VGK', away: 'UTA' };
    assert.deepEqual(P.regnestykke(r, 'home', navn), [
        { navn: 'To like lag', nivå: 50, endring: 0 },
        { navn: 'Spiller hjemme', nivå: 54, endring: 4 },
        { navn: '26 mer i Elo', nivå: 59, endring: 5 },
        { navn: 'UTA spilte i går', nivå: 64, endring: 5 },
    ]);
    const borte = P.regnestykke(
        { elo_diff: -92.7, home_b2b: 1, away_b2b: 1, home: 0.5388, elo: 0.3694, rest: 0.365 },
        'away',
        navn,
    );
    assert.deepEqual(borte.map((s) => s.navn), ['To like lag', 'Spiller borte', '93 mer i Elo', 'Begge spilte i går']);
    // .5 rundes som på forsiden, så de to sidene alltid viser samme tall.
    assert.equal(borte[3].nivå, P.prosenter({ p_ml_home: 0.365 }).away);
    assert.equal(P.regnestykke({ ...r, elo_diff: -10.6 }, 'home', navn)[2].navn, '11 mindre i Elo');
    assert.equal(P.regnestykke({ ...r, elo_diff: 0.2, away_b2b: 0 }, 'away', navn)[2].navn, 'Like i Elo');
    assert.equal(P.regnestykke({ ...r, away_b2b: 0 }, 'home', navn)[3].navn, 'Ingen spilte i går');
});

test('en kamp kan sees fra begge modellene', () => {
    const k = { model: 'A7', p_ml_home: 0.42, pick: 'away', steps: { goals: 1 }, p_ml_home_m1: 0.53, steps_m1: { elo: 1 } };
    assert.equal(P.settFra(k, 'A7'), k);
    const m1 = P.settFra(k, 'M1');
    assert.deepEqual([m1.p_ml_home, m1.pick, m1.steps], [0.53, 'home', { elo: 1 }]);
    assert.equal(P.settFra({ ...k, p_ml_home_m1: null }, 'M1'), null);
    // Før A7 var prognosen M1s. Random Forest kan ikke regnes på nytt.
    const gammel = { p_ml_home: 0.6, pick: 'home' };
    assert.equal(P.settFra(gammel, 'M1'), gammel);
    assert.equal(P.settFra(gammel, 'A7'), null);
    assert.equal(P.settFra({ ...gammel, model: 'RF', p_ml_home_m1: null }, 'M1'), null);
});

test('styrken er snittet av alle oppgjør', () => {
    const o = {
        'BOS-MTL': { prob_ml_home: 0.7, prob_ml_home_m1: 0.6 },
        'MTL-BOS': { prob_ml_home: 0.4, prob_ml_home_m1: null },
    };
    const a7 = P.styrker(o, 'A7');
    assert.equal(a7.BOS.toFixed(3), '0.650');
    assert.equal((a7.BOS + a7.MTL).toFixed(3), '1.000');
    assert.equal(P.styrker(o, 'M1').MTL.toFixed(3), '0.400');
});

test('modellbyttene havner mellom kampene', () => {
    const rader = ['2026-10-16', '2026-10-18', '2026-10-18', '2026-12-01'].map((date) => ({ date }));
    const bytter = [
        { date: '2026-10-18', from: 'RF', to: 'M1' },
        { date: '2026-12-03', from: 'M1', to: 'A7' },
    ];
    assert.deepEqual(P.bytteIndekser(rader, bytter), [1]);
    assert.deepEqual(P.bytteIndekser([], bytter), []);
});

test('prikkene finner en rute når antallet ikke er likt', () => {
    for (const ruter of [1, 2, 60, 433, 436, 1312]) {
        const treff = Array.from({ length: 433 }, (_, i) => P.ruteFor(i, 433, ruter));
        assert.ok(treff.every((r) => Number.isInteger(r) && r >= 0 && r < ruter));
        assert.equal(treff[0], 0);
        assert.equal(treff[432], ruter - 1);
        if (ruter <= 433) assert.equal(new Set(treff).size, ruter, 'alle ruter får en prikk');
    }
});

test('datoer og småord', () => {
    assert.equal(dagMåned('2026-12-01T03:00:00Z'), '1. desember');
    assert.equal(kveldEtikett('2026-12-03T02:30:00Z'), 'natt til 3. desember');
    assert.equal(kveldEtikett('2026-12-05T20:00:00Z'), '5. desember');
    assert.equal(heltallProsent(0.6044), '60 %');
    assert.equal(tallord(9), 'ni');
    assert.equal(tallord(23), '23');
});

test('radene og treffsikkerheten er enige', () => {
    const les = (fil) => JSON.parse(readFileSync(new URL(`../public/data/${fil}`, import.meta.url)));
    const { rows, upcoming, season } = les('predictions.json');
    const t = les('accuracy.json');
    assert.equal(t.season, season);
    assert.equal(t.coverage.predicted, rows.length);
    const same = P.sammenlignbare(rows);
    const f = P.forlop(same);
    const siste = (a) => a[a.length - 1] ?? 0;
    assert.equal(same.length, t.same.n);
    assert.equal(siste(f.model), t.same.model.hits);
    assert.equal(siste(f.nt), t.same.nt.hits);
    assert.equal(siste(f.home), t.same.home.hits);
    assert.equal(P.uenige(rows).length, t.same.disagree.n);
    assert.equal(P.uenige(rows).filter(P.traff).length, t.same.disagree.model.hits);
    for (const r of [...rows, ...upcoming]) assert.ok(P.favoritt(r).prosent >= 50);
});

let feil = 0;
for (const [navn, fn] of tester) {
    try {
        fn();
        console.log(`OK    ${navn}`);
    } catch (e) {
        feil += 1;
        console.log(`FEIL  ${navn}: ${e.message}`);
    }
}
console.log(feil ? `\n${feil} test(er) feilet` : '\nAlle tester passerte');
process.exit(feil ? 1 : 0);
