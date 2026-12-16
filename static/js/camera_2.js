
const CAMERAS = [
  {
    id: 'cam1',
    name: 'CCTV - 1 · USTP Mobod, Oroquieta City',
    stream: '/api/local-camera/video_feed'
  },
  {
    id: 'speed_cam',
    name: 'CCTV - 2 · Oroquieta City Plaza',
    // stream: '/api/local-camera/camera02/video_feed'
},
  {
    id: 'cam3',
    name: 'CCTV - 3 · Camera 3',
    stream: null
  },
  {
    id: 'cam4',
    name: 'CCTV - 4 · Camera 4',
    stream: null
  }
];

const NAV_PAGE_NAME = 'camera';
const RETRY_MS = 5000;

// If your dashboard and API are on different origins,
// set window.API_BASE to your FastAPI server URL.
const CALIBRATION_API_BASE = window.API_BASE || '';

const camTiles = {};
let camMode = 'grid';
let camFocusId = null;
let camClock = null;
let camActive = false;

let calibrationState = null;
let calibrationPoints = [];
let calibrationDragging = null;
let calibrationLoading = false;

const $ = id => document.getElementById(id);

const OFFLINE_SVG = `
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor"
       stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">
    <path d="M2 8.8a15 15 0 0 1 20 0"/>
    <path d="M5 12.5a10 10 0 0 1 14 0"/>
    <path d="M8.5 16a5 5 0 0 1 7 0"/>
    <circle cx="12" cy="19.5" r="0.8"/>
    <path d="M3 3l18 18"/>
  </svg>`;


/* ═══════════════════════════════════════
   CALIBRATION API
═══════════════════════════════════════ */

async function calibrationRequest(endpoint, method = 'GET', body = null) {
  const options = {
    method,
    headers: {
      'Content-Type': 'application/json'
    }
  };

  if (body !== null) {
    options.body = JSON.stringify(body);
  }

  const response = await fetch(
    `${CALIBRATION_API_BASE}/api/calibration${endpoint}`,
    options
  );

  let data = {};

  try {
    data = await response.json();
  } catch (_) {
    data = {};
  }

  if (!response.ok) {
    throw new Error(
      data.detail || data.message || `Request failed (${response.status})`
    );
  }

  return data;
}
/* ═══════════════════════════════════════
   DYNAMIC CAMERA SPEED LIMITS
═══════════════════════════════════════ */

let cameraSpeedLimits = {};

async function speedLimitRequest(endpoint, method = 'GET', body = null) {
  const options = {
    method,
    credentials: 'include',
    headers: {
      'Content-Type': 'application/json'
    }
  };

  if (body !== null) {
    options.body = JSON.stringify(body);
  }

  const response = await fetch(
    `${CALIBRATION_API_BASE}/api/camera-speed-limits${endpoint}`,
    options
  );

  let data = {};

  try {
    data = await response.json();
  } catch (_) {
    data = {};
  }

  if (!response.ok) {
    throw new Error(
      data.detail || data.message || `Request failed (${response.status})`
    );
  }

  return data;
}
/* ═══════════════════════════════════════
   CAMERA 01 SOURCE SWITCHING
═══════════════════════════════════════ */

let camera01Source = 'video';
let camera01Switching = false;

async function switchCamera01Source(source) {
  if (!['video', 'cctv'].includes(source)) {
    return;
  }

  if (camera01Switching) return;

  const tile = camTiles.cam1;
  if (!tile) return;

  const videoButton = tile.el.querySelector('.cam-source-video');
  const cctvButton = tile.el.querySelector('.cam-source-cctv');
  const status = tile.el.querySelector('.cam-source-status');

  camera01Switching = true;

  [videoButton, cctvButton].forEach(button => {
    if (button) button.disabled = true;
  });

  if (status) {
    status.textContent = 'Switching source...';
    status.dataset.type = 'info';
  }

  try {
    const response = await fetch(
      `${CALIBRATION_API_BASE}/api/local-camera/switch-source`,
      {
        method: 'POST',
        credentials: 'include',
        headers: {
          'Content-Type': 'application/json'
        },
        body: JSON.stringify({ source })
      }
    );

    let data = {};

    try {
      data = await response.json();
    } catch (_) {
      data = {};
    }

    if (!response.ok) {
      throw new Error(
        data.detail || data.message || `Request failed (${response.status})`
      );
    }

    if (data.success === false) {
      throw new Error(data.message || 'Unable to switch camera source.');
    }

    camera01Source = source;

    updateCamera01SourceUI();

    if (status) {
      status.textContent =
        source === 'video'
          ? 'Prerecorded video selected.'
          : 'Live CCTV selected.';

      status.dataset.type = 'success';
    }

    // Reconnect the browser stream so it receives the new source.
    const img = tile.img;

    img.onload = null;
    img.onerror = null;
    img.removeAttribute('src');

    setLive(tile, false);

    if (
      camActive &&
      (
        camMode === 'grid' ||
        (camMode === 'single' && camFocusId === 'cam1')
      )
    ) {
      startStream('cam1');
    }

  } catch (error) {
    if (status) {
      status.textContent = `Switch failed: ${error.message}`;
      status.dataset.type = 'error';
    }

    console.error('Camera 01 source switch failed:', error);

  } finally {
    camera01Switching = false;

    [videoButton, cctvButton].forEach(button => {
      if (button) button.disabled = false;
    });
  }
}

