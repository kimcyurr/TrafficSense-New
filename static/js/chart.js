// /* ═══════════════════════════════
//    CHARTS — donut, sparkline, trends
// ═══════════════════════════════ */

// // ── DONUT CHART ──────────────────────
// let donutChart = null;

// function initDonut() {
//   const ctx = document.getElementById('donut-chart');
//   if (!ctx) return;

//   donutChart = new Chart(ctx, {
//     type: 'doughnut',
//     data: {
//       labels: ['No Helmet', 'Overspeeding', 'No Plate'],
//       datasets: [{
//         data: [1, 0, 0], // ✅ start with 1 so ring renders
//         backgroundColor: ['#e05252', '#f5a623', '#4f8ef7'],
//         borderWidth: 0,
//         hoverOffset: 4,
//       }]
//     },
//     options: {
//       cutout: '72%',
//       responsive: false,
//       plugins: {
//         legend: { display: false },
//         tooltip: {
//           callbacks: {
//             label: ctx => ` ${ctx.label}: ${ctx.raw}`
//           }
//         }
//       },
//     }
//   });

//   // ✅ FETCH IMMEDIATELY after init
//   fetchStatsForChart();
// }

// function updateDonut(helmet, speed, plate, total, deletedTotal) {
//   if (!donutChart) return;

//   // ACTIVE VIOLATIONS TOTAL
//   total = Number(total ?? (helmet + speed + plate));
//   deletedTotal = Number(deletedTotal ?? 0);

//   // DASHBOARD STAT CARDS
//   const totalCard = document.getElementById('stat-total-violations');
//   const helmetCard = document.getElementById('stat-helmet');
//   const speedCard = document.getElementById('stat-speed');
//   const plateCard = document.getElementById('stat-plate');
//   const deletedCard = document.getElementById('stat-deleted-violations');

//   if (totalCard) totalCard.textContent = total;
//   if (helmetCard) helmetCard.textContent = helmet;
//   if (speedCard) speedCard.textContent = speed;
//   if (plateCard) plateCard.textContent = plate;
//   if (deletedCard) deletedCard.textContent = deletedTotal;

//   // DONUT CHART
//   if (helmet + speed + plate === 0) {
//     donutChart.data.datasets[0].data = [1, 0, 0];
//     donutChart.data.datasets[0].backgroundColor =
//       ['#1e2d45', '#1e2d45', '#1e2d45'];
//   } else {
//     donutChart.data.datasets[0].data = [helmet, speed, plate];
//     donutChart.data.datasets[0].backgroundColor =
//       ['#e05252', '#f5a623', '#4f8ef7'];
//   }

//   donutChart.update();

//   // LEGEND VALUES
//   const elTotal = document.getElementById('donut-total');
//   const dlHelmet = document.getElementById('dl-helmet');
//   const dlSpeed = document.getElementById('dl-speed');
//   const dlPlate = document.getElementById('dl-plate');

//   if (elTotal) elTotal.textContent = total;
//   if (dlHelmet) dlHelmet.textContent = helmet;
//   if (dlSpeed) dlSpeed.textContent = speed;
//   if (dlPlate) dlPlate.textContent = plate;
// }

// // ── FETCH STATS FOR CHART ──────────────────────
// async function fetchStatsForChart() {
//   try {
//     const res = await fetch('/api/stats', {
//       credentials: 'include'
//     });

//     if (!res.ok) return;

//     const data = await res.json();

//     console.log('📊 Stats from API:', data);

//     const helmet = Number(data.helmet || 0);
//     const speed = Number(data.overspeeding || 0);
//     const plate = Number(data.plate || 0);
//     const total = Number(data.total || 0);
//     const deletedTotal = Number(data.deleted_total || 0);

//     updateDonut(
//       helmet,
//       speed,
//       plate,
//       total,
//       deletedTotal
//     );

//     pushTrend(helmet, speed);

//   } catch (e) {
//     console.error('❌ fetchStatsForChart error:', e);
//   }
// }

// // ── SPARKLINE ──────────────────────
// let sparkChart = null;
// const sparkData = Array(20).fill(0);

// function initSparkline() {
//   const ctx = document.getElementById('speed-sparkline');
//   if (!ctx) return;

