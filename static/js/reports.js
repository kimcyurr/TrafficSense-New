// /* REPORTS — Violations / Vehicles / Plates */

// const esc = s => String(s ?? '—').replace(/[&<>"]/g,
//   c => ({ '&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;' }[c]));

// const tsOf    = r => new Date(r.timestamp ?? r.created_at ?? r.detected_at ?? r.date);
// const fmtDate = r => r.date ?? (isNaN(tsOf(r)) ? '—' : tsOf(r).toLocaleDateString('en-US'));
// const fmtTime = r => r.time ?? (isNaN(tsOf(r)) ? '—' : tsOf(r).toLocaleTimeString('en-US'));
// const fmtConf = c => (c == null ? '—' : (c <= 1 ? Math.round(c * 100) : Math.round(c)) + '%');
// const TYPE_OF   = r => r.type ?? r.violation_type;
// const STATUS_OF = r => r.review_status;
// const plateOf   = r => r.plate_number || r.plate || r.plate_text || r.plate_no || r.license_plate || null;

// function fillSelect(id, values, label) {
//   const sel = document.getElementById(id);
//   if (!sel) return;
//   const keep = sel.value;
//   sel.innerHTML = `<option value="">${label}</option>` +
//     [...new Set(values.filter(Boolean))].map(v => `<option>${esc(v)}</option>`).join('');
//   sel.value = keep;
// }

// function violationFilters(rows) {
//   fillSelect('rpt-violations-type',   rows.map(TYPE_OF),   'All Types');
//   fillSelect('rpt-violations-status', rows.map(STATUS_OF), 'All Statuses');
//   const t = document.getElementById('rpt-violations-type').value;
//   const s = document.getElementById('rpt-violations-status').value;
//   return rows.filter(r => (!t || TYPE_OF(r) === t) && (!s || STATUS_OF(r) === s));
// }

// function renderViolationCards(rows) {
//   const pending = rows.filter(r => /pending/i.test(STATUS_OF(r) ?? '')).length;
//   const cards = [
//     ['blue',   'Total Violations', rows.length],
//     ['orange', 'Pending Review',   pending],
//     ['green',  'Reviewed',         rows.length - pending],
//     ['purple', 'No Plate Read',    rows.filter(r => !plateOf(r)).length],
//   ];
//   document.getElementById('rpt-violations-cards').innerHTML = cards.map(([c, l, v]) => `
//     <div class="stat-card" data-color="${c}">
//       <div class="stat-info"><span class="stat-label">${l}</span><span class="stat-value">${v}</span></div>
//     </div>`).join('');
// }
// // ⚠ Field names below are best guesses; adjust to match your API JSON.
// const REPORTS = {
//   violations: {
//     url: '/api/violations',
//     cols: [
//       ['Date',          r => fmtDate(r)],
//       ['Time',          r => fmtTime(r)],
//       ['Type',          r => TYPE_OF(r)],
//        ['Plate Number',  r => plateOf(r)],
//       ['Location',      r => r.location ?? r.address],
//       ['Confidence',    r => fmtConf(r.confidence)],
//       ['Review Status', r => STATUS_OF(r)],
//       ['Reviewed By',   r => r.reviewed_by],
//     ],
//   },
//   vehicles: {
//     url: '/api/vehicles/summary',
//     cols: [
//       ['Date',         r => fmtDate(r)],
//       ['Time',         r => fmtTime(r)],
//       ['Vehicle Type', r => r.class ?? r.vehicle_type ?? r.type],
//       ['Track ID',     r => r.track_id],
//     ],
//   },
//   plates: {
//     url: '/api/plates',
//     cols: [
//       ['Plate Number', r => r.plate_number ?? r.plate_text ?? r.text],
//       ['Track ID',     r => r.track_id],
//       ['Confidence',   r => fmtConf(r.confidence)],
//       ['Date',         r => fmtDate(r)],
//       ['Time',         r => fmtTime(r)],
//     ],
//   },
// };

// const reportRows = {};

// Object.entries(REPORTS).forEach(([key, cfg]) => {
//   const head = document.getElementById(`rpt-${key}-head`);
//   if (head) head.innerHTML = '<tr>' + cfg.cols.map(c => `<th>${c[0]}</th>`).join('') + '</tr>';
// });

