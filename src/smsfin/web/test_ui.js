// node src/smsfin/web/test_ui.js [path-to-js ...]   (defaults to ui.js)
const fs = require('fs'), assert = require('assert');
const files = process.argv.length > 2 ? process.argv.slice(2) : [__dirname + '/ui.js'];
const code = files.map(f => fs.readFileSync(f, 'utf8').replace(/```(js|javascript)?/g, '')).join('\n');
const ex = new Function(code + '\nreturn {acctName: typeof acctName!=="undefined"?acctName:null, groupByDay: typeof groupByDay!=="undefined"?groupByDay:null, statusSummary: typeof statusSummary!=="undefined"?statusSummary:null};')();
const res = [];
function t(name, fn) { try { fn(); res.push('PASS ' + name); } catch (e) { res.push('FAIL ' + name + ': ' + e.message); } }
if (ex.acctName) {
  const a = ex.acctName;
  t('dbbl card', () => assert.strictEqual(a('DBBL-1002'), 'DBBL card ·1002'));
  t('nrb card', () => assert.strictEqual(a('NRB-1001'), 'NRB card ·1001'));
  t('ebl card', () => assert.strictEqual(a('EBL-1004'), 'EBL card ·1004'));
  t('dhaka card', () => assert.strictEqual(a('DHAKACARD-1234'), 'Dhaka Bank card ·1234'));
  t('dhaka account', () => assert.strictEqual(a('DHAKA'), 'Dhaka Bank account'));
  t('bkash', () => assert.strictEqual(a('BKASH'), 'bKash'));
  t('bkash loan', () => assert.strictEqual(a('BKASH-LOAN'), 'bKash loan'));
  t('pathao', () => assert.strictEqual(a('PATHAO'), 'Pathao Pay'));
  t('dbbl alone', () => assert.strictEqual(a('DBBL'), 'DBBL'));
  t('unknown unchanged', () => assert.strictEqual(a('XYZ'), 'XYZ'));
  t('empty safe', () => assert.strictEqual(a(''), ''));
}
if (ex.groupByDay) {
  const g = ex.groupByDay, today = new Date(2026, 10, 27);
  const R = [
    {ts: '2026-11-27 09:00', amount: 100, type: 'spend', dir: -1},
    {ts: '2026-11-27 08:00', amount: 50, type: 'income', dir: 1},
    {ts: '2026-11-26 10:00', amount: 30, type: 'spend', dir: -1},
    {ts: '2026-11-20 10:00', amount: 20, type: 'transfer', dir: -1}];
  t('groups by day, keeps order', () => { const r = g(R, today); assert.strictEqual(r.length, 3); assert.strictEqual(r[0].rows.length, 2); });
  t('labels', () => { const r = g(R, today); assert.strictEqual(r[0].label, 'Today'); assert.strictEqual(r[1].label, 'Yesterday'); assert.strictEqual(r[2].label, 'Fri 20 Nov'); });
  t('net = in - out, transfers excluded', () => { const r = g(R, today); assert.strictEqual(r[0].net, -50); assert.strictEqual(r[1].net, -30); assert.strictEqual(r[2].net, 0); });
  t('date key', () => assert.strictEqual(g(R, today)[0].date, '2026-11-27'));
  t('empty', () => assert.deepStrictEqual(g([], today), []));
  t('other year shows year', () => assert.strictEqual(g([{ts: '2025-03-02 10:00', amount: 1, type: 'spend', dir: -1}], today)[0].label, 'Sun 2 Mar 2025'));
  t('no mutation', () => { const c = JSON.stringify(R); g(R, today); assert.strictEqual(JSON.stringify(R), c); });
}
if (ex.statusSummary) {
  const s = ex.statusSummary, today = new Date(2026, 10, 27);
  const H = [{level: 'ok', text: 'Telegram is connected'}, {level: 'bad', text: 'No new SMS for 8 days (last: 2026-11-19). Check the IFTTT applet on your phone.'}, {level: 'warn', text: 'No recent backup of your data'}];
  const A = ['📅 BKASH-LOAN due in 5 day(s) (02 Dec): Tk 412.95'];
  const G = ['⏰ No SMS received since 19 Nov 2026 – check the IFTTT applet', '🕳️ No SMS data 09 Jul 2026 – 31 Jul 2026 (23 days) – check IFTTT uploads', '🕳️ No SMS data 14 Nov 2026 – 20 Nov 2026 (7 days) – check IFTTT uploads'];
  t('worst level wins', () => assert.strictEqual(s(H, A, G, today).level, 'bad'));
  t('all ok', () => { const r = s([{level: 'ok', text: 'x'}], [], [], today); assert.strictEqual(r.level, 'ok'); assert.strictEqual(r.items.length, 0); assert.ok(r.headline.length > 0); });
  t('headline counts problems', () => assert.strictEqual(s(H, A, G, today).headline, '3 things need attention'));
  t('feed-stale gap duplicate of health removed', () => assert.ok(!s(H, A, G, today).items.some(i => i.text.startsWith('⏰'))));
  t('recent gap kept as item', () => assert.ok(s(H, A, G, today).items.some(i => i.text.includes('14 Nov 2026'))));
  t('old gaps go to older', () => { const r = s(H, A, G, today); assert.strictEqual(r.older.length, 1); assert.ok(r.older[0].includes('09 Jul 2026')); assert.ok(!r.items.some(i => i.text.includes('09 Jul'))); });
  t('due reminders are info items', () => assert.ok(s(H, A, G, today).items.some(i => i.level === 'info' && i.text.includes('BKASH-LOAN'))));
  t('ok health lines never listed', () => assert.ok(!s(H, A, G, today).items.some(i => i.text.includes('Telegram'))));
  t('missing inputs safe', () => assert.strictEqual(s(undefined, undefined, undefined, today).level, 'ok'));
  t('bad items sorted before warn before info', () => { const l = s(H, A, G, today).items.map(i => i.level); assert.deepStrictEqual(l, [...l].sort((x, y) => ['bad', 'warn', 'info'].indexOf(x) - ['bad', 'warn', 'info'].indexOf(y))); });
}
console.log(res.join('\n'));
process.exit(res.some(r => r.startsWith('FAIL')) ? 1 : 0);