//   ctx.style.height = '60px';
//   ctx.style.maxHeight = '60px';

//   sparkChart = new Chart(ctx, {
//     type: 'line',
//     data: {
//       labels: sparkData.map(() => ''),
//       datasets: [{
//         data: [...sparkData],
//         borderColor: '#4f8ef7',
//         backgroundColor: 'rgba(79,142,247,.08)',
//         borderWidth: 1.5,
//         pointRadius: 0,
//         tension: 0.4,
//         fill: true,
//       }]
//     },
//     options: {
//       responsive: true,
//       maintainAspectRatio: false,
//       animation: false,
//       plugins: { legend: { display: false }, tooltip: { enabled: false } },
//       scales: {
//         x: { display: false },
//         y: { display: false, min: 0 }
//       }
//     }
//   });
// }

// function pushSparkline(val) {
//   if (!sparkChart) return;
//   sparkData.push(val);
//   sparkData.shift();
//   sparkChart.data.datasets[0].data = [...sparkData];
//   sparkChart.update();
// }

// // ── TRENDS CHART ──────────────────────
// // ── TRENDS CHART ──────────────────────
// let trendsChart = null;

// function initTrends() {
//   const ctx = document.getElementById('trends-chart');
//   if (!ctx) return;

//   trendsChart = new Chart(ctx, {
//     type: 'line',
//     data: {
//       labels: [],
//       datasets: [
//         {
//           label: 'No Helmet',
//           data: [],
//           borderColor: '#e05252',
//           backgroundColor: 'rgba(224,82,82,.07)',
//           borderWidth: 2,
//           pointRadius: 4,
//           pointBackgroundColor: '#e05252',
//           tension: 0.4,
//           fill: true,
//         },
//         {
//           label: 'Overspeeding',
//           data: [],
//           borderColor: '#f5a623',
//           backgroundColor: 'rgba(245,166,35,.07)',
//           borderWidth: 2,
//           pointRadius: 4,
//           pointBackgroundColor: '#f5a623',
//           tension: 0.4,
//           fill: true,
//         }
//       ]
//     },
//     options: {
//       responsive: true,
//       maintainAspectRatio: false,
//       animation: { duration: 300 },

//       // ✅ ZOOM AND PAN
//       plugins: {
//         legend: {
//           labels: {
//             color: '#8fa8cc',
//             font: { family: 'Exo 2', size: 11 },
//             boxWidth: 10, padding: 12,
//           }
//         },
//         tooltip: {
//           callbacks: {
//             label: ctx => ` ${ctx.dataset.label}: ${ctx.raw} detections`
//           }
//         },
//         zoom: {
//           zoom: {
//             wheel: { enabled: true },   // ✅ scroll to zoom
//             pinch: { enabled: true },   // ✅ pinch to zoom on mobile
//             mode: 'x',
//           },
//           pan: {
//             enabled: true,              // ✅ drag to pan
//             mode: 'x',
//           }
//         }
//       },
//       scales: {
//         x: {
//           ticks: {
//             color: '#4a6080',
//             font: { family: 'Share Tech Mono', size: 9 },
//             maxTicksLimit: 10,
//             maxRotation: 45,
//           },
//           grid: { color: 'rgba(255,255,255,.03)' }
//         },
//         y: {
//           ticks: {
//             color: '#4a6080',
//             font: { family: 'Share Tech Mono', size: 10 },
//             stepSize: 1,
//           },
//           grid:  { color: 'rgba(255,255,255,.03)' },
//           beginAtZero: true,
//         }
//       }
//     }
//   });

//   // LOAD REAL DATA IMMEDIATELY
//   fetchTrendData('today');
// }

// // ✅ FETCH REAL DATA FROM MONGODB VIA API

// async function fetchTrendData(range = 'today') {
//   try {
//     const res = await fetch('/api/violations?limit=10000', {
//       credentials: 'include'
//     });

//     if (!res.ok) return;

//     const docs = await res.json();

//     const now = new Date();

//     // Parse API date and time using local browser time
//     const filtered = docs.filter(d => {
//       if (!d.date || !d.time || d.date === '—') return false;