function updateCamera01SourceUI() {
  const tile = camTiles.cam1;
  if (!tile) return;

  const videoButton = tile.el.querySelector('.cam-source-video');
  const cctvButton = tile.el.querySelector('.cam-source-cctv');

  if (!videoButton || !cctvButton) return;

  videoButton.classList.toggle(
    'active',
    camera01Source === 'video'
  );

  cctvButton.classList.toggle(
    'active',
    camera01Source === 'cctv'
  );
}

function createCamera01SourceUI(tile) {
  if (tile.querySelector('.lm-source-controls')) return;

  const controls = document.createElement('div');
  controls.className = 'lm-source-controls';

  controls.innerHTML = `
    <div class="lm-source-heading">
      <strong>CAMERA 01 SOURCE</strong>
      <span>Choose video input</span>
    </div>

    <div class="lm-source-buttons">
      <button type="button" class="cam-source-video active">
        Prerecorded Video
      </button>

      <button type="button" class="cam-source-cctv">
        Live CCTV
      </button>
    </div>

    <div class="cam-source-status" role="status">
      Prerecorded video selected.
    </div>
  `;

  tile.appendChild(controls);

  controls.querySelector('.cam-source-video').addEventListener(
    'click',
    () => switchCamera01Source('video')
  );

  controls.querySelector('.cam-source-cctv').addEventListener(
    'click',
    () => switchCamera01Source('cctv')
  );

  updateCamera01SourceUI();
}

function setSpeedLimitStatus(message, type = 'info') {
  const status = $('lm-speed-status');

  if (!status) return;

  status.textContent = message;
  status.dataset.type = type;
}

async function loadCameraSpeedLimits() {
  try {
    setSpeedLimitStatus('Loading camera speed limits...', 'info');

    const data = await speedLimitRequest('');

    if (!data.success || !Array.isArray(data.cameras)) {
      throw new Error('Invalid speed-limit response.');
    }

    cameraSpeedLimits = {};

    data.cameras.forEach(camera => {
      cameraSpeedLimits[camera.camera_id] = camera.speed_limit;
    });

    updateSpeedLimitInput();

    setSpeedLimitStatus(
      'Camera speed limits loaded.',
      'success'
    );

  } catch (error) {
    setSpeedLimitStatus(
      `Unable to load speed limits: ${error.message}`,
      'error'
    );
  }
}

function updateSpeedLimitInput() {
  const cameraSelect = $('lm-speed-camera');
  const speedInput = $('lm-speed-value');

  if (!cameraSelect || !speedInput) return;

  const cameraId = cameraSelect.value;
  const limit = cameraSpeedLimits[cameraId];

  if (limit !== undefined) {
    speedInput.value = limit;
  }
}

