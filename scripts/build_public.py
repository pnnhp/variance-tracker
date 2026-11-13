"""Make the standalone public website (public/index.html) from the tracker page.

The tracker page runs inside Claude's dashboard. This swaps in a small stand-in
for the dashboard's helper ('dash'), summary-only settings, and group tables
instead of line tables, so the page runs on any web host from public/data.json.
"""
import re

src = open("index.html", encoding="utf-8").read()
s = src.replace('<meta name="dash-one-writer">\n', "")

# --- 1. Summary-only settings for each tracker (replaces the first script) -------------
config = r'''<script>
(function () {
  const sum = (f) => (rows) => rows.reduce((a, r) => a + (Number(r[f]) || 0), 0);
  const n = sum('n');
  const rate = (rows) => { const p = sum('parts_to_issue')(rows), x = sum('not_issued')(rows); return p ? Math.round((x / p) * 1000) / 10 : 0; };
  const byN = (a, b) => b.n - a.n;
  const S = {
    owo: { ds: 'owo', tab: 'open-wo', monthly: true, agg: n, unit: 'lines',
      kpis: [{ key: 'lines', fn: n }, { key: 'production', fn: (r) => { const t = n(r); return t ? Math.round(n(r.filter((x) => x.dept === 'Production')) / t * 1000) / 10 : 0; }, fmt: '.1f', suffix: '%' }],
      facets: ['cause', 'dept', 'manager', 'work_centre'], sort: byN, cols: ['month', 'cause', 'dept', 'manager', 'work_centre', 'n'] },
    oviss: { ds: 'oviss', tab: 'over-issues', monthly: true, agg: n, unit: 'lines',
      kpis: [{ key: 'lines', fn: n }, { key: 'cost', fn: (r) => Math.round(sum('cost')(r)), fmt: '$,.0f' }],
      facets: ['cause', 'error_type', 'zone', 'issue_type', 'area'], sort: (a, b) => b.cost - a.cost, cols: ['month', 'area', 'cause', 'error_type', 'n', 'cost'], money: ['cost'] },
    ovcom: { ds: 'ovcom', tab: 'over-completions', monthly: true, agg: n, unit: 'lines',
      kpis: [{ key: 'lines', fn: n }, { key: 'gantry', fn: (r) => n(r.filter((x) => x.zone === 'Gantry')) }],
      facets: ['zone', 'area'], sort: byN, cols: ['month', 'zone', 'area', 'n'] },
    pni: { ds: 'pni', tab: 'parts-not-issued', monthly: true, agg: n, unit: 'lines',
      kpis: [{ key: 'lines', fn: n }, { key: 'i_items', fn: (r) => n(r.filter((x) => x.issue_type === 'I (manual)')) }, { key: 'u_items', fn: (r) => n(r.filter((x) => x.issue_type === 'U (backflush)')) }],
      facets: ['responsible', 'issue_type', 'stocking_type'], sort: byN, cols: ['month', 'responsible', 'issue_type', 'stocking_type', 'n'] },
    iini: { ds: 'iini', tab: 'issue-rate', monthly: true, agg: rate, unit: '%', pct: true,
      kpis: [{ key: 'rate', fn: rate, fmt: '.1f', suffix: '%' }, { key: 'units', fn: n }, { key: 'parts', fn: sum('parts_to_issue') }, { key: 'not_issued', fn: sum('not_issued') }],
      facets: ['brand'], sort: (a, b) => b.not_issued - a.not_issued, cols: ['month', 'brand', 'n', 'parts_to_issue', 'not_issued', 'fail_rate'] },
    ri: { ds: 'ri', tab: 'remaining-inventory', monthly: true, agg: n, unit: 'lines',
      kpis: [{ key: 'lines', fn: n }, { key: 'value', fn: (r) => Math.round(sum('value')(r)), fmt: '$,.0f' }],
      facets: ['cause', 'sap_related', 'gl_cat'], sort: byN, cols: ['month', 'cause', 'sap_related', 'gl_cat', 'n', 'value'], money: ['value'] },
    opo: { ds: 'opo', tab: 'open-pos', monthly: false, agg: n, unit: 'lines',
      kpis: [{ key: 'lines', fn: n }, { key: 'contractor', fn: (r) => n(r.filter((x) => x.cause === 'Contractor Service')) }],
      facets: ['cause', 'buyer', 'brand', 'category'], sort: byN, cols: ['cause', 'buyer', 'brand', 'category', 'n'] },
  };
  const parseFacet = (v) => { if (!v) return null; const i = String(v).indexOf('|'); return i < 0 ? null : { dim: v.slice(0, i), val: v.slice(i + 1) }; };
  const monthLabel = (m) => (m ? d3.utcFormat('%b %Y')(new Date(m + '-01T00:00:00Z')) : '');
  const shortMonth = (m) => d3.utcFormat('%b')(new Date(m + '-01T00:00:00Z'));
  const fmtNum = (v, sec, key) => {
    const c = S[sec]; const k = key && c.kpis.find((x) => x.key === key);
    if (k) return d3.format(k.fmt || ',')(v) + (k.suffix || '');
    return c.pct ? d3.format('.1f')(v) + '%' : d3.format(',')(v);
  };
  window.VT = { S, parseFacet, monthLabel, shortMonth, fmtNum, order: ['owo', 'oviss', 'ovcom', 'pni', 'iini', 'ri', 'opo'] };
})();
</script>'''
i = s.index("<script>\n// Shared setup")
j = s.index("</script>", i) + len("</script>")
s = s[:i] + config + s[j:]

