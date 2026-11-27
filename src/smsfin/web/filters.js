// applyFilters: written by the OmniRoute dev team (js_filter_fix), reviewed + tested by the manager
function applyFilters(txns, f) {
    if (!f) return txns;
    return txns.filter(txn => {
        const dateMatch = (!f.from || txn.ts.slice(0, 10) >= f.from) && (!f.to || txn.ts.slice(0, 10) <= f.to);
        const accountMatch = !f.accounts || !f.accounts.length || f.accounts.includes(txn.account);
        const categoryMatch = !f.categories || !f.categories.length || (txn.type === 'spend' && f.categories.includes(txn.category));
        const typeMatch = !f.types || !f.types.length || f.types.includes(txn.type);
        const queryMatch = !f.q || txn.merchant.toLowerCase().includes(f.q.toLowerCase()) || txn.account.toLowerCase().includes(f.q.toLowerCase());
        return dateMatch && accountMatch && categoryMatch && typeMatch && queryMatch;
    });
}
// aggregate: written by the OmniRoute dev team (js_aggregate_fix2); manager changed the month key to ts.slice(0, 7)
function aggregate(txns) {
  let spent = 0, received = 0;
  const monthMap = new Map(), catMap = new Map(), merchMap = new Map(), accMap = new Map();

  txns.forEach(t => {
    const amt = t.amount;
    if (t.type === 'spend') {
      spent += amt;
      const m = t.ts.slice(0, 7);
      const c = t.category;
      const me = t.merchant;
      const a = t.account;
      monthMap.set(m, { spent: (monthMap.get(m)?.spent || 0) + amt, received: (monthMap.get(m)?.received || 0) });
      catMap.set(c, (catMap.get(c) || 0) + amt);
      merchMap.set(me, { val: (merchMap.get(me)?.val || 0) + amt, count: (merchMap.get(me)?.count || 0) + 1 });
      accMap.set(a, (accMap.get(a) || 0) + amt);
    } else if (t.type === 'income') {
      received += amt;
      const m = t.ts.slice(0, 7);
      monthMap.set(m, { spent: (monthMap.get(m)?.spent || 0), received: (monthMap.get(m)?.received || 0) + amt });
    }
  });

  return {
    spent,
    received,
    byMonth: [...monthMap.entries()].map(([m, v]) => ({ m, ...v })).sort((a, b) => a.m.localeCompare(b.m)),
    byCategory: [...catMap.entries()].map(([n, v]) => ({ name: n, value: v })).sort((a, b) => b.value - a.value),
    topMerchants: [...merchMap.entries()].map(([n, v]) => ({ name: n, value: v.val, count: v.count })).sort((a, b) => b.value - a.value).slice(0, 8),
    byAccount: [...accMap.entries()].map(([n, v]) => ({ name: n, spent: v })).sort((a, b) => b.spent - a.spent)
  };
}
// datePresets: written by the OmniRoute dev team (js_presets_fix2)
function datePresets(today) {
    const pad = n => n < 10 ? '0' + n : n;
    const fmt = d => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;

    const lastMonthStart = new Date(today.getFullYear(), today.getMonth() - 1, 1);
    const lastMonthEnd = new Date(today.getFullYear(), today.getMonth(), 0);

    const ytdStart = new Date(today.getFullYear(), 0, 1);

    const last30Start = new Date(today);
    last30Start.setDate(today.getDate() - 29);

    const last90Start = new Date(today);
    last90Start.setDate(today.getDate() - 89);

    return [
        { id: 'this-month', label: 'This month', from: fmt(new Date(today.getFullYear(), today.getMonth(), 1)), to: fmt(today) },
        { id: 'last-month', label: 'Last month', from: fmt(lastMonthStart), to: fmt(lastMonthEnd) },
        { id: 'last-30', label: 'Last 30 days', from: fmt(last30Start), to: fmt(today) },
        { id: 'last-90', label: 'Last 90 days', from: fmt(last90Start), to: fmt(today) },
        { id: 'ytd', label: 'This year', from: fmt(ytdStart), to: fmt(today) },
        { id: 'all', label: 'All time', from: null, to: null }
    ];
}
