// /* ═══════════════════════════════
//    HEATMAP — Leaflet + real data
// ═══════════════════════════════ */
// console.log('MAP.JS v2 LOADED');
// const CAMERA_POS  =[
//   [8.497755218417998, 123.78692977950216],
//   [8.486060521511709, 123.80677173783118]
// ]

// const DEFAULT_ZOOM = 15;

// let map         = null;
// let heatLayer   = null;
// let markerLayer = null;

// function initMap() {
//   const mapEl = document.getElementById('violation-map');
//   if (!mapEl || map) return;

//   // CENTER ON YOUR ACTUAL CAMERA LOCATION
//   map = L.map('violation-map').setView(CAMERA_POS, DEFAULT_ZOOM);

//   // OpenStreetMap tiles (no API key needed)
//   L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
//     attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
//     maxZoom: 19
//   }).addTo(map);

//   L.control.zoom({ position: 'bottomright' }).addTo(map);

//   // CAMERA MARKER
//   const camIcon = L.divIcon({
//     className: '',
//     html: `<div style="
//       background:#4f8ef7;
//       border:2px solid #fff;
//       border-radius:50%;
//       width:14px; height:14px;
//       box-shadow: 0 0 8px #4f8ef7;
//     "></div>`,
//     iconSize: [14, 14],
//   });

//   L.marker(CAMERA_POS, { icon: camIcon })
//     .addTo(map)
//     .bindPopup('<b>CAMERA-01</b><br>USTP Mobod, Oroquieta City')
//     .openPopup();

//   fetchHeatmapData();
// }

// async function fetchHeatmapData() {
//   // Don't run if the map page hasn't been opened yet
//   if (!map) return;

//   try {
//     const res = await fetch('/api/heatmap');
//     if (!res.ok) return;
//     const data = await res.json();

//     console.log('📍 Heatmap data:', data);

//     if (heatLayer) map.removeLayer(heatLayer);

//     if (!data.length) {
//       console.log('No heatmap data');
//       return;
//     }

//     heatLayer = L.heatLayer(data, {
//     radius: 45,
//     blur: 25,
//     maxZoom: 18,
//     max: 1.0,
//     minOpacity: 0.5,
//       gradient: {
//         0.0: '#00f',
//         0.4: '#0ff',
//         0.6: '#0f0',
//         0.8: '#ff0',
//         1.0: '#f00'
//       }
//     }).addTo(map);

//     console.log(`✅ Heatmap rendered — ${data.length} points`);

//   } catch (e) {
//     console.error('❌ Heatmap error:', e);
//   }
// }

// function refreshHeatmap() {
//   fetchHeatmapData();
// }

// function resetMapView() {
//   if (map) map.setView(CAMERA_POS, DEFAULT_ZOOM);
// }

// // INIT WHEN MAP PAGE IS OPENED
// document.addEventListener('DOMContentLoaded', () => {
//   document.querySelectorAll('.nav-item').forEach(item => {
//     item.addEventListener('click', () => {
//       if (item.dataset.page === 'map') {
//         setTimeout(() => {
//           if (!map) initMap();
//           else map.invalidateSize(); // fix map size after show
//         }, 100);
//       }
//     });
//   });
// });

// // AUTO REFRESH EVERY 30 SECONDS
// setInterval(fetchHeatmapData, 30000);



/* ═══════════════════════════════
   HEATMAP — Leaflet + real data
═══════════════════════════════ */

console.log('MAP.JS v3 LOADED');

// CAMERA LOCATIONS
const CAMERA_POSITIONS = [
  {
    id: 'CAMERA-01',
    // name: 'USTP Mobod',
    lat: 8.497755218417998,
    lng: 123.78692977950216,
    address: 'USTP Mobod, Oroquieta City'
  },
  {
    id: 'CAMERA-02',
    // name: 'Second Camera',
    lat: 8.486060521511709,
    lng: 123.80677173783118,
    address: 'Plaza, Oroquieta City Plaza'
  }
];

const DEFAULT_ZOOM = 15;

let map = null;
let heatLayer = null;
let markerLayer = null;