# Line tables become group tables; "Lines" count in rows column cells is n
s = s.replace("if (key === 'iini' ? { ...r, fail_rate:", "if (key === 'iini' ? { ...r, fail_rate:")  # unchanged
s = s.replace(".map((r) => (key === 'iini' ? { ...r, fail_rate: r.parts_to_issue ? Math.round((r.not_issued / r.parts_to_issue) * 1000) / 10 : 0 } : r))",
              ".map((r) => (key === 'iini' ? { ...r, fail_rate: r.parts_to_issue ? Math.round((r.not_issued / r.parts_to_issue) * 1000) / 10 : 0 } : r))")

# --- 2. KPI tiles and tables per section -------------------------------------------------
def kpi(sec, key, label):
    return f'<div class="vt-kpi"><span>{label}</span><b data-draw="kpi" data-sec="{sec}" data-key="{key}">—</b></div>'

def table(sec, heads):
    th = "".join(f'<th{" class=\"is-num\"" if num else ""}>{h}</th>' for h, num in heads)
    return f'<div class="vt-tablewrap"><table class="vt-table"><thead><tr>{th}</tr></thead><tbody data-draw="rows" data-sec="{sec}"></tbody></table></div>'

SECTIONS = {
    "owo": ([("lines", "Open WO lines"), ("production", "Production's share")],
            [("Month", 0), ("Cause", 0), ("Dept", 0), ("Manager area", 0), ("Work centre", 0), ("Lines", 1)]),
    "oviss": ([("lines", "Over-issued lines"), ("cost", "Over-issue cost")],
              [("Month", 0), ("Area", 0), ("Cause", 0), ("Error type", 0), ("Lines", 1), ("Cost", 1)]),
    "ovcom": ([("lines", "Over-completed lines"), ("gantry", "Gantry lines")],
              [("Month", 0), ("Gantry or other", 0), ("Area", 0), ("Lines", 1)]),
    "pni": ([("lines", "Lines not issued"), ("i_items", "I items (manual)"), ("u_items", "U items (backflush)")],
            [("Month", 0), ("Responsible", 0), ("Issue type", 0), ("Stocking type", 0), ("Lines", 1)]),
    "iini": ([("rate", "Failure rate"), ("units", "Units completed"), ("parts", "Parts to issue"), ("not_issued", "Parts not issued")],
             [("Month", 0), ("Brand", 0), ("Units", 1), ("Parts to issue", 1), ("Not issued", 1), ("Failure rate %", 1)]),
    "ri": ([("lines", "Lines"), ("value", "Net value on hand")],
           [("Month", 0), ("Cause", 0), ("SAP related", 0), ("G/L category", 0), ("Lines", 1), ("Value", 1)]),
    "opo": ([("lines", "Open PO lines"), ("contractor", "Contractor service lines")],
            [("Cause", 0), ("Buyer", 0), ("Brand", 0), ("Unit type", 0), ("Lines", 1)]),
}
for sec, (kpis, heads) in SECTIONS.items():
    pat = re.compile(r'<div class="vt-kpis">(?:(?!</div>\n    </div>).)*?data-sec="' + sec + r'".*?</div>\n    </div>', re.S)
    s, k = pat.subn('<div class="vt-kpis">\n      ' + "\n      ".join(kpi(sec, a, b) for a, b in kpis) + "\n    </div>", s, count=1)
    assert k == 1, sec
    pat = re.compile(r'<div class="vt-tablewrap"><table class="vt-table" data-source="' + sec + r'_top".*?</table></div>', re.S)
    s, k = pat.subn(table(sec, heads), s, count=1)
    assert k == 1, sec