async function saveCameraSpeedLimit() {
  const cameraId = $('lm-speed-camera').value;
  const speedLimit = Number($('lm-speed-value').value);
  const saveButton = $('lm-speed-save');

  if (!Number.isFinite(speedLimit) || speedLimit < 5 || speedLimit > 200) {
    setSpeedLimitStatus(
      'Enter a speed limit between 5 and 200 km/h.',
      'error'
    );
    return;
  }

  saveButton.disabled = true;
  saveButton.textContent = 'Saving...';

  try {
    const result = await speedLimitRequest(
      `/${encodeURIComponent(cameraId)}`,
      'PUT',
      { speed_limit: speedLimit }
    );

    cameraSpeedLimits[cameraId] = result.speed_limit;

    setSpeedLimitStatus(
      `${cameraId} speed limit saved: ${result.speed_limit} km/h.`,
      'success'
    );

  } catch (error) {
    setSpeedLimitStatus(
      `Save failed: ${error.message}`,
      'error'
    );
  } finally {
    saveButton.disabled = false;
    saveButton.textContent = 'Save Speed Limit';
  }
}
function setCalibrationStatus(message, type = 'info') {
  const status = $('calibration-status');

  if (!status) return;

  status.textContent = message;
  status.dataset.type = type;
}

function updateCalibrationState(data) {
  if (!data || !data.ready) {
    calibrationState = null;
    setCalibrationStatus(
      data?.message || 'Detection is not running.',
      'warning'
    );
    return;
  }

  calibrationState = data;
  calibrationPoints = data.points.map(point => [
    Number(point[0]),
    Number(point[1])
  ]);

  drawCalibrationPoints();

  if (data.dirty) {
    setCalibrationStatus(
      'Points changed — click Apply before saving.',
      'warning'
    );
  } else {
    setCalibrationStatus(
      'Calibration active.',
      'success'
    );
  }
}

async function loadCalibration() {
  if (calibrationLoading) return;

  calibrationLoading = true;

  try {
    const data = await calibrationRequest('');
    updateCalibrationState(data);
  } catch (error) {
    setCalibrationStatus(
      `Cannot load calibration: ${error.message}`,
      'error'
    );
  } finally {
    calibrationLoading = false;
  }
}


/* ═══════════════════════════════════════
   BUILD CALIBRATION OVERLAY
═══════════════════════════════════════ */

function createCalibrationUI(tile) {
  if (tile.querySelector('.lm-calibration-overlay')) return;

  const svgNS = 'http://www.w3.org/2000/svg';

  const svg = document.createElementNS(svgNS, 'svg');
  svg.setAttribute('viewBox', '0 0 1280 720');
  svg.setAttribute('preserveAspectRatio', 'none');
  svg.classList.add('lm-calibration-overlay');

  const polygon = document.createElementNS(svgNS, 'polygon');
  polygon.classList.add('calibration-line');
  svg.appendChild(polygon);

  const circles = [];

  for (let i = 0; i < 4; i++) {
    const circle = document.createElementNS(svgNS, 'circle');

    circle.setAttribute('r', '17');
    circle.classList.add('calibration-point');
    circle.dataset.index = i;

    const label = document.createElementNS(svgNS, 'text');
    label.classList.add('calibration-label');
    label.textContent = `P${i + 1}`;

    svg.appendChild(circle);
    svg.appendChild(label);

    circles.push({ circle, label });
  }

  tile.appendChild(svg);

  const controls = document.createElement('div');
  controls.className = 'lm-calibration-controls';

  controls.innerHTML = `
    <button type="button" class="cal-apply">Apply</button>
    <button type="button" class="cal-save">Save</button>
    <button type="button" class="cal-reset">Reset</button>
  `;

  tile.appendChild(controls);

  const status = document.createElement('div');
  status.id = 'calibration-status';
  status.className = 'lm-calibration-status';
  status.textContent = 'Loading calibration...';

  tile.appendChild(status);

  // Store references for updating the overlay.
  tile.calibrationSvg = svg;
  tile.calibrationPolygon = polygon;
  tile.calibrationCircles = circles;
  tile.calibrationControls = controls;

  // Apply button.
  controls.querySelector('.cal-apply').addEventListener('click', async () => {
    try {
      setCalibrationStatus('Applying calibration...', 'info');

      const result = await calibrationRequest('/apply', 'POST');

      updateCalibrationState(result.calibration);

      setCalibrationStatus(
        result.message || 'Calibration applied.',
        'success'
      );
    } catch (error) {
      setCalibrationStatus(
        `Apply failed: ${error.message}`,
        'error'
      );
    }
  });

  // Save button.
  controls.querySelector('.cal-save').addEventListener('click', async () => {
    try {
      setCalibrationStatus('Saving calibration...', 'info');

      const result = await calibrationRequest('/save', 'POST');

      updateCalibrationState(result.calibration);

      setCalibrationStatus(
        result.message || 'Calibration saved.',
        'success'
      );
    } catch (error) {
      setCalibrationStatus(
        `Save failed: ${error.message}`,
        'error'
      );
    }
  });

  // Reset button.
  controls.querySelector('.cal-reset').addEventListener('click', async () => {
    if (!confirm('Restore the default P1-P4 calibration points?')) {
      return;
    }

    try {
      setCalibrationStatus('Restoring default points...', 'info');

      const result = await calibrationRequest('/reset', 'POST');

      updateCalibrationState(result.calibration);

      setCalibrationStatus(
        result.message || 'Default calibration restored.',
        'success'
      );
    } catch (error) {
      setCalibrationStatus(
        `Reset failed: ${error.message}`,
        'error'
      );
    }
  });

  // Dragging points.
  circles.forEach(({ circle }, index) => {
    circle.addEventListener('pointerdown', event => {
      if (camMode !== 'single' || camFocusId !== 'cam1') return;

      event.preventDefault();
      event.stopPropagation();

      calibrationDragging = {
        index,
        pointerId: event.pointerId
      };

      circle.setPointerCapture(event.pointerId);

      setCalibrationStatus(
        `Moving P${index + 1}...`,
        'info'
      );
    });

    circle.addEventListener('pointermove', event => {
      if (
        !calibrationDragging ||
        calibrationDragging.index !== index
      ) {
        return;
      }

      const rect = svg.getBoundingClientRect();

      if (!rect.width || !rect.height) return;

      const x = (event.clientX - rect.left) / rect.width * 1280;
      const y = (event.clientY - rect.top) / rect.height * 720;

      calibrationPoints[index] = [
        Math.max(20, Math.min(1259, x)),
        Math.max(20, Math.min(699, y))
      ];

      drawCalibrationPoints();
    });

    const finishDrag = async event => {
      if (
        !calibrationDragging ||
        calibrationDragging.index !== index
      ) {
        return;
      }

      calibrationDragging = null;

      const [x, y] = calibrationPoints[index];

      try {
        setCalibrationStatus(
          `Updating P${index + 1}...`,
          'info'
        );

        const result = await calibrationRequest(
          '/point',
          'POST',
          {
            index,
            x,
            y
          }
        );

        updateCalibrationState(result.calibration);

        setCalibrationStatus(
          `P${index + 1} updated. Click Apply to activate.`,
          'warning'
        );
      } catch (error) {
        setCalibrationStatus(
          `Point update failed: ${error.message}`,
          'error'
        );

        // Reload the actual backend coordinates.
        await loadCalibration();
      }
    };

    circle.addEventListener('pointerup', finishDrag);
    circle.addEventListener('pointercancel', finishDrag);
  });
}