function initMap() {
  const mapEl = document.getElementById('violation-map');
  if (!mapEl || map) return;

  // INITIALIZE MAP USING BOTH CAMERA LOCATIONS
  map = L.map('violation-map');

  // OpenStreetMap tiles
  L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
    attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
    maxZoom: 19
  }).addTo(map);

  L.control.zoom({ position: 'bottomright' }).addTo(map);

  // CAMERA ICON
  const camIcon = L.divIcon({
    className: '',
    html: `<div style="
      background:#4f8ef7;
      border:2px solid #fff;
      border-radius:50%;
      width:14px;
      height:14px;
      box-shadow:0 0 8px #4f8ef7;
    "></div>`,
    iconSize: [14, 14],
    iconAnchor: [7, 7]
  });

  // ADD ALL CAMERA MARKERS
 // ADD ALL CAMERA MARKERS WITH ALWAYS-VISIBLE LABELS
markerLayer = L.layerGroup().addTo(map);

CAMERA_POSITIONS.forEach(camera => {
  L.marker([camera.lat, camera.lng], { icon: camIcon })
    .addTo(markerLayer)
    .bindTooltip(
      `<b>${camera.id}</b><br>${camera.address}`,
      {
        permanent: true,
        direction: 'right',
        offset: [10, 0],
        className: 'camera-label'
      }
    );
});


  // FIT MAP TO SHOW BOTH CAMERAS
  const cameraBounds = L.latLngBounds(
    CAMERA_POSITIONS.map(camera => [camera.lat, camera.lng])
  );

  map.fitBounds(cameraBounds, { padding: [40, 40] });

  fetchHeatmapData();
}

async function fetchHeatmapData() {
    if (!map) return;

    try {
        const filter = document.getElementById('map-filter-type');
        const violationType = filter ? filter.value : 'all';

        const url = violationType === 'all'
            ? '/api/heatmap'
            : `/api/heatmap?violation_type=${encodeURIComponent(violationType)}`;

        const res = await fetch(url, {
            credentials: 'include',
            cache: 'no-store'
        });

        if (!res.ok) {
            console.error('Heatmap API error:', res.status);
            return;
        }

        const data = await res.json();

        console.log(`📍 Heatmap filter: ${violationType}`, data);

        if (heatLayer) {
            map.removeLayer(heatLayer);
            heatLayer = null;
        }

        if (!Array.isArray(data) || data.length === 0) {
            console.log(`No heatmap data for: ${violationType}`);
            return;
        }

        heatLayer = L.heatLayer(data, {
            radius: 45,
            blur: 25,
            maxZoom: 18,
            max: 1.0,
            minOpacity: 0.5,
            gradient: {
                0.0: '#00f',
                0.4: '#0ff',
                0.6: '#0f0',
                0.8: '#ff0',
                1.0: '#f00'
            }
        }).addTo(map);

        console.log(`✅ Heatmap rendered — ${data.length} points`);

    } catch (e) {
        console.error('❌ Heatmap error:', e);
    }
}

function refreshHeatmap() {
  fetchHeatmapData();
}

function resetMapView() {
  if (!map) return;

  const cameraBounds = L.latLngBounds(
    CAMERA_POSITIONS.map(camera => [camera.lat, camera.lng])
  );

  map.fitBounds(cameraBounds, { padding: [40, 40] });
}

// INIT WHEN MAP PAGE IS OPENED
// INIT WHEN MAP PAGE IS OPENED
document.addEventListener('DOMContentLoaded', () => {

    // MAP NAVIGATION
    document.querySelectorAll('.nav-item').forEach(item => {
        item.addEventListener('click', () => {
            if (item.dataset.page === 'map') {
                setTimeout(() => {
                    if (!map) {
                        initMap();
                    } else {
                        map.invalidateSize();
                        fetchHeatmapData();
                    }
                }, 100);
            }
        });
    });

    // HEATMAP VIOLATION FILTER
    const mapFilter = document.getElementById('map-filter-type');

    if (mapFilter) {
        mapFilter.addEventListener('change', () => {
            fetchHeatmapData();
        });
    }

});

// AUTO REFRESH EVERY 30 SECONDS
setInterval(fetchHeatmapData, 30000);