s = re.sub(r'<h3>(Lines|Units|Largest groups)</h3><p class="vt-hint">[^<]*</p>',
           '<h3>Largest groups</h3><p class="vt-hint">Up to 100 groups matching your filters. This public version shows totals only, no order or unit numbers.</p>', s)
# Remove dashboard-only attributes
s = re.sub(r' data-source="[^"]*"| data-field="[^"]*"| data-where="[^"]*"| data-row-key="[^"]*"', "", s)
s = s.replace("b.dataset.source = 'overview'; b.dataset.field = 'value';", "")
s = s.replace("s.dataset.source = 'overview'; s.dataset.field = 'value';", "")
s = s.replace("v.dataset.source = 'owo_age'; v.dataset.field = 'orders';", "")

# Section intro texts that described single lines
s = s.replace("<p>Component lines where JDE issued more than the work order needed. Cost is the over-issued quantity at unit cost. Area comes from the op sequence.</p>",
              "<p>Component lines where JDE issued more than the work order needed. Cost is the over-issued quantity at unit cost, totalled. Area comes from the op sequence.</p>")

# Footer notes
i = s.index('<details class="vt-foot" id="notes">'); j = s.index("</details>", i) + len("</details>")
s = s[:i] + '''<details class="vt-foot" id="notes">
    <summary>How these numbers are counted · data refreshed <span data-draw="built">—</span></summary>
    <ul>
      <li>Every count comes from the detail tabs of the Variance Accounting Issue tracking workbook (OpenWO, OpenWO2+, OvIss, OvCom, PNI-GU, IINI-SN, RI, OPOGU). Months use each line's complete date.</li>
      <li>This public version shows totals only. Order, unit, PO and item numbers are left out.</li>
      <li>The workbook's Dec 2025 column comes from another file, so this site starts at Jan 2026. The latest month is month to date.</li>
      <li>Clicking a bar filters that tracker only. Clicking a month, or using the period picker, filters every tracker except Open POs.</li>
    </ul>
  </details>''' + s[j:]