/* ═══════════════════════════════════════
   DRAW CALIBRATION POINTS
═══════════════════════════════════════ */

function drawCalibrationPoints() {
  const tile = camTiles.cam1?.el;

  if (!tile || !tile.calibrationSvg) return;
  if (!calibrationPoints || calibrationPoints.length !== 4) return;

  const polygon = tile.calibrationPolygon;
  const circles = tile.calibrationCircles;

  const pointsString = calibrationPoints
    .map(point => `${point[0]},${point[1]}`)
    .join(' ');

  polygon.setAttribute('points', pointsString);

  calibrationPoints.forEach(([x, y], index) => {
    const { circle, label } = circles[index];

    circle.setAttribute('cx', x);
    circle.setAttribute('cy', y);

    label.setAttribute('x', x);
    label.setAttribute('y', Math.max(28, y - 25));
  });
}

function updateCalibrationVisibility() {
  const tile = camTiles.cam1?.el;

  if (!tile) return;

  const active = (
    camMode === 'single' &&
    camFocusId === 'cam1'
  );

  tile.classList.toggle('calibration-active', active);

  if (tile.calibrationSvg) {
    tile.calibrationSvg.style.display = active ? 'block' : 'none';
  }

  if (tile.calibrationControls) {
    tile.calibrationControls.style.display = active ? 'flex' : 'none';
  }

  const status = $('calibration-status');

  if (status) {
    status.style.display = active ? 'block' : 'none';
  }
}


/* ═══════════════════════════════════════
   BUILD CAMERA TILES
═══════════════════════════════════════ */