//       const docDate = new Date(`${d.date} ${d.time}`);

//       if (isNaN(docDate.getTime())) return false;

//       if (range === 'today') {
//         return docDate.toDateString() === now.toDateString();
//       }

//       if (range === 'hour') {
//         return (now - docDate) >= 0 &&
//                (now - docDate) <= 3600000;
//       }

//       return true;
//     });

//     // Group detections by hour
//     const buckets = {};

//     filtered.forEach(d => {
//       const docDate = new Date(`${d.date} ${d.time}`);

//       const key = docDate.toLocaleTimeString([], {
//         hour: '2-digit',
//         hour12: true
//       });

//       if (!buckets[key]) {
//         buckets[key] = {
//           helmet: 0,
//           speed: 0
//         };
//       }

//       if (d.type === 'No Helmet') {
//         buckets[key].helmet++;
//       }

//       if (d.type === 'Overspeeding') {
//         buckets[key].speed++;
//       }
//     });

//     // Sort buckets chronologically
//     const sorted = Object.keys(buckets).sort((a, b) => {
//       const parse = value => new Date(`2000-01-01 ${value}`);
//       return parse(a) - parse(b);
//     });

//     const labels = sorted;
//     const helmetData = sorted.map(k => buckets[k].helmet);
//     const speedData = sorted.map(k => buckets[k].speed);

//     if (!trendsChart) return;

//     trendsChart.data.labels = labels;
//     trendsChart.data.datasets[0].data = helmetData;
//     trendsChart.data.datasets[1].data = speedData;

//     if (trendsChart.resetZoom) {
//       trendsChart.resetZoom();
//     }

//     trendsChart.update();

//     console.log(
//       `📈 Trends loaded: ${filtered.length} active records, range: ${range}`
//     );

//   } catch (e) {
//     console.error('❌ fetchTrendData error:', e);
//   }
// }


// function changeTrendRange(range) {
//   fetchTrendData(range);
// }

// function refreshTrends() {
//   const range = document.getElementById('trend-range')?.value || 'today';
//   fetchTrendData(range);
// }

// // KEEP pushTrend for compatibility but now it just refreshes
// function pushTrend(helmetTotal, speedTotal) {
//   // Live refresh — re-fetch from DB every time stats update
//   const range = document.getElementById('trend-range')?.value || 'today';
//   fetchTrendData(range);
// }



// // ── INIT ALL ──────────────────────
// document.addEventListener('DOMContentLoaded', () => {
//   initDonut();
//   initSparkline();
//   initTrends();

//   // ✅ POLL EVERY 3 SECONDS
//   setInterval(fetchStatsForChart, 3000);
// });


/* ═══════════════════════════════
   CHARTS — donut, sparkline, trends
═══════════════════════════════ */

// ── DONUT CHART ──────────────────────
let donutChart = null;

function initDonut() {
  const ctx = document.getElementById('donut-chart');
  if (!ctx) return;

  donutChart = new Chart(ctx, {
    type: 'doughnut',
    data: {
      labels: ['No Helmet', 'Overspeeding', 'No Plate'],
      datasets: [{
        data: [1, 0, 0],
        backgroundColor: ['#e05252', '#f5a623', '#4f8ef7'],
        borderWidth: 0,
        hoverOffset: 4,
      }]
    },
    options: {
      cutout: '72%',
      responsive: false,
      plugins: {
        legend: { display: false },
        tooltip: {
          callbacks: {
            label: ctx => ` ${ctx.label}: ${ctx.raw}`
          }
        }
      },
    }
  });

  fetchStatsForChart();
}