# --- 3. Stand-in for the dashboard helper + base tokens ------------------------------------
head = '''<!doctype html>
<html lang="en-AU">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>Variance Issue Tracker</title>
<meta name="robots" content="noindex, nofollow">
<style>
:root {
  --color-fg: #232A5E; --color-fg-muted: #5D6273; --color-bg: #F4F5F8; --color-panel: #FFFFFF; --color-border-line: #DFE1E7;
  --color-ok: #1E7F4F; --color-warn: #B7791F; --color-bad: #C0392B;
  --font-anthropic-sans: "Poppins", system-ui, -apple-system, "Segoe UI", sans-serif; --font-anthropic-serif: "Source Sans 3", "Segoe UI", sans-serif;
  --cds-font-size-caption: 12.5px; --cds-font-size-body: 15px; --cds-font-size-heading: 18px; --cds-font-size-title: 24px; --cds-font-weight-medium: 600;
  --cds-gap-xs: 4px; --cds-gap-sm: 8px; --cds-gap-md: 14px; --cds-gap-lg: 22px; --cds-gap-xl: 32px;
  --cds-pad-xs: 4px; --cds-pad-sm: 8px; --cds-pad-md: 12px; --cds-pad-lg: 18px; --cds-pad-xl: 28px; --cds-radius: 0;
  --cds-chart-grid: #E6E8EE; --cds-chart-axis: #C3C7D1; --cds-text-secondary: #5D6273;
  --cds-surface-popover: #FFFFFF; --cds-border: #DFE1E7; --cds-shadow-popover: 0 6px 20px rgba(10,25,55,.14);
  color-scheme: light;
}
@media (prefers-color-scheme: dark) { :root {
  --color-fg: #E4E9F5; --color-fg-muted: #A9B0BE; --color-bg: #0D1426; --color-panel: #151E36; --color-border-line: #26304A;
  --color-ok: #4CC38A; --color-bad: #F07A6E; --cds-chart-grid: #222B44; --cds-chart-axis: #3A4562; --cds-text-secondary: #A9B0BE;
  --cds-surface-popover: #1B2540; --cds-border: #2E3956; --cds-shadow-popover: 0 6px 20px rgba(0,0,0,.4); color-scheme: dark; } }
[hidden] { display: none !important; }
html, body { margin: 0; background: var(--color-bg); color: var(--color-fg); }
.vt-page { max-width: 1440px; margin: 0 auto; padding-block: 20px 40px; padding-left: max(16px, env(safe-area-inset-left, 0px)); padding-right: max(16px, env(safe-area-inset-right, 0px)); }
.dash-select { font: inherit; font-size: 14px; padding: 8px 32px 8px 12px; border: 1px solid var(--color-border-line); color: var(--color-fg); appearance: none;
  background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='12' height='8'%3E%3Cpath d='M1 1l5 5 5-5' stroke='%235D6273' fill='none' stroke-width='1.5'/%3E%3C/svg%3E"); background-repeat: no-repeat; background-position: right 12px center; }
</style>
<script src="d3.min.js"></script>
<script>
// Stand-in for the Claude dashboard helper, so the page runs on any web host.
window.dash = (function () {
  const DATA = {}, calcs = {}, cache = {}, draws = {};
  let params = { month: '' }, ver = 0, loaded = false;
  function data(id) {
    if (!loaded) return { status: 'loading', data: [] };
    if (calcs[id]) {
      if (!cache[id] || cache[id].v !== ver) cache[id] = { v: ver, val: calcs[id].fn(...calcs[id].inputs.map((i) => data(i).data)) };
      return { status: 'ok', data: cache[id].val };
    }
    return id in DATA ? { status: 'ok', data: DATA[id] } : { status: 'missing', data: [] };
  }
  function redraw() {
    for (const [name, fn] of Object.entries(draws)) {
      document.querySelectorAll('[data-draw="' + name + '"]').forEach((el) => {
        if (el.closest('[hidden]')) return;
        try { fn(el); } catch (e) { console.error(name, e); }
      });
    }
  }
  let t; window.addEventListener('resize', () => { clearTimeout(t); t = setTimeout(redraw, 120); });
  return {
    data, redraw,
    calc: (id, o) => { calcs[id] = o; },
    draw: (name, fn) => { draws[name] = fn; },
    onData: () => {},
    params: () => ({ ...params }),
    setParams: (p) => { Object.assign(params, p); ver++; redraw(); },
    resetParams: () => { params = { month: '' }; ver++; redraw(); },
    setLink: (id) => { try { history.replaceState(null, '', '#' + id); } catch (e) {} requestAnimationFrame(redraw); },
    colors: ['var(--fr-bar)', 'var(--fr-bar)', 'var(--fr-bar)', 'var(--fr-bar)', 'var(--fr-bar)', 'var(--fr-bar)', 'var(--fr-bar)'],
    load: (d) => { Object.assign(DATA, d); loaded = true; ver++; redraw(); },
  };
})();
</script>
</head>
<body>
<main class="vt-page">
'''
tail = '''
<script>
dash.draw('built', (el) => { const d = dash.data('_built'); el.textContent = d.status === 'ok' ? d.data : '—'; });
fetch('data.json', { cache: 'no-cache' }).then((r) => r.json()).then((d) => dash.load(d))
  .catch(() => { document.querySelectorAll('.vt-lede').forEach((p) => { p.textContent = 'The data file did not load. Refresh the page to try again.'; }); });
</script>
</main>
</body>
</html>
'''
open("public/index.html", "w", encoding="utf-8").write(head + s + tail)
print("ok", len(head + s + tail))
