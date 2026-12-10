const VEHICLE_TYPES = {
  car:        { label: 'Car',        icon: '', color: '#e74c3c' },
  motorcycle: { label: 'Motorcycle', icon: '', color: '#3498db' },
  truck:      { label: 'Truck',      icon: '', color: '#95a5a6' },
  tricycle:   { label: 'Tricycle',   icon: '', color: '#a855f7' },
  van:        { label: 'Van',        icon: '', color: '#ec4899' },
  bus:        { label: 'Bus',        icon: '', color: '#06b6d4' },
  'bao-bao':  { label: 'Bao-bao',    icon: '', color: '#eab308' },
};

const ctx = document.getElementById('vehicleTrendChart').getContext('2d');

const vehicleBarChart = new Chart(ctx, {
  type: 'bar',
  data: {
    labels: Object.values(VEHICLE_TYPES).map(v => v.label),
    datasets: [{
      label: 'Detected Vehicles',
      data: Object.keys(VEHICLE_TYPES).map(() => 0),
      backgroundColor: Object.values(VEHICLE_TYPES).map(v => v.color),
      borderRadius: 6
    }]
  },
  options: {
    responsive: true,
    animation: false,
    plugins: {
      legend: { display: false }
    },
    scales: {
      y: { beginAtZero: true, ticks: { precision: 0 } }
    }
  }
});

function updateBarChart(counts) {
  vehicleBarChart.data.datasets[0].data = Object.keys(VEHICLE_TYPES).map(key => counts[key] || 0);
  vehicleBarChart.update('none');
}

function updateIfChanged(id, value) {
  const el = document.getElementById(id);
  if (el && el.textContent != value) el.textContent = value;
}

function renderVehicleCounts(counts) {
  const container = document.getElementById('vehicle-count-rows');
  if (!container) return;
  container.innerHTML = '';

  Object.entries(VEHICLE_TYPES).forEach(([key, meta]) => {
    const value = counts[key] || 0;
    const row = document.createElement('div');
    row.className = 'count-row';
    row.dataset.class = key;
    row.innerHTML = `
      <span class="count-label">${meta.icon} ${meta.label}</span>
      <span class="count-value" style="color:${meta.color}">${value}</span>
    `;
    container.appendChild(row);
  });
}

function resetToToday() {
  const picker = document.getElementById('vehicle-date-picker');
  if (picker) picker.value = '';
  loadVehicleMonitor();
}

async function loadVehicleMonitor() {
  try {
    const picker = document.getElementById('vehicle-date-picker');
    const picked = picker ? picker.value : ''; // "" or "YYYY-MM-DD"

    const url = picked
      ? `/api/vehicles/summary?date=${picked}`
      : `/api/vehicles/summary?range=day`;

    const res = await fetch(url);
    const data = await res.json();
    const counts = data.counts || {};

    renderVehicleCounts(counts);
    updateIfChanged('total-count', data.total || 0);
    updateBarChart(counts);
  } catch (err) {
    console.error('Failed to load vehicle monitor data:', err);
  }
}

loadVehicleMonitor();

setInterval(() => {
  const picker = document.getElementById('vehicle-date-picker');
  const picked = picker ? picker.value : '';
  if (!picked) loadVehicleMonitor(); // don't auto-overwrite a picked past date every 5s
}, 5000);