function buildTiles() {
  const grid = $('lm-grid');
  const select = $('lm-select');

  grid.innerHTML = '';
  select.innerHTML = '<option value="all">All cameras</option>';

  CAMERAS.forEach(cam => {
    const el = document.createElement('div');
    el.className = 'lm-tile';

    el.innerHTML = `
      <span class="lm-label">${cam.name}</span>
      <span class="lm-rec">● REC</span>

      <img alt="${cam.name}">

      <div class="lm-offline">
        ${OFFLINE_SVG}
        <span>Camera is offline</span>
      </div>

      <span class="lm-time"></span>

      <div class="lm-ai-panel">
        <div class="lm-ai-header">
          <span>AI DETECTION</span>
          <span class="lm-ai-status">WAITING</span>
        </div>

        <div class="lm-ai-data">
          <div>
            <small>VEHICLES</small>
            <strong class="ai-vehicles">0</strong>
          </div>

          <div>
            <small>PLATE NUMBER</small>
            <strong class="ai-plate">Waiting...</strong>
          </div>

          <div>
            <small>VIOLATION</small>
            <strong class="ai-violation">None</strong>
          </div>

          <div>
            <small>SPEED</small>
            <strong class="ai-speed">-- km/h</strong>
          </div>
        </div>
      </div>

      <button class="lm-view" type="button">View</button>
    `;

    grid.appendChild(el);

    el.querySelector('.lm-view').addEventListener('click', () => {
      select.value = cam.id;
      showSingle(cam.id);
    });

    const opt = document.createElement('option');
    opt.value = cam.id;
    opt.textContent = cam.name;
    select.appendChild(opt);

    camTiles[cam.id] = {
      cam,
      el,
      img: el.querySelector('img'),
      timer: null
    };

    // Only CAM-01 receives calibration controls.
    // Only CAM-01 receives calibration and source controls.
    if (cam.id === 'cam1') {
      createCalibrationUI(el);
      createCamera01SourceUI(el);
    }
  });
}


/* ═══════════════════════════════════════
   STREAM CONTROL
═══════════════════════════════════════ */

function setLive(tile, live) {
  tile.el.classList.toggle('live', live);
  updateStatus();
}

function startStream(id) {
  const tile = camTiles[id];

  if (!tile) return;

  clearTimeout(tile.timer);

  if (!tile.cam.stream) {
    setLive(tile, false);
    return;
  }

  // Don't reconnect if the stream is already connected.
  if (tile.img.getAttribute('src')) {
    return;
  }

  tile.img.onload = () => setLive(tile, true);

  tile.img.onerror = () => {
    setLive(tile, false);
    tile.img.removeAttribute('src');

    if (camActive) {
      tile.timer = setTimeout(
        () => startStream(id),
        RETRY_MS
      );
    }
  };

  const sep = tile.cam.stream.includes('?') ? '&' : '?';
  if (tile.img.getAttribute("src")) {
    return;
}
  tile.img.src = `${tile.cam.stream}${sep}t=${Date.now()}`;
}

function stopStream(id) {
  const tile = camTiles[id];

  if (!tile) return;

  clearTimeout(tile.timer);

  tile.img.onload = null;
  tile.img.onerror = null;
  tile.img.removeAttribute('src');

  setLive(tile, false);
}


/* ═══════════════════════════════════════
   GRID AND FOCUS VIEWS
═══════════════════════════════════════ */

function showGrid() {
  camMode = 'grid';
  camFocusId = null;

  $('lm-grid').classList.remove('single');

  $('lm-title').textContent = 'Camera Grid View';

  $('lm-grid-btn').classList.add('lm-btn-primary');
  $('lm-view-btn').classList.remove('lm-btn-primary');

  CAMERAS.forEach(camera => {
    camTiles[camera.id].el.classList.remove('hidden');
    startStream(camera.id);
  });

  updateCalibrationVisibility();
}

function showSingle(id) {
  if (!camTiles[id]) return;

  camMode = 'single';
  camFocusId = id;

  $('lm-grid').classList.add('single');

  $('lm-title').textContent = camTiles[id].cam.name;

  $('lm-grid-btn').classList.remove('lm-btn-primary');
  $('lm-view-btn').classList.add('lm-btn-primary');

  CAMERAS.forEach(camera => {
    const focused = camera.id === id;

    camTiles[camera.id].el.classList.toggle(
      'hidden',
      !focused
    );

    if (focused) {
      startStream(camera.id);
    } else {
      stopStream(camera.id);
    }
  });

  updateCalibrationVisibility();

  // Load current backend points when CAM-01 is focused.
  if (id === 'cam1') {
    loadCalibration();
  }
}


