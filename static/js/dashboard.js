/* ═══════════════════════════════
   DASHBOARD — main API polling
═══════════════════════════════ */

function animateNum(el, target) {
  if (!el) return;
  const current = parseInt(el.textContent) || 0;
  if (current === target) return;
  const diff = target - current;
  const step = diff > 0 ? Math.ceil(diff / 10) : Math.floor(diff / 10);
  const timer = setInterval(() => {
    const now  = parseInt(el.textContent) || 0;
    const next = now + step;
    if ((step > 0 && next >= target) || (step < 0 && next <= target)) {
      el.textContent = target;
      clearInterval(timer);
    } else {
      el.textContent = next;
    }
  }, 40);
}

// ── /api/camera_stats ──────────────────────
async function fetchCameraStats() {
  try {
    const res  = await fetch('/api/camera_stats');
    if (!res.ok) return;
    const data = await res.json();

    console.log('📷 Camera stats:', data);

    const moto   = data.motorcycle ?? 0;
    const cars   = data.car        ?? 0;
    const trucks = data.truck      ?? 0;
    const total  = data.vehicles   ?? 0;
    const viols  = data.violations ?? 0;
    const status = data.status     ?? '--';

    // STAT CARDS
    animateNum(document.getElementById('stat-vehicles'), total);
    animateNum(document.getElementById('stat-moto'),     moto);
    animateNum(document.getElementById('stat-cars'),     cars);
    animateNum(document.getElementById('stat-trucks'),   trucks);

    // CAM STATS
    const camVehicles   = document.getElementById('cam-vehicles');
    const camViolations = document.getElementById('cam-violations');
    const camStatus     = document.getElementById('cam-status');
    if (camVehicles)   camVehicles.textContent   = total;
    if (camViolations) camViolations.textContent = viols;
    if (camStatus)     camStatus.textContent     = status;

    // FULL CAMERA PAGE
    const fcMoto   = document.getElementById('fc-moto');
    const fcCars   = document.getElementById('fc-cars');
    const fcTrucks = document.getElementById('fc-trucks');
    const fcHelmet = document.getElementById('fc-helmet');
    const fcStatus = document.getElementById('fc-status');
    if (fcMoto)   fcMoto.textContent   = moto;
    if (fcCars)   fcCars.textContent   = cars;
    if (fcTrucks) fcTrucks.textContent = trucks;
    if (fcHelmet) fcHelmet.textContent = data.no_helmet_count ?? 0;
    if (fcStatus) fcStatus.textContent = status;

    // VEHICLES PAGE
    animateNum(document.getElementById('v-moto'),   moto);
    animateNum(document.getElementById('v-cars'),   cars);
    animateNum(document.getElementById('v-trucks'), trucks);
    animateNum(document.getElementById('v-total'),  total);
    renderVehicleBars(moto, cars, trucks);

    // TRAFFIC BADGE
    updateTrafficBadge(status, viols);

    // SPARKLINE
    pushSparkline(total);

    // AVG SPEED
    const avgSpeed = document.getElementById('avg-speed');
    if (avgSpeed) {
    const spd = data.avg_speed ?? 0;
    avgSpeed.textContent = spd > 0 ? `${spd} km/h` : `0 km/h`;
}

  } catch(e) {
    console.error('❌ fetchCameraStats error:', e);
  }
}

function updateTrafficBadge(status, violations) {
  const badge = document.getElementById('traffic-badge');
  if (!badge) return;
  badge.className = 'traffic-status-badge';
  if (status === 'Error: Webcam not found') {
    badge.textContent = 'OFFLINE';
    badge.classList.add('danger');
  } else if (violations > 5) {
    badge.textContent = 'HEAVY';
    badge.classList.add('danger');
  } else if (violations > 2) {
    badge.textContent = 'MODERATE';
    badge.classList.add('warning');
  } else {
    badge.textContent = 'NORMAL';
  }
}

function renderVehicleBars(moto, cars, trucks) {
  const container = document.getElementById('vehicle-bars');
  if (!container) return;
  const total = moto + cars + trucks || 1;
  const items = [
    { label: 'Motorcycles', count: moto,   color: '#4f8ef7', pct: Math.round(moto   / total * 100) },
    { label: 'Cars',        count: cars,   color: '#2dd4a0', pct: Math.round(cars   / total * 100) },
    { label: 'Trucks',      count: trucks, color: '#f5a623', pct: Math.round(trucks / total * 100) },
  ];
  container.innerHTML = items.map(item => `
    <div class="vb-item">
      <div class="vb-header">
        <span>${item.label}</span>
        <span>${item.count} <span style="color:var(--text-muted)">(${item.pct}%)</span></span>
      </div>
      <div class="vb-track">
        <div class="vb-fill" style="width:${item.pct}%; background:${item.color}"></div>
      </div>
    </div>`).join('');
}

// ── POLL ──────────────────────
setInterval(fetchCameraStats, 2000);
fetchCameraStats();