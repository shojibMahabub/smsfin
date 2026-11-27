// acctName: written by the OmniRoute team (ui_acct, passed review)
function acctName(code) {
  if (code == null) return "";
  const dot = "·";
  switch (code) {
    case "DBBL-1002":
      return `DBBL card ${dot}1002`;
    case "NRB-1001":
      return `NRB card ${dot}1001`;
    case "EBL-1004":
      return `EBL card ${dot}1004`;
    case "DHAKACARD-1234":
      return `Dhaka Bank card ${dot}1234`;
    case "DHAKA":
      return "Dhaka Bank account";
    case "BKASH":
      return "bKash";
    case "BKASH-LOAN":
      return "bKash loan";
    case "PATHAO":
      return "Pathao Pay";
    case "DBBL":
      return "DBBL";
    default:
      return code;
  }
}

// groupByDay: written by the manager (the team's version failed review)
function groupByDay(rows, today) {
  const W = ['Sun','Mon','Tue','Wed','Thu','Fri','Sat'], M = ['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];
  const key = d => d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0');
  const tk = key(today), yd = key(new Date(today.getFullYear(), today.getMonth(), today.getDate() - 1));
  const label = k => {
    if (k === tk) return 'Today';
    if (k === yd) return 'Yesterday';
    const [y, m, d] = k.split('-').map(Number), dow = new Date(Date.UTC(y, m - 1, d)).getUTCDay();
    return W[dow] + ' ' + d + ' ' + M[m - 1] + (y === today.getFullYear() ? '' : ' ' + y);
  };
  const out = [];
  for (const r of rows) {
    const k = String(r.ts).slice(0, 10);
    let g = out[out.length - 1];
    if (!g || g.date !== k) { g = {date: k, label: label(k), net: 0, rows: []}; out.push(g); }
    g.rows.push(r);
    if (r.type === 'income') g.net += r.amount; else if (r.type === 'spend') g.net -= r.amount;
  }
  return out;
}

// statusSummary: written by the manager (merges health, alerts and SMS-gap notes into one status)
function statusSummary(health, alerts, gaps, today) {
  const MON = {Jan: 0, Feb: 1, Mar: 2, Apr: 3, May: 4, Jun: 5, Jul: 6, Aug: 7, Sep: 8, Oct: 9, Nov: 10, Dec: 11};
  const items = [], older = [];
  let level = 'ok';
  for (const h of (health || [])) {
    if (!h || h.level === 'ok') continue;
    items.push({level: h.level === 'bad' ? 'bad' : 'warn', text: h.text});
    if (h.level === 'bad') level = 'bad'; else if (level === 'ok') level = 'warn';
  }
  for (const a of (alerts || [])) items.push({level: 'info', text: a});
  for (const g of (gaps || [])) {
    if (g.startsWith('⏰')) continue;
    const m = [...g.matchAll(/(\d{1,2}) ([A-Z][a-z]{2}) (\d{4})/g)].pop();
    const end = m && MON[m[2]] !== undefined ? new Date(+m[3], MON[m[2]], +m[1]) : null;
    const days = end ? (new Date(today.getFullYear(), today.getMonth(), today.getDate()) - end) / 864e5 : 0;
    if (end && days > 45) older.push(g); else items.push({level: 'warn', text: g});
  }
  const rank = {bad: 0, warn: 1, info: 2};
  items.sort((a, b) => rank[a.level] - rank[b.level]);
  const n = items.filter(i => i.level !== 'info').length;
  if (n && level === 'ok') level = 'warn';
  return {level, headline: n === 0 ? 'Everything is working' : n === 1 ? '1 thing needs attention' : n + ' things need attention', items, older};
}