// ── UPDATE DONUT + DASHBOARD CARDS ──────────────────────
function updateDonut(
  helmet,
  speed,
  plate,
  total,
  deletedTotal,
  pendingReview,
  confirmed,
  dismissed
) {

  // CONVERT VALUES TO NUMBERS
  helmet = Number(helmet || 0);
  speed = Number(speed || 0);
  plate = Number(plate || 0);
  total = Number(total ?? (helmet + speed + plate));
  deletedTotal = Number(deletedTotal || 0);

  pendingReview = Number(pendingReview || 0);
  confirmed = Number(confirmed || 0);
  dismissed = Number(dismissed || 0);


  // ── DASHBOARD STAT CARDS ──

  const totalCard = document.getElementById('stat-total-violations');
  const helmetCard = document.getElementById('stat-helmet');
  const speedCard = document.getElementById('stat-speed');
  const plateCard = document.getElementById('stat-plate');
  const deletedCard = document.getElementById('stat-deleted-violations');

  // REVIEW STATUS CARDS
  const pendingCard = document.getElementById('stat-pending');
  const confirmedCard = document.getElementById('stat-confirmed');
  const dismissedCard = document.getElementById('stat-dismissed');


  // UPDATE EXISTING CARDS
  if (totalCard) totalCard.textContent = total;
  if (helmetCard) helmetCard.textContent = helmet;
  if (speedCard) speedCard.textContent = speed;
  if (plateCard) plateCard.textContent = plate;
  if (deletedCard) deletedCard.textContent = deletedTotal;


  // UPDATE REVIEW CARDS
  if (pendingCard) pendingCard.textContent = pendingReview;
  if (confirmedCard) confirmedCard.textContent = confirmed;
  if (dismissedCard) dismissedCard.textContent = dismissed;


  // ── DONUT CHART ──
  if (donutChart) {

    if (helmet + speed + plate === 0) {
      donutChart.data.datasets[0].data = [1, 0, 0];

      donutChart.data.datasets[0].backgroundColor =
        ['#1e2d45', '#1e2d45', '#1e2d45'];

    } else {
      donutChart.data.datasets[0].data = [
        helmet,
        speed,
        plate
      ];

      donutChart.data.datasets[0].backgroundColor =
        ['#e05252', '#f5a623', '#4f8ef7'];
    }

    donutChart.update();
  }


  // ── LEGEND VALUES ──
  const elTotal = document.getElementById('donut-total');
  const dlHelmet = document.getElementById('dl-helmet');
  const dlSpeed = document.getElementById('dl-speed');
  const dlPlate = document.getElementById('dl-plate');

  if (elTotal) elTotal.textContent = total;
  if (dlHelmet) dlHelmet.textContent = helmet;
  if (dlSpeed) dlSpeed.textContent = speed;
  if (dlPlate) dlPlate.textContent = plate;

}


// ── FETCH STATS FOR CHART ──────────────────────
async function fetchStatsForChart() {

  try {

    console.log('🔥 fetchStatsForChart EXECUTED');

    const res = await fetch('/api/stats', {
      credentials: 'include'
    });

    if (!res.ok) {
      console.error('Stats API error:', res.status);
      return;
    }

    const data = await res.json();

    console.log('📊 Stats from API:', data);


    // VIOLATION COUNTS
    const helmet = Number(data.helmet || 0);
    const speed = Number(data.overspeeding || 0);
    const plate = Number(data.plate || 0);
    const total = Number(data.total || 0);
    const deletedTotal = Number(data.deleted_total || 0);


    // REVIEW STATUS COUNTS
    const pendingReview = Number(data.pending_review || 0);
    const confirmed = Number(data.confirmed || 0);
    const dismissed = Number(data.dismissed || 0);


    console.log('📋 Review Status Counts:', {
      pendingReview,
      confirmed,
      dismissed
    });


    // UPDATE ALL DASHBOARD CARDS
    updateDonut(
      helmet,
      speed,
      plate,
      total,
      deletedTotal,
      pendingReview,
      confirmed,
      dismissed
    );


    // REFRESH TRENDS
    pushTrend(helmet, speed);

  } catch (e) {

    console.error('❌ fetchStatsForChart error:', e);

  }

}


// ── SPARKLINE ──────────────────────
let sparkChart = null;
let lastSpeedReadingId = 0;
let speedActivityInitialized = false;
const sparkData = Array(20).fill(0);

