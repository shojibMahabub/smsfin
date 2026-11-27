// node src/smsfin/web/test_filters.js [path-to-js ...]   (defaults to filters.js)
const fs = require('fs'), assert = require('assert');
const files = process.argv.length > 2 ? process.argv.slice(2) : [__dirname + '/filters.js'];
const code = files.map(f => fs.readFileSync(f, 'utf8').replace(/```(js|javascript)?/g, '')).join('\n');
const {applyFilters, aggregate, datePresets} = new Function(code + '\nreturn {applyFilters: typeof applyFilters!=="undefined"?applyFilters:null, aggregate: typeof aggregate!=="undefined"?aggregate:null, datePresets: typeof datePresets!=="undefined"?datePresets:null};')();
const T = [
  {ts: '2026-10-31 23:00', account: 'A', merchant: 'Turfa Foods', category: 'Food', type: 'spend', amount: 100},
  {ts: '2026-11-01 08:00', account: 'A', merchant: 'Turfa Foods', category: 'Food', type: 'spend', amount: 200},
  {ts: '2026-11-05 08:00', account: 'B', merchant: 'Daraz', category: 'Shopping', type: 'spend', amount: 500},
  {ts: '2026-11-07 08:00', account: 'B', merchant: 'Salary', category: '', type: 'income', amount: 9000},
  {ts: '2026-11-08 08:00', account: 'A', merchant: 'bKash add', category: 'Transfers', type: 'transfer', amount: 700}];
const res = [];
function t(name, fn) { try { fn(); res.push('PASS ' + name); } catch (e) { res.push('FAIL ' + name + ': ' + e.message); } }
if (applyFilters) {
  t('filter dates inclusive', () => assert.strictEqual(applyFilters(T, {from: '2026-11-01', to: '2026-11-05'}).length, 2));
  t('filter empty = all', () => assert.strictEqual(applyFilters(T, {}).length, 5));
  t('filter account', () => assert.strictEqual(applyFilters(T, {accounts: ['B']}).length, 2));
  t('category shows only spending in that category', () => assert.strictEqual(applyFilters(T, {categories: ['Shopping']}).length, 1));
  t('types', () => assert.strictEqual(applyFilters(T, {types: ['income']}).length, 1));
  t('search merchant/account', () => assert.strictEqual(applyFilters(T, {q: 'TURFA'}).length, 2));
  t('no mutation', () => { const c = JSON.stringify(T); applyFilters(T, {q: 'x'}); assert.strictEqual(JSON.stringify(T), c); });
}
if (aggregate) {
  t('aggregate totals', () => { const a = aggregate(T); assert.strictEqual(a.spent, 800); assert.strictEqual(a.received, 9000); });
  t('aggregate months', () => { const a = aggregate(T); assert.deepStrictEqual(a.byMonth.map(x => x.m), ['2026-10', '2026-11']); assert.strictEqual(a.byMonth[1].spent, 700); });
  t('aggregate categories desc', () => { const a = aggregate(T); assert.deepStrictEqual(a.byCategory.map(x => x.name), ['Shopping', 'Food']); });
  t('aggregate merchants', () => { const a = aggregate(T); assert.strictEqual(a.topMerchants[1].count, 2); assert.strictEqual(a.topMerchants[1].value, 300); });
  t('aggregate accounts', () => { const a = aggregate(T); assert.deepStrictEqual(a.byAccount, [{name: 'B', spent: 500}, {name: 'A', spent: 300}]); });
  t('aggregate empty', () => { const a = aggregate([]); assert.strictEqual(a.spent, 0); assert.deepStrictEqual(a.byMonth, []); });
}
if (datePresets) {
  t('presets', () => { const p = datePresets(new Date(2026, 0, 15)); assert.deepStrictEqual(p.map(x => x.id), ['this-month', 'last-month', 'last-30', 'last-90', 'ytd', 'all']);
    assert.strictEqual(p[0].from, '2026-01-01'); assert.strictEqual(p[0].to, '2026-01-15');
    assert.strictEqual(p[1].from, '2025-12-01'); assert.strictEqual(p[1].to, '2025-12-31');
    assert.strictEqual(p[2].from, '2025-12-17'); assert.strictEqual(p[4].from, '2026-01-01');
    assert.strictEqual(p[5].from, null); assert.strictEqual(p[5].to, null); });
}
console.log(res.join('\n')); process.exit(res.some(r => r.startsWith('FAIL')) ? 1 : 0);
