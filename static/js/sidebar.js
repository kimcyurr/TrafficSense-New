/* ═══════════════════════════════
   SIDEBAR — navigation & toggle
═══════════════════════════════ */

function toggleSidebar() {
  const sidebar = document.getElementById('sidebar');
  const main    = document.getElementById('main');
  sidebar.classList.toggle('collapsed');
  main.classList.toggle('collapsed');
}

function goToPage(page) {
  // Deactivate all pages and nav items
  document.querySelectorAll('.page').forEach(p => p.classList.remove('active'));
  document.querySelectorAll('.nav-item').forEach(n => n.classList.remove('active'));

  // Activate target page
  const pageEl = document.getElementById(`page-${page}`);
  if (pageEl) pageEl.classList.add('active');

  // Activate nav item
  const navEl = document.querySelector(`[data-page="${page}"]`);
  if (navEl) navEl.classList.add('active');

  // Update page title
  const titles = {
    dashboard:  'Dashboard',
    camera:     'Live Camera',
    violations: 'Violations',
    vehicles:   'Vehicles',
    analytics:  'Analytics',
    reports:    'Reports',
    alerts:     'Alerts',
    settings:   'Settings',
    users:      'Users',
    'reports-violations': 'Reports › Violations',
    'reports-vehicles':   'Reports › Vehicles',
    'reports-plates':     'Reports › Plates',
  };
  document.getElementById('page-title').textContent = titles[page] || page;
    // Keep the Reports dropdown open and its parent highlighted
  const group = navEl && navEl.closest('.nav-group');
  if (group) {
    group.classList.add('open');
    group.querySelector('.nav-parent').classList.add('active');
  }

  // Auto-load a report when its page opens
  if (page.startsWith('reports-') && window.loadReport) {
    loadReport(page.replace('reports-', ''));
  }
}

// Wire up nav items
document.querySelectorAll('.nav-item').forEach(item => {
  item.addEventListener('click', e => {
    e.preventDefault();
    const page = item.dataset.page;
    if (page) goToPage(page);
  });
});

// Topbar date/time
function updateTopbarDate() {
  const now = new Date();
  const opts = { month: 'short', day: 'numeric', year: 'numeric' };
  const date = now.toLocaleDateString('en-US', opts);
  const time = now.toLocaleTimeString('en-US', { hour: '2-digit', minute: '2-digit' });
  const el = document.getElementById('topbar-date');
  if (el) el.textContent = `📅 ${date}  ${time}`;
}

setInterval(updateTopbarDate, 1000);
updateTopbarDate();