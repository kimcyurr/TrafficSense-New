// async function loadPlates() {
//   const tbody = document.getElementById('plates-tbody');
//   try {
//     const res = await fetch('/api/plates');
//     const plates = await res.json();
//     if (!plates.length) {
//       tbody.innerHTML = '<tr><td colspan="7" class="empty-row">No plates captured yet.</td></tr>';
//       return;
//     }
//     tbody.innerHTML = plates.map(p => {
//       const dt = new Date(p.timestamp);
//       return `
//         <tr>
//           <td><img src="${p.image_url}" class="plate-thumb" alt="${p.plate_text}"/></td>
//           <td>${p.plate_text}</td>
//           <td>${p.track_id}</td>
//           <td>${(p.confidence * 100).toFixed(0)}%</td>
//           <td>${dt.toLocaleDateString()}</td>
//           <td>${dt.toLocaleTimeString()}</td>
//           <td><button class="delete-plate-btn" data-id="${p._id}">🗑️ Delete</button></td>
//         </tr>
//       `;
//     }).join('');

//     // attach listeners AFTER rows exist — must be inside loadPlates, run every refresh
//     tbody.querySelectorAll('.delete-plate-btn').forEach(btn => {
//       btn.addEventListener('click', async () => {
//         const plateId = btn.dataset.id;
//         if (!confirm('Delete this plate record?')) return;

//         try {
//           const res = await fetch(`/api/plates/${plateId}`, { method: 'DELETE' });
//           if (res.ok) {
//             btn.closest('tr').remove();
//           } else {
//             const err = await res.json();
//             alert(`Failed to delete: ${err.detail || res.status}`);
//           }
//         } catch (e) {
//           alert('Network error deleting plate');
//         }
//       });
//     });
//   } catch (err) {
//     tbody.innerHTML = '<tr><td colspan="7" class="empty-row">Failed to load plates.</td></tr>';
//   }
// }

// document.addEventListener('DOMContentLoaded', loadPlates);
// setInterval(loadPlates, 5000);


let allPlates = [];
let activeSearch = '';
let activeDate = '';

async function loadPlates() {
  const tbody = document.getElementById('plates-tbody');
  try {
    const res = await fetch('/api/plates');
    allPlates = await res.json();
    renderPlates(applyFiltersToData(allPlates));
  } catch (err) {
    tbody.innerHTML = '<tr><td colspan="7" class="empty-row">Failed to load plates.</td></tr>';
  }
}

function applyFiltersToData(plates) {
  return plates.filter(p => {
    const matchesSearch = !activeSearch ||
      (p.plate_text || '').toLowerCase().includes(activeSearch.toLowerCase());

    const matchesDate = !activeDate ||
      new Date(p.timestamp).toISOString().slice(0, 10) === activeDate;

    return matchesSearch && matchesDate;
  });
}

function renderPlates(plates) {
  const tbody = document.getElementById('plates-tbody');

  if (!plates.length) {
    tbody.innerHTML = '<tr><td colspan="7" class="empty-row">No plates found.</td></tr>';
    return;
  }

  tbody.innerHTML = plates.map(p => {
    const dt = new Date(p.timestamp);
    return `
      <tr>
        <td><img src="${p.image_url}" class="plate-thumb" alt="${p.plate_text}"/></td>
        <td>${p.plate_text}</td>
        <td>${p.track_id}</td>
        <td>${(p.confidence * 100).toFixed(0)}%</td>
        <td>${dt.toLocaleDateString()}</td>
        <td>${dt.toLocaleTimeString()}</td>
        <td><button class="delete-plate-btn" data-id="${p._id}">Delete</button></td>
      </tr>
    `;
  }).join('');

  tbody.querySelectorAll('.delete-plate-btn').forEach(btn => {
    btn.addEventListener('click', async () => {
      const plateId = btn.dataset.id;
      if (!confirm('Delete this plate record?')) return;
      try {
        const res = await fetch(`/api/plates/${plateId}`, { method: 'DELETE' });
        if (res.ok) {
          allPlates = allPlates.filter(p => p._id !== plateId);
          renderPlates(applyFiltersToData(allPlates));
        } else {
          const err = await res.json();
          alert(`Failed to delete: ${err.detail || res.status}`);
        }
      } catch (e) {
        alert('Network error deleting plate');
      }
    });
  });
}

function applyPlateFilters() {
  activeSearch = document.getElementById('plate-search').value.trim();
  activeDate = document.getElementById('plate-filter-date').value;
  console.log('FILTER RUN:', { activeSearch, activeDate, totalPlates: allPlates.length });
  renderPlates(applyFiltersToData(allPlates));
}

document.addEventListener('DOMContentLoaded', loadPlates);
setInterval(loadPlates, 5000);