function initSparkline() {

  const ctx = document.getElementById('speed-sparkline');
  if (!ctx) return;

  ctx.style.height = '60px';
  ctx.style.maxHeight = '60px';

  sparkChart = new Chart(ctx, {
    type: 'line',
    data: {
      labels: sparkData.map(() => ''),
      datasets: [{
        data: [...sparkData],
        borderColor: '#4f8ef7',
        backgroundColor: 'rgba(79,142,247,.08)',
        borderWidth: 1.5,
        pointRadius: 0,
        tension: 0.4,
        fill: true,
      }]
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      animation: false,
      plugins: {
        legend: { display: false },
        tooltip: { enabled: false }
      },
      scales: {
        x: { display: false },
        y: { display: false, min: 0 }
      }
    }
  });
}

// ── FETCH SPEED ACTIVITY FROM MONGODB ──────────────────
// ==========================================
// LIVE SPEED ACTIVITY
// ==========================================

async function fetchSpeedActivity() {
  try {
    const res = await fetch('/api/speed-activity', {
      credentials: 'include',
      cache: 'no-store'
    });

    if (!res.ok) {
      console.error('Speed activity API error:', res.status);
      return;
    }

    const result = await res.json();
    const readings = result.readings || [];

    if (!sparkChart || readings.length === 0) return;

    // First load: display the latest 20 readings.
    if (!speedActivityInitialized) {

      const initialReadings = readings.slice(-20);

      const values = initialReadings.map(
        reading => Number(reading.speed)
      );

      const paddedValues = [
        ...Array(Math.max(0, 20 - values.length)).fill(0),
        ...values
      ];

      sparkData.splice(0, sparkData.length, ...paddedValues);

      lastSpeedReadingId = Math.max(
        ...initialReadings.map(r => Number(r.id))
      );

      speedActivityInitialized = true;

      sparkChart.data.datasets[0].data = [...sparkData];
      sparkChart.update('none');

      return;
    }

    // Find every new speed reading since the last request.
    const newReadings = readings
      .filter(r => Number(r.id) > lastSpeedReadingId)
      .sort((a, b) => Number(a.id) - Number(b.id));

    if (newReadings.length === 0) return;

    newReadings.forEach(reading => {

      const speed = Number(reading.speed);

      if (!Number.isFinite(speed)) return;

      sparkData.push(speed);
      sparkData.shift();

      lastSpeedReadingId = Math.max(
        lastSpeedReadingId,
        Number(reading.id)
      );
    });

    sparkChart.data.datasets[0].data = [...sparkData];

    sparkChart.update('none');

    console.log(
      '📈 New vehicle speed readings:',
      newReadings
    );

  } catch (error) {
    console.error('Live speed activity error:', error);
  }
}

function pushSparkline(val) {

  if (!sparkChart) return;

  sparkData.push(val);
  sparkData.shift();

  sparkChart.data.datasets[0].data = [...sparkData];
  sparkChart.update();

}


// ── TRENDS CHART ──────────────────────
let trendsChart = null;

function initTrends() {

  const ctx = document.getElementById('trends-chart');
  if (!ctx) return;

  trendsChart = new Chart(ctx, {
    type: 'line',
    data: {
      labels: [],
      datasets: [
        {
          label: 'No Helmet',
          data: [],
          borderColor: '#e05252',
          backgroundColor: 'rgba(224,82,82,.07)',
          borderWidth: 2,
          pointRadius: 4,
          pointBackgroundColor: '#e05252',
          tension: 0.4,
          fill: true,
        },
        {
          label: 'Overspeeding',
          data: [],
          borderColor: '#f5a623',
          backgroundColor: 'rgba(245,166,35,.07)',
          borderWidth: 2,
          pointRadius: 4,
          pointBackgroundColor: '#f5a623',
          tension: 0.4,
          fill: true,
        }
      ]
    },

    options: {
      responsive: true,
      maintainAspectRatio: false,
      animation: { duration: 300 },

      plugins: {
        legend: {
          labels: {
            color: '#8fa8cc',
            font: { family: 'Exo 2', size: 11 },
            boxWidth: 10,
            padding: 12,
          }
        },

        tooltip: {
          callbacks: {
            label: ctx =>
              ` ${ctx.dataset.label}: ${ctx.raw} detections`
          }
        },

        zoom: {
          zoom: {
            wheel: { enabled: true },
            pinch: { enabled: true },
            mode: 'x',
          },
          pan: {
            enabled: true,
            mode: 'x',
          }
        }
      },

      scales: {
        x: {
          ticks: {
            color: '#4a6080',
            font: { family: 'Share Tech Mono', size: 9 },
            maxTicksLimit: 10,
            maxRotation: 45,
          },
          grid: {
            color: 'rgba(255,255,255,.03)'
          }
        },

        y: {
          ticks: {
            color: '#4a6080',
            font: { family: 'Share Tech Mono', size: 10 },
            stepSize: 1,
          },
          grid: {
            color: 'rgba(255,255,255,.03)'
          },
          beginAtZero: true,
        }
      }
    }
  });

  fetchTrendData('today');

}