// async function loadReport(key) {
//   const cfg  = REPORTS[key];
//   const body = document.getElementById(`rpt-${key}-body`);
//   const cnt  = document.getElementById(`rpt-${key}-count`);
//   if (!cfg || !body) return;

//   const span = n => `<tr><td colspan="${cfg.cols.length}" class="empty-row">${n}</td></tr>`;
//   body.innerHTML = span('Loading...');

//   try {
//     const res = await fetch(cfg.url);
//     if (!res.ok) throw new Error(res.status);
//     const data = await res.json();
//     let rows = Array.isArray(data) ? data : (data.items || data[key] || []);

//     const from = document.getElementById(`rpt-${key}-from`).value;
//     const to   = document.getElementById(`rpt-${key}-to`).value;
//     if (from || to) {
//       const lo = from ? new Date(from + 'T00:00:00') : null;
//       const hi = to   ? new Date(to   + 'T23:59:59') : null;
//       rows = rows.filter(r => {
//         const t = tsOf(r);
//         return !isNaN(t) && (!lo || t >= lo) && (!hi || t <= hi);
//       });
//     }

//     reportRows[key] = rows;
//         if (key === 'violations') rows = violationFilters(rows);   // after the date filter block

//     reportRows[key] = rows;
//     if (key === 'violations') renderViolationCards(rows);      // right after this line
//     cnt.textContent = `${rows.length} record${rows.length === 1 ? '' : 's'}`;
//     body.innerHTML = rows.length
//       ? rows.map(r => '<tr>' + cfg.cols.map(c => `<td>${esc(c[1](r))}</td>`).join('') + '</tr>').join('')
//       : span('No records found');
//   } catch (e) {
//     console.error(`❌ loadReport(${key}):`, e);
//     body.innerHTML = span('Failed to load report');
//   }
// }

// function exportReport(key) {
//   const rows = reportRows[key];
//   if (!rows || !rows.length) return alert('Generate a report with results first.');
//   const cfg = REPORTS[key];
//   const q = v => `"${String(v ?? '').replace(/"/g, '""')}"`;
//   const csv = [cfg.cols.map(c => q(c[0])).join(',')]
//     .concat(rows.map(r => cfg.cols.map(c => q(c[1](r))).join(','))).join('\n');
//   const a = document.createElement('a');
//   a.href = URL.createObjectURL(new Blob(['\ufeff' + csv], { type: 'text/csv' }));
//   a.download = `${key}-report-${new Date().toISOString().slice(0, 10)}.csv`;
//   a.click();
//   URL.revokeObjectURL(a.href);
// }

/* ═══════════════════════════════
   REPORTS — Violations / Vehicles / Plates
═══════════════════════════════ */