/* ═══════════════════════════════════════
   STATUS
═══════════════════════════════════════ */

function updateStatus() {
  const live = Object.values(camTiles).filter(
    tile => tile.el.classList.contains('live')
  ).length;

  const pill = $('lm-live');

  if (pill) {
    pill.textContent = live ? `● ${live} Live` : 'Offline';
    pill.classList.toggle('off', !live);
  }

  const status = $('fc-status');

  if (status) {
    status.textContent = live ? 'ONLINE' : 'OFFLINE';
    status.classList.toggle('green', !!live);
    status.classList.toggle('red', !live);
  }
}

function updateAIDetection(cameraId, data) {
  const tile = camTiles[cameraId];

  if (!tile) return;

  const el = tile.el;

  el.querySelector('.ai-vehicles').textContent =
    data.vehicle_count ?? 0;

  el.querySelector('.ai-plate').textContent =
    data.plate_number || 'Not recognized';

  el.querySelector('.ai-violation').textContent =
    data.violation_type || 'None';

  el.querySelector('.ai-speed').textContent =
    data.speed != null
      ? `${data.speed} km/h`
      : '-- km/h';

  el.querySelector('.lm-ai-status').textContent = 'ACTIVE';
}

function tickClock() {
  const now = new Date().toLocaleTimeString([], {
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit'
  });

  document.querySelectorAll('.lm-time').forEach(el => {
    el.textContent = now;
  });
}


/* ═══════════════════════════════════════
   OPEN AND CLOSE CAMERA PAGE
═══════════════════════════════════════ */

function initCameraPage() {
  if (!$('lm-grid')) return;

  camActive = true;

  if (!Object.keys(camTiles).length) {
    buildTiles();

    $('lm-select').addEventListener('change', event => {
      event.target.value === 'all'
        ? showGrid()
        : showSingle(event.target.value);
    });

    $('lm-grid-btn').addEventListener('click', () => {
      $('lm-select').value = 'all';
      showGrid();
    });

    $('lm-view-btn').addEventListener('click', () => {
      const selected = $('lm-select').value;

      const id = selected === 'all'
        ? (CAMERAS.find(camera => camera.stream) || CAMERAS[0]).id
        : selected;

      $('lm-select').value = id;
      showSingle(id);
    });
  }

  tickClock();

  clearInterval(camClock);
  camClock = setInterval(tickClock, 1000);

  if (camMode === 'single' && camFocusId) {
    $('lm-select').value = camFocusId;
    showSingle(camFocusId);
  } else {
    $('lm-select').value = 'all';
    showGrid();
  }
  // Initialize dynamic speed-limit controls.
if ($('lm-speed-camera') && !$('lm-speed-camera').dataset.initialized) {
  $('lm-speed-camera').dataset.initialized = 'true';

  $('lm-speed-camera').addEventListener('change', updateSpeedLimitInput);

  $('lm-speed-save').addEventListener('click', saveCameraSpeedLimit);
}

loadCameraSpeedLimits();
}

function stopCameraPage() {
  // Stop only the page clock.
  // Keep MJPEG connections alive.
  clearInterval(camClock);

  // Do not remove image sources.
  // Do not set camActive to false.
  // This allows streams to continue and retry if disconnected.
}


/* ═══════════════════════════════════════
   SIDEBAR NAVIGATION
═══════════════════════════════════════ */

document.addEventListener('DOMContentLoaded', () => {
  document.querySelectorAll('.nav-item').forEach(item => {
    item.addEventListener('click', () => {
      if (item.dataset.page === NAV_PAGE_NAME) {
        initCameraPage();
      } else if (camActive) {
        stopCameraPage();
      }
    });
  });

  const page = $('page-camera');

  if (page && page.classList.contains('active')) {
    initCameraPage();
  }
});


/* ═══════════════════════════════════════
   PAUSE STREAMS WHEN TAB IS HIDDEN
═══════════════════════════════════════ */

document.addEventListener("visibilitychange", () => {
    if (!document.hidden && camActive) {
        console.log("Camera tab is visible. Checking camera streams...");

        Object.keys(camTiles).forEach(id => {
            const tile = camTiles[id];

            if (
                tile &&
                tile.cam.stream &&
                !tile.img.getAttribute("src")
            ) {
                startStream(id);
            }
        });
    }
});