// ── FETCH REAL DATA FROM MONGODB ──────────────────────


async function fetchTrendData(range = 'today') {
  try {
    const res = await fetch('/api/violations?limit=10000', {
      credentials: 'include'
    });

    if (!res.ok) {
      console.error('Trends API error:', res.status);
      return;
    }

    const docs = await res.json();
    const now = new Date();

    console.log('📋 Violation records:', docs);

    // Read the actual MongoDB timestamp
    const records = docs.map(d => {
      const rawTimestamp = d.timestamp || (
        d.date && d.time ? `${d.date} ${d.time}` : null
      );

      return {
        ...d,
        parsedDate: rawTimestamp ? new Date(rawTimestamp) : null
      };
    }).filter(d =>
      d.parsedDate && !isNaN(d.parsedDate.getTime())
    );

    // Apply date range
    const filtered = records.filter(d => {
      const diff = now.getTime() - d.parsedDate.getTime();

      if (range === 'today') {
        return d.parsedDate.toDateString() === now.toDateString();
      }

      if (range === 'hour') {
        return diff >= 0 && diff <= 60 * 60 * 1000;
      }

      return true;
    });

    // Group records by hour
    const buckets = {};

    filtered.forEach(d => {
      const date = d.parsedDate;

      const hourKey = new Date(
        date.getFullYear(),
        date.getMonth(),
        date.getDate(),
        date.getHours()
      ).getTime();

      if (!buckets[hourKey]) {
        buckets[hourKey] = {
          helmet: 0,
          speed: 0
        };
      }

      const type = (d.violation_type || d.type || '')
        .toLowerCase()
        .replace(/[\s-]+/g, '_');

      if (type === 'no_helmet') {
        buckets[hourKey].helmet++;
      } else if (type === 'overspeeding') {
        buckets[hourKey].speed++;
      }
    });

    // Sort chronologically
    const sorted = Object.keys(buckets)
      .map(Number)
      .sort((a, b) => a - b);

    const labels = sorted.map(key =>
      new Date(key).toLocaleTimeString([], {
        hour: '2-digit',
        minute: '2-digit',
        hour12: true
      })
    );

    const helmetData = sorted.map(key => buckets[key].helmet);
    const speedData = sorted.map(key => buckets[key].speed);

    if (!trendsChart) return;

    trendsChart.data.labels = labels;
    trendsChart.data.datasets[0].data = helmetData;
    trendsChart.data.datasets[1].data = speedData;

    if (typeof trendsChart.resetZoom === 'function') {
      trendsChart.resetZoom();
    }

    trendsChart.update();

    console.log(`📈 Trends loaded: ${filtered.length} active records, range: ${range}`);

    console.table({
      labels,
      helmet: helmetData,
      overspeeding: speedData
    });

  } catch (e) {
    console.error('❌ fetchTrendData error:', e);
  }
}



function changeTrendRange(range) {
  fetchTrendData(range);
}

function refreshTrends() {

  const range =
    document.getElementById('trend-range')?.value || 'today';

  fetchTrendData(range);

}


// KEEP pushTrend FOR COMPATIBILITY
function pushTrend(helmetTotal, speedTotal) {

  const range =
    document.getElementById('trend-range')?.value || 'today';

  fetchTrendData(range);

}


// ── INIT ALL ──────────────────────
document.addEventListener('DOMContentLoaded', () => {

  initDonut();
  initSparkline();
  initTrends();

  fetchSpeedActivity();

  setInterval(() => {
    fetchStatsForChart();
    fetchSpeedActivity();
  }, 500);

});