/* ── helpers ───────────────────── */
const esc = s => String(s ?? '—').replace(/[&<>"]/g,
  c => ({ '&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;' }[c]));

const tsOf    = r => new Date(r.timestamp ?? r.created_at ?? r.detected_at ?? r.date);
const fmtDate = r => r.date ?? (isNaN(tsOf(r)) ? '—' : tsOf(r).toLocaleDateString('en-US'));
const fmtTime = r => r.time ?? (isNaN(tsOf(r)) ? '—' : tsOf(r).toLocaleTimeString('en-US'));
const fmtConf = c => (c == null ? '—' : (c <= 1 ? Math.round(c * 100) : Math.round(c)) + '%');

// Shared field accessors (adjust here if your API uses different names)
const TYPE_OF   = r => r.type ?? r.violation_type;
const STATUS_OF = r => r.review_status;
const plateOf   = r => r.plate_number || r.plate || r.plate_text || r.plate_no || r.license_plate || null;
const PLATE_OF  = r => plateOf(r) ?? r.text ?? null;

/* ── report definitions ────────── */
// ⚠ Vehicles/Plates field names are best guesses; adjust to match your API JSON.
const REPORTS = {
  violations: {
    url: '/api/violations',
    cols: [
      ['Date',          r => fmtDate(r)],
      ['Time',          r => fmtTime(r)],
      ['Type',          r => TYPE_OF(r)],
      ['Plate Number',  r => plateOf(r)],
      ['Location',      r => r.location ?? r.address],
      ['Confidence',    r => fmtConf(r.confidence)],
      ['Review Status', r => STATUS_OF(r)],
      ['Reviewed By',   r => r.reviewed_by],
    ],
  },
  vehicles: {
    url: '/api/vehicles/summary',   // returns { range, date, counts:{type:n}, total }
    cols: [
      ['Vehicle Type', r => r.type],
      ['Count',        r => r.count],
      ['Percent',      r => r.percent + '%'],
    ],
  },
  plates: {
    url: '/api/plates',
    cols: [
      ['Plate Number', r => PLATE_OF(r)],
      ['Track ID',     r => r.track_id],
      ['Confidence',   r => fmtConf(r.confidence)],
      ['Date',         r => fmtDate(r)],
      ['Time',         r => fmtTime(r)],
    ],
  },
};

const reportRows = {};

/* ── violations: filters + summary cards ── */
function fillSelect(id, values, label) {
  const sel = document.getElementById(id);
  if (!sel) return;
  const keep = sel.value;
  sel.innerHTML = `<option value="">${label}</option>` +
    [...new Set(values.filter(Boolean))].map(v => `<option>${esc(v)}</option>`).join('');
  sel.value = keep;
}

function violationFilters(rows) {
  fillSelect('rpt-violations-type',   rows.map(TYPE_OF),   'All Types');
  fillSelect('rpt-violations-status', rows.map(STATUS_OF), 'All Statuses');
  const t = document.getElementById('rpt-violations-type').value;
  const s = document.getElementById('rpt-violations-status').value;
  return rows.filter(r => (!t || TYPE_OF(r) === t) && (!s || STATUS_OF(r) === s));
}

function renderViolationCards(rows) {
  const box = document.getElementById('rpt-violations-cards');
  if (!box) return;
  const pending = rows.filter(r => /pending/i.test(STATUS_OF(r) ?? '')).length;
  const cards = [
    ['blue',   'Total Violations', rows.length],
    ['orange', 'Pending Review',   pending],
    ['green',  'Reviewed',         rows.length - pending],
    ['purple', 'No Plate Read',    rows.filter(r => !plateOf(r)).length],
  ];
  box.innerHTML = cards.map(([c, l, v]) => `
    <div class="stat-card" data-color="${c}">
      <div class="stat-info"><span class="stat-label">${l}</span><span class="stat-value">${v}</span></div>
    </div>`).join('');
}

/* ── plates: search + summary cards ── */
function plateFilters(rows) {
  const input = document.getElementById('rpt-plates-search');
  const q = input ? input.value.trim().toLowerCase() : '';
  return q ? rows.filter(r => String(PLATE_OF(r) ?? '').toLowerCase().includes(q)) : rows;
}

function renderPlateCards(rows) {
  const box = document.getElementById('rpt-plates-cards');
  if (!box) return;
  const plates = rows.map(PLATE_OF).filter(Boolean).map(p => String(p).toUpperCase());
  const confs  = rows.map(r => r.confidence).filter(c => c != null)
                     .map(c => (c <= 1 ? c * 100 : c));
  const avg = confs.length ? Math.round(confs.reduce((a, b) => a + b, 0) / confs.length) : 0;
  const cards = [
    ['blue',   'Total Captures',        rows.length],
    ['green',  'Unique Plates',         new Set(plates).size],
    ['orange', 'Avg Confidence',        avg + '%'],
    ['purple', 'Low Confidence (<50%)', confs.filter(c => c < 50).length],
  ];
  box.innerHTML = cards.map(([c, l, v]) => `
    <div class="stat-card" data-color="${c}">
      <div class="stat-info"><span class="stat-label">${l}</span><span class="stat-value">${v}</span></div>
    </div>`).join('');
}

/* ── vehicles: summary report (endpoint returns totals, not rows) ── */
async function loadVehicleReport() {
  const cfg  = REPORTS.vehicles;
  const body = document.getElementById('rpt-vehicles-body');
  const cnt  = document.getElementById('rpt-vehicles-count');
  const box  = document.getElementById('rpt-vehicles-cards');
  if (!body) return;

  const span = n => `<tr><td colspan="${cfg.cols.length}" class="empty-row">${n}</td></tr>`;
  body.innerHTML = span('Loading...');

  const range = document.getElementById('rpt-vehicles-range').value || 'day';
  const date  = document.getElementById('rpt-vehicles-date').value;
  const qs = new URLSearchParams({ range });
  if (date) qs.set('date', date);

  try {
    const res = await fetch(`${cfg.url}?${qs}`);
    if (!res.ok) throw new Error(res.status);
    const data   = await res.json();
    const counts = data.counts || {};
    const total  = data.total ?? Object.values(counts).reduce((a, b) => a + b, 0);

    const rows = Object.entries(counts)
      .sort((a, b) => b[1] - a[1])
      .map(([type, count]) => ({
        type:    type.charAt(0).toUpperCase() + type.slice(1),
        count,
        percent: total ? Math.round(count / total * 100) : 0,
      }));

    reportRows.vehicles = rows;

    if (box) {
      const cards = [
        ['blue',   'Total Detected',  total],
        ['green',  'Vehicle Types',   rows.length],
        ['orange', 'Most Common',     rows.length ? rows[0].type : '—'],
        ['purple', 'Range',           date ? `${range} · ${date}` : range],
      ];
      box.innerHTML = cards.map(([c, l, v]) => `
        <div class="stat-card" data-color="${c}">
          <div class="stat-info"><span class="stat-label">${l}</span><span class="stat-value">${esc(v)}</span></div>
        </div>`).join('');
    }

    cnt.textContent = `${total} vehicle${total === 1 ? '' : 's'} detected`;
    body.innerHTML = rows.length
      ? rows.map(r => '<tr>' + cfg.cols.map(c => `<td>${esc(c[1](r))}</td>`).join('') + '</tr>').join('')
      : span('No vehicles detected for this range/date');
  } catch (e) {
    console.error('❌ loadVehicleReport:', e);
    body.innerHTML = span('Failed to load report');
  }
}

/* ── table headers ─────────────── */
Object.entries(REPORTS).forEach(([key, cfg]) => {
  const head = document.getElementById(`rpt-${key}-head`);
  if (head) head.innerHTML = '<tr>' + cfg.cols.map(c => `<th>${c[0]}</th>`).join('') + '</tr>';
});

/* ── load + render ─────────────── */
async function loadReport(key) {
  const cfg  = REPORTS[key];
  const body = document.getElementById(`rpt-${key}-body`);
  const cnt  = document.getElementById(`rpt-${key}-count`);
  if (!cfg || !body) return;
  if (key === 'vehicles') return loadVehicleReport();

  const span = n => `<tr><td colspan="${cfg.cols.length}" class="empty-row">${n}</td></tr>`;
  body.innerHTML = span('Loading...');

  try {
    const res = await fetch(cfg.url);
    if (!res.ok) throw new Error(res.status);
    const data = await res.json();
    let rows = Array.isArray(data) ? data : (data.items || data[key] || []);

    // date range filter
    const from = document.getElementById(`rpt-${key}-from`).value;
    const to   = document.getElementById(`rpt-${key}-to`).value;
    if (from || to) {
      const lo = from ? new Date(from + 'T00:00:00') : null;
      const hi = to   ? new Date(to   + 'T23:59:59') : null;
      rows = rows.filter(r => {
        const t = tsOf(r);
        return !isNaN(t) && (!lo || t >= lo) && (!hi || t <= hi);
      });
    }

    // violations: type/status dropdowns
    if (key === 'violations') rows = violationFilters(rows);
    if (key === 'plates')     rows = plateFilters(rows);

    reportRows[key] = rows;
    if (key === 'violations') renderViolationCards(rows);
    if (key === 'plates')     renderPlateCards(rows);

    cnt.textContent = `${rows.length} record${rows.length === 1 ? '' : 's'}`;
    body.innerHTML = rows.length
      ? rows.map(r => '<tr>' + cfg.cols.map(c => `<td>${esc(c[1](r))}</td>`).join('') + '</tr>').join('')
      : span('No records found');
  } catch (e) {
    console.error(`❌ loadReport(${key}):`, e);
    body.innerHTML = span('Failed to load report');
  }
}

/* ── CSV export ────────────────── */
function exportReport(key) {
  const rows = reportRows[key];
  if (!rows || !rows.length) return alert('Generate a report with results first.');
  const cfg = REPORTS[key];
  const q = v => `"${String(v ?? '').replace(/"/g, '""')}"`;
  const csv = [cfg.cols.map(c => q(c[0])).join(',')]
    .concat(rows.map(r => cfg.cols.map(c => q(c[1](r))).join(','))).join('\n');
  const a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob(['\ufeff' + csv], { type: 'text/csv' }));
  a.download = `${key}-report-${new Date().toISOString().slice(0, 10)}.csv`;
  a.click();
  URL.revokeObjectURL(a.href);
}