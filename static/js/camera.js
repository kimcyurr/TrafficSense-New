/* ═══════════════════════════════
   CAMERA — live feed, fullscreen, clock
═══════════════════════════════ */

function camError() {
  const img = document.getElementById('cam-stream');
  const off = document.getElementById('cam-offline');
  if (img) img.style.display = 'none';
  if (off) off.style.display = 'flex';
}

function toggleFullscreen() {
  const feed = document.getElementById('cam-feed');
  if (!document.fullscreenElement) {
    feed.requestFullscreen && feed.requestFullscreen();
  } else {
    document.exitFullscreen && document.exitFullscreen();
  }
}

// Camera clock
function updateCamClock() {
  const el = document.getElementById('cam-time');
  if (el) el.textContent = new Date().toLocaleTimeString();
}
setInterval(updateCamClock, 1000);
updateCamClock();