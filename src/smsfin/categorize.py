from __future__ import annotations
import re
import sys
from pathlib import Path
if sys.version_info >= (3, 11):
    import tomllib
else:  # pragma: no cover
    import tomli as tomllib

CATEGORIES = ["Donation", "Food", "Groceries", "Health", "Transport", "Bills", "Subscriptions", "Shopping",
              "Education", "Cash", "Loans/Repayment", "Transfers", "Entertainment", "Other"]
_RULES_PATH = Path(__file__).resolve().parents[2] / "merchants.toml"

def _rules() -> dict:
    return tomllib.loads(_RULES_PATH.read_text(encoding="utf-8")).get("rules", {})

def rule_category(merchant: str):
    low = merchant.lower()
    best = None
    for k, v in _rules().items():
        if k in low and (best is None or len(k) > len(best[0])):
            best = (k, v)
    return best[1] if best else None

def _clean(name: str) -> str:
    return re.sub(r"\d{4,}", "", name).strip()

def override_keys(merchant: str, ts: str | None, amount_paisa: int | None) -> list:
    """Most specific first: this exact transaction, this merchant+amount, this merchant."""
    keys = []
    if ts is not None and amount_paisa is not None:
        keys.append(f"t|{merchant}|{ts}|{amount_paisa}")
    if amount_paisa is not None:
        keys.append(f"ma|{merchant}|{amount_paisa}")
    keys.append(f"m|{merchant}")
    return keys

def set_override(conn, scope: str, merchant: str, ts: str | None, amount_paisa: int | None, category: str | None) -> None:
    key = {"txn": override_keys(merchant, ts, amount_paisa)[0] if ts is not None and amount_paisa is not None else None,
           "amount": f"ma|{merchant}|{amount_paisa}" if amount_paisa is not None else None,
           "merchant": f"m|{merchant}"}.get(scope)
    if key is None:
        raise ValueError("bad scope")
    if category:
        conn.execute("insert or replace into cat_override values (?,?)", (key, category))
    else:
        conn.execute("delete from cat_override where key=?", (key,))
    conn.commit()

def categorize(conn, merchant: str, gemini=None, ts: str | None = None, amount_paisa: int | None = None) -> str:
    for k in override_keys(merchant, ts, amount_paisa):
        r = conn.execute("select category from cat_override where key=?", (k,)).fetchone()
        if r:
            return r[0]
    cat = rule_category(merchant)
    if cat:
        return cat
    row = conn.execute("select category from merchant_cat where merchant=?", (merchant,)).fetchone()
    if row:
        return row[0]
    if gemini is None or getattr(gemini, "failures", 0) >= 3:
        return "Other"
    prompt = ("Classify this merchant name into exactly one category from: " + ", ".join(CATEGORIES)
              + f". Merchant: {_clean(merchant)!r}. Answer with the category only.")
    try:
        ans = gemini.ask(prompt).strip()
    except Exception as e:
        print(f"[gemini categorize failed: {type(e).__name__}: {str(e)[:120]}]", file=sys.stderr)
        return "Other"
    if ans not in CATEGORIES:
        return "Other"
    conn.execute("insert or replace into merchant_cat values (?,?)", (merchant, ans))
    conn.commit()
    return ans

def prewarm(conn, gemini, batch: int = 60) -> None:
    """Categorize every unknown merchant in a few batched Gemini calls (instead of one call each)."""
    if gemini is None or getattr(gemini, "failures", 0) >= 3:
        return
    import json
    todo = []
    for (m,) in conn.execute("select distinct merchant from txn where kind in "
                             "('purchase','payment','withdrawal','fee')").fetchall():
        if rule_category(m) is None and not conn.execute(
                "select 1 from merchant_cat where merchant=?", (m,)).fetchone():
            todo.append(m)
    for i in range(0, len(todo), batch):
        chunk = todo[i:i + batch]
        prompt = ("Classify each merchant name into exactly one category from: " + ", ".join(CATEGORIES)
                  + ". Reply with ONLY a JSON object mapping each given name (exactly as written) to its category.\n"
                  + json.dumps(chunk, ensure_ascii=False))
        try:
            ans = gemini.ask(prompt)
            ans = ans[ans.index("{"): ans.rindex("}") + 1]
            mapping = json.loads(ans)
        except Exception as e:
            print(f"[gemini batch categorize failed: {type(e).__name__}: {str(e)[:120]}]", file=sys.stderr)
            return
        for m in chunk:
            if mapping.get(m) in CATEGORIES:
                conn.execute("insert or replace into merchant_cat values (?,?)", (m, mapping[m]))
        conn.commit()
