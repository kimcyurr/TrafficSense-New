
// /* ═══════════════════════════════
//    VIOLATIONS — table render & fetch
// ═══════════════════════════════ */
// let deletedViolations = [];
// let currentViolations = [];
// let activeViolationId = null;
// let selectedViolationIds = new Set();

// function updateViolationBadge(rows) {
//     const badge = document.getElementById('violations-badge');

//     if (!badge) return;

//     // Count unread violations, regardless of review status.
//     const unreadCount = rows.filter(r =>
//         r.is_read !== true
//     ).length;

//     badge.textContent = unreadCount;

//     badge.style.display = unreadCount > 0
//         ? 'inline-flex'
//         : 'none';
// }
// async function fetchDeletedViolations() {
//     const tbody = document.getElementById('deleted-viol-tbody');
//     if (!tbody) return;

//     tbody.innerHTML = `
//         <tr>
//             <td colspan="10" class="empty-row">Loading...</td>
//         </tr>
//     `;

//     try {
//         const response = await fetch('/api/deleted-violations');

//         const rows = response.ok ? await response.json() : [];

//         if (!response.ok) {
//             throw new Error(rows.error || 'Failed to load deleted violations.');
//         }

//         deletedViolations = rows;

//         if (!rows.length) {
//             tbody.innerHTML = `
//                 <tr>
//                     <td colspan="10" class="empty-row">
//                         No deleted violations found.
//                     </td>
//                 </tr>
//             `;
//             return;
//         }

//         tbody.innerHTML = rows.map(r => `
//             <tr>
//                 <td class="mono">${r.date ?? '—'}</td>
//                 <td class="mono">${r.time ?? '—'}</td>
//                 <td class="mono">${r.plate ? r.plate.toUpperCase() : '—'}</td>
//                 <td>${r.location ?? '—'}</td>
//                 <td>${typeBadge(r.type)}</td>
//                 <td>${reviewBadge(r.review_status)}</td>
//                 <td>${r.deleted_at ?? '—'}</td>
//                 <td>${r.deleted_by ?? '—'}</td>

//                 <td>
//                     <button class="evidence-btn"
//                         onclick="viewDeletedEvidence('${r.id}')">
//                         👁 View
//                     </button>
//                 </td>

//                 <td>
//                     ${CURRENT_USER.role === 'admin' ? `
//     <button class="act-btn restore"
//       title="Restore Violation"
//       onclick="restoreViolation('${r.id}')">↩</button>
//   ` : '—'}
//                 </td>
//             </tr>
//         `).join('');

//     } catch (error) {
//         console.error(error);

//         tbody.innerHTML = `
//             <tr>
//                 <td colspan="10" class="empty-row">
//                     Failed to load deleted violations.
//                 </td>
//             </tr>
//         `;
//     }
// }
// // Real-time Deleted Violations updates
// window.addEventListener("trafficSenseUpdate", (event) => {
//     const data = event.detail;

//     console.log("Deleted Violations page received:", data);

//     if (data.event === "violation_deleted") {
//         console.log("Refreshing deleted violations...");
//         fetchDeletedViolations();
//     }
// });

// // RESTORE DELETED VIOLATION
// async function restoreViolation(violationId) {

//     if (!confirm('Are you sure you want to restore this violation?')) {
//         return;
//     }

//     try {
//         const response = await fetch(
//             `/api/deleted-violations/${encodeURIComponent(violationId)}/restore`,
//             {
//                 method: 'POST'
//             }
//         );

//         const data = await response.json();

//         if (!response.ok) {
//             throw new Error(data.error || 'Failed to restore violation.');
//         }

//         alert(data.message);

//         fetchDeletedViolations();
//         fetchRecentViolations();
//         applyFilters();

//     } catch (error) {
//         alert(error.message);
//     }
// }


// // VIEW DELETED VIOLATION EVIDENCE
// function viewDeletedEvidence(violationId) {
//     const record = deletedViolations.find(
//         r => String(r.id) === String(violationId)
//     );

//     if (!record) return;

//     // Add temporarily to the existing modal cache
//     currentViolations.push(record);

//     openViolationModal(violationId);
// }

// function typeBadge(type) {
//   if (!type) return '<span class="badge badge-plate">Unknown</span>';
//   const t = type.toLowerCase();
//   if (t.includes('helmet'))      return '<span class="badge badge-helmet"> No Helmet</span>';
//   if (t.includes('speed'))       return '<span class="badge badge-speed"> Overspeeding</span>';
//   if (t.includes('plate'))       return '<span class="badge badge-plate"> No Plate</span>';
//   return `<span class="badge badge-plate">${type}</span>`;
// }

// function reviewBadge(status) {
//   const s = (status || 'Pending').toLowerCase();
//   if (s === 'confirmed') return '<span class="badge badge-review-confirmed">Confirmed</span>';
//   if (s === 'dismissed') return '<span class="badge badge-review-dismissed">Dismissed</span>';
//   return '<span class="badge badge-review-pending">Pending</span>';
// }

// function confidencePill(conf) {
//   if (conf === undefined || conf === null) return '<span class="conf-pill">—</span>';
//   const pct = Number(conf);
//   const cls = pct >= 85 ? 'conf-high' : pct >= 70 ? 'conf-mid' : 'conf-low';
//   return `<span class="conf-pill ${cls}">${pct.toFixed(1)}%</span>`;
// }


// function renderViolationRow(r, idx, showActions = true) {
//   const isPending =
//     (r.review_status || 'Pending').toLowerCase() === 'pending';



// const actions = showActions
//   ? `
//     <div class="action-btns">
//       ${
//         isPending
//           ? `
//             <button class="act-btn confirm"
//               title="Confirm"
//               onclick="event.stopPropagation(); reviewViolation('${r.id}', 'Confirmed')">
//               ✓ Confirm
//             </button>

//             <button class="act-btn dismiss"
//               title="Dismiss"
//               onclick="event.stopPropagation(); reviewViolation('${r.id}', 'Dismissed')">
//               ✕ Dismiss
//             </button>
//           `
//           : '<span class="reviewed-label">Already Reviewed</span>'
//       }

//       ${window.CURRENT_USER?.role === 'admin' ? `
//         <button class="act-btn delete"
//           title="Move to Deleted Violations"
//           aria-label="Delete violation"
//           onclick="event.stopPropagation(); deleteViolation('${r.id}')">
//           🗑
//         </button>
//       ` : ''}
//     </div>`
//   : '';



//   return `
//     <tr class="clickable-row" onclick="openViolationModal('${r.id}')">
//       <td class="mono">${r.date ?? '—'}</td>
//       <td class="mono">${r.time ?? '—'}</td>
//       <td class="mono">${r.plate ? r.plate.toUpperCase() : '—'}</td>
//       <td>${r.location ?? r.place ?? '—'}</td>
//       <td>${typeBadge(r.type)}</td>
//       <td>${confidencePill(r.confidence)}</td>
//       <td>${reviewBadge(r.review_status)}</td>
//       <td>${r.reviewed_by ?? '—'}</td>
//       <td>
//         <button class="evidence-btn"
//           onclick="event.stopPropagation(); openViolationModal('${r.id}')">
//           👁 View Evidence
//         </button>
//       </td>
//       ${showActions ? `<td>${actions}</td>` : ''}
//     </tr>`;
// }


// // DASHBOARD — recent 5
// async function fetchRecentViolations() {
//   const tbody = document.getElementById('viol-tbody');
//   if (!tbody) return;

//   try {
//     const res  = await fetch('/api/violations');
//     const rows = res.ok ? await res.json() : [];
//     currentViolations = rows; // cache for modal
//     updateViolationBadge(rows);
//     if (!rows.length) {
//       tbody.innerHTML = '<tr><td colspan="10" class="empty-row">No violations recorded yet</td></tr>';
//       return;
//     }

//     tbody.innerHTML = rows.slice(0, 5).map((r, i) => renderViolationRow(r, i)).join('');

//     // Update alerts badge
//     // const badge = document.getElementById('alert-badge');
//     // if (badge) badge.textContent = rows.length;

//     // Update alerts page
//     renderAlerts(rows);

//   } catch {
//     tbody.innerHTML = '<tr><td colspan="10" class="empty-row">Failed to load violations</td></tr>';
//   }
// }

// // VIOLATIONS PAGE — all with filter
// async function fetchAllViolations(typeFilter = '', dateFilter = '') {
//   const tbody = document.getElementById('all-viol-tbody');
//   if (!tbody) return;

//   tbody.innerHTML = '<tr><td colspan="10" class="empty-row">Loading...</td></tr>';

//   try {
//     const res  = await fetch('/api/violations');
//     let rows   = res.ok ? await res.json() : [];

//     if (typeFilter) rows = rows.filter(r => r.type === typeFilter);
//     if (dateFilter) rows = rows.filter(r => r.date === dateFilter);

//     currentViolations = rows; // cache for modal lookup — keep in sync with filtered set

//     if (!rows.length) {
//       tbody.innerHTML = '<tr><td colspan="10" class="empty-row">No violations found</td></tr>';
//       return;
//     }

//     tbody.innerHTML = rows.map((r, i) => renderViolationRow(r, i, true)).join('');

//   } catch {
//     tbody.innerHTML = '<tr><td colspan="10" class="empty-row">Failed to load</td></tr>';
//   }
// }

// function applyFilters() {
//   const type = document.getElementById('filter-type')?.value || '';
//   const date = document.getElementById('filter-date')?.value || '';
//   fetchAllViolations(type, date);
// }

// // ALERTS PAGE
// function renderAlerts(rows) {
//   const list = document.getElementById('alerts-list');
//   if (!list) return;

//   if (!rows.length) {
//     list.innerHTML = '<div style="color:var(--text-muted);padding:2rem;text-align:center">No alerts</div>';
//     return;
//   }

//   list.innerHTML = rows.slice(0, 10).map(r => {
//     const isHelmet = r.type?.toLowerCase().includes('helmet');
//     return `
//       <div class="alert-item ${isHelmet ? '' : 'speed'}">
//         <div class="alert-icon">
//           ${isHelmet
//             ? '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" width="20"><path d="M12 2a9 9 0 0 1 9 9v2H3v-2a9 9 0 0 1 9-9z"/></svg>'
//             : '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" width="20"><path d="M12 2a10 10 0 1 0 10 10"/><path d="M12 6v6l4 2"/></svg>'
//           }
//         </div>
//         <div class="alert-body">
//           <div class="alert-title">${r.type ?? 'Unknown Violation'}</div>
//           <div class="alert-sub">${r.plate ? r.plate.toUpperCase() : '—'} · ${r.location ?? r.place ?? '—'}</div>
//         </div>
//         <div class="alert-time">${r.time ?? '—'}</div>
//       </div>`;
//   }).join('');
// }

// // MODAL — image, time, place, plate, confidence, review detail view
// async function openViolationModal(violationId) {
//     const r = currentViolations.find(v => String(v.id) === String(violationId));
//     if (!r) {
//         console.error("Violation not found:", violationId);
//         return;
//     }

//     activeViolationId = r.id;

//     document.getElementById('modal-image').src = r.image_url || '';
//     document.getElementById('modal-id').textContent =
//         r.id ? `#${String(r.id).slice(-6).toUpperCase()}` : '—';

//     document.getElementById('modal-type').innerHTML = typeBadge(r.type);

//     document.getElementById('modal-time').textContent =
//         `${r.date ?? '—'} ${r.time ?? '—'}`;

//     document.getElementById('modal-place').textContent =
//         r.address ?? r.location ?? r.place ??
//         (r.lat && r.lng ? `${r.lat.toFixed(5)}, ${r.lng.toFixed(5)}` : '—');

//     document.getElementById('modal-vehicle').textContent =
//         r.plate ? r.plate.toUpperCase() : '—';

//     const confEl = document.getElementById('modal-confidence');
//     if (confEl) {
//         confEl.textContent =
//             r.confidence !== undefined && r.confidence !== null
//                 ? `${Number(r.confidence).toFixed(1)}%`
//                 : '—';
//     }

//     const reviewEl = document.getElementById('modal-review');
//     if (reviewEl) {
//         reviewEl.innerHTML = reviewBadge(r.review_status);
//     }

//     // Plate correction fields
//     const originalPlate = document.getElementById('modal-original-plate');
//     const correctedPlate = document.getElementById('modal-corrected-plate');
//     const correctionReason = document.getElementById('modal-correction-reason');
//     const correctionButton = document.getElementById('save-plate-correction');
//     const correctionMessage = document.getElementById('plate-correction-message');

//     if (originalPlate) {
//         originalPlate.value = r.ocr_plate || r.plate || '';
//     }

//     if (correctedPlate) {
//         correctedPlate.value = r.plate || '';
//         correctedPlate.disabled = r.plate_corrected === true;
//     }

//     if (correctionReason) {
//         correctionReason.value = r.plate_correction_reason || '';
//         correctionReason.disabled = r.plate_corrected === true;
//     }

//     if (correctionButton) {
//         correctionButton.disabled = r.plate_corrected === true;
//         correctionButton.textContent =
//             r.plate_corrected === true ? 'Plate Already Corrected' : 'Save Plate Correction';
//     }

//     if (correctionMessage) {
//         correctionMessage.textContent =
//             r.plate_corrected === true
//                 ? `Corrected by ${r.plate_corrected_by || 'staff'}`
//                 : '';
//     }

//     document.getElementById('violation-modal').style.display = 'flex';

// // Mark violation as read in MongoDB.
// if (r.is_read !== true) {

//     try {

//         const response = await fetch(
//             `/api/violations/${encodeURIComponent(violationId)}/read`,
//             {
//                 method: 'POST',
//                 credentials: 'include'
//             }
//         );

//         if (!response.ok) {
//             throw new Error('Failed to mark violation as read.');
//         }

//         // Update local record.
//         r.is_read = true;

//         // Refresh the sidebar badge using database records.
//         await fetchRecentViolations();

//     } catch (error) {
//         console.error('Mark as read error:', error);
//     }
// }
// }

// async function savePlateCorrection() {
//     if (!activeViolationId) {
//         alert('No violation selected.');
//         return;
//     }

//     const correctedPlate = document
//         .getElementById('modal-corrected-plate')
//         .value.trim();

//     const reason = document
//         .getElementById('modal-correction-reason')
//         .value.trim();

//     const message = document.getElementById('plate-correction-message');
//     const button = document.getElementById('save-plate-correction');

//     if (!correctedPlate) {
//         message.textContent = 'Please enter the correct plate number.';
//         return;
//     }

//     if (!reason) {
//         message.textContent = 'Please provide a reason for the correction.';
//         return;
//     }

//     const formData = new FormData();
//     formData.append('corrected_plate', correctedPlate);
//     formData.append('reason', reason);

//     button.disabled = true;
//     button.textContent = 'Saving...';
//     message.textContent = '';

//     try {
//         const response = await fetch(
//             `/api/violations/${encodeURIComponent(activeViolationId)}/correct-plate`,
//             {
//                 method: 'POST',
//                 body: formData
//             }
//         );

//         const data = await response.json();

//         if (!response.ok) {
//             throw new Error(data.error || 'Failed to correct plate number.');
//         }

//         // Update the local violation record
//         const r = currentViolations.find(
//             v => String(v.id) === String(activeViolationId)
//         );

//         if (r) {
//             r.plate = data.corrected_plate;
//             r.plate_corrected = true;
//             r.plate_correction_reason = reason;
//             r.plate_corrected_by = data.corrected_by;
//         }

//         document.getElementById('modal-vehicle').textContent =
//             data.corrected_plate;

//         document.getElementById('modal-corrected-plate').disabled = true;
//         document.getElementById('modal-correction-reason').disabled = true;

//         button.textContent = 'Plate Already Corrected';
//         message.textContent = 'Plate number corrected successfully.';

//         // Refresh the dashboard and violations list
//         fetchRecentViolations();

//     } catch (error) {
//         message.textContent = error.message;
//         button.disabled = false;
//         button.textContent = 'Save Plate Correction';
//     }
// }

// function closeViolationModal(e) {
//   if (e && e.target.id !== 'violation-modal') return;
//   document.getElementById('violation-modal').style.display = 'none';
// }


// async function reviewViolation(violationId, status) {
//   const action = status === 'Confirmed' ? 'confirm' : 'dismiss';

//   if (!confirm(`Are you sure you want to ${action} this violation?`)) {
//     return;
//   }

//   const formData = new FormData();
//   formData.append('review_status', status);

//   try {
//     const response = await fetch(
//       `/api/violations/${encodeURIComponent(violationId)}/review`,
//       {
//         method: 'POST',
//         body: formData
//       }
//     );

//     const data = await response.json();

//     if (!response.ok) {
//       throw new Error(data.error || 'Unable to review violation.');
//     }

//     alert(data.message);

//     // Refresh the violations table and dashboard
//     applyFilters();
//     fetchRecentViolations();

//   } catch (error) {
//     alert(error.message);
//   }
// }


// async function deleteViolation(violationId) {
//   if (!confirm(
//     'Are you sure you want to delete this violation?\n\nIt will be moved to Deleted Violations and remain included in reports.'
//   )) {
//     return;
//   }

//   try {
//     const response = await fetch(
//       `/api/violations/${encodeURIComponent(violationId)}`,
//       {
//         method: 'DELETE'
//       }
//     );

//     const data = await response.json();

//     if (!response.ok) {
//       throw new Error(data.error || 'Failed to delete violation.');
//     }

//     alert(data.message);

//     // Close modal if the deleted record is currently open
//     if (String(activeViolationId) === String(violationId)) {
//       document.getElementById('violation-modal').style.display = 'none';
//       activeViolationId = null;
//     }

//     // Refresh active violations and dashboard
//     applyFilters();
//     fetchRecentViolations();

//   } catch (error) {
//     alert(error.message);
//   }
// }


// // Auto-refresh violations every 5s
// setInterval(fetchRecentViolations, 5000);

// fetchRecentViolations();
// fetchAllViolations();

// window.addEventListener("trafficSenseUpdate", async (event) => {
//     const data = event.detail;

//     if (data.event === "new_violation") {
//         console.log("New violation detected:", data.violation_id);

//         await fetchRecentViolations();

//         const type = document.getElementById("filter-type")?.value || "";
//         const date = document.getElementById("filter-date")?.value || "";

//         await fetchAllViolations(type, date);
//     }
// });
// // Automatically load Deleted Violations when the page opens
// document.addEventListener("DOMContentLoaded", () => {
//     const deletedNav = document.querySelector(
//         '[data-page="deleted-violations"]'
//     );

//     if (deletedNav) {
//         deletedNav.addEventListener("click", () => {
//             fetchDeletedViolations();
//         });
//     }
// });
// document
//     .getElementById('save-plate-correction')
//     ?.addEventListener('click', savePlateCorrection);


let deletedViolations = [];
let currentViolations = [];
let activeViolationId = null;
let selectedViolationIds = new Set();

// =====================================================
// USER / ROLE HELPERS
// =====================================================

function getCurrentUser() {
    return window.CURRENT_USER ||
        (typeof CURRENT_USER !== 'undefined' ? CURRENT_USER : {});
}

function isAdmin() {
    return getCurrentUser()?.role === 'admin';
}

// =====================================================
// VIOLATION BADGE — UNREAD COUNT
// =====================================================

function updateViolationBadge(rows) {
    const badge = document.getElementById('violations-badge');

    if (!badge) return;

    const unreadCount = rows.filter(r => r.is_read !== true).length;

    badge.textContent = unreadCount;
    badge.style.display = unreadCount > 0 ? 'inline-flex' : 'none';
}

// =====================================================
// BULK DELETE CONTROLS
// =====================================================

function initializeBulkDeleteControls() {
    const filterRow = document.querySelector(
        '#page-violations .filter-row'
    );

    const table = document.querySelector(
        '#page-violations .viol-table'
    );

    // Create Delete Selected button
    if (filterRow && !document.getElementById('bulk-delete-btn')) {
        const button = document.createElement('button');

        button.id = 'bulk-delete-btn';
        button.type = 'button';
        button.className = 'bulk-delete-btn';
        button.style.display = 'none';
        button.style.alignItems = 'center';
        button.style.gap = '6px';

        button.innerHTML = `
            🗑 Delete Selected
            (<span id="selected-count">0</span>)
        `;

        button.addEventListener('click', deleteSelectedViolations);

        filterRow.appendChild(button);
    }

    // Create Select All checkbox in the table header
    const headerRow = table?.querySelector('thead tr');

    if (headerRow && !document.getElementById('select-all-violations')) {
        const headerCell = document.createElement('th');

        const checkbox = document.createElement('input');

        checkbox.type = 'checkbox';
        checkbox.id = 'select-all-violations';
        checkbox.title = 'Select all violations';
        checkbox.style.width = '17px';
        checkbox.style.height = '17px';
        checkbox.style.cursor = 'pointer';

        checkbox.addEventListener('change', function () {
            toggleSelectAllViolations(this.checked);
        });

        headerCell.appendChild(checkbox);
        headerRow.prepend(headerCell);
    }

    // Checkbox styling
    if (!document.getElementById('bulk-delete-styles')) {
        const style = document.createElement('style');

        style.id = 'bulk-delete-styles';

        style.textContent = `
            .violation-select,
            #select-all-violations {
                width: 17px;
                height: 17px;
                cursor: pointer;
                accent-color: #ef4444;
            }

            #bulk-delete-btn:disabled {
                opacity: 0.6;
                cursor: not-allowed;
            }
        `;

        document.head.appendChild(style);
    }
}

// =====================================================
// SELECTION FUNCTIONS
// =====================================================

function toggleViolationSelection(violationId, checked) {
    const id = String(violationId);

    if (checked) {
        selectedViolationIds.add(id);
    } else {
        selectedViolationIds.delete(id);
    }

    updateBulkDeleteButton();
}

function toggleSelectAllViolations(checked) {
    const checkboxes = document.querySelectorAll(
        '#all-viol-tbody .violation-select'
    );

    checkboxes.forEach(checkbox => {
        checkbox.checked = checked;

        const id = String(checkbox.value);

        if (checked) {
            selectedViolationIds.add(id);
        } else {
            selectedViolationIds.delete(id);
        }
    });

    updateBulkDeleteButton();
}

function updateBulkDeleteButton() {
    const button = document.getElementById('bulk-delete-btn');
    const count = document.getElementById('selected-count');
    const selectAll = document.getElementById('select-all-violations');

    const total = selectedViolationIds.size;

    if (count) {
        count.textContent = total;
    }

    if (button) {
        button.style.display =
            total > 0 && isAdmin() ? 'inline-flex' : 'none';
    }

    if (selectAll) {
        const checkboxes = Array.from(
            document.querySelectorAll(
                '#all-viol-tbody .violation-select'
            )
        );

        const checkedCount = checkboxes.filter(
            checkbox => checkbox.checked
        ).length;

        selectAll.checked =
            checkboxes.length > 0 &&
            checkedCount === checkboxes.length;

        selectAll.indeterminate =
            checkedCount > 0 &&
            checkedCount < checkboxes.length;
    }
}

// =====================================================
// BULK DELETE SELECTED VIOLATIONS
// =====================================================

async function deleteSelectedViolations() {
    if (!isAdmin()) {
        alert('Admin access required.');
        return;
    }

    const ids = Array.from(selectedViolationIds);

    if (!ids.length) {
        alert('Please select at least one violation.');
        return;
    }

    const confirmed = confirm(
        `Are you sure you want to delete ${ids.length} selected violation(s)?\n\n` +
        'The selected violations will be moved to Deleted Violations.'
    );

    if (!confirmed) return;

    const button = document.getElementById('bulk-delete-btn');

    if (button) {
        button.disabled = true;
        button.textContent = 'Deleting...';
    }

    let successCount = 0;
    let failedCount = 0;

    const failedIds = [];

    try {
        for (const id of ids) {
            try {
                const response = await fetch(
                    `/api/violations/${encodeURIComponent(id)}`,
                    {
                        method: 'DELETE',
                        credentials: 'include'
                    }
                );

                let data = {};

                try {
                    data = await response.json();
                } catch {
                    data = {};
                }

                if (!response.ok) {
                    throw new Error(
                        data.error || 'Failed to delete violation.'
                    );
                }

                successCount++;

                selectedViolationIds.delete(String(id));

                // Close modal if the deleted record is currently open
                if (String(activeViolationId) === String(id)) {
                    const modal = document.getElementById(
                        'violation-modal'
                    );

                    if (modal) modal.style.display = 'none';

                    activeViolationId = null;
                }

            } catch (error) {
                console.error(`Failed to delete violation ${id}:`, error);

                failedCount++;
                failedIds.push(String(id));
            }
        }

        alert(
            `Bulk deletion completed.\n\n` +
            `Successfully deleted: ${successCount}\n` +
            `Failed: ${failedCount}`
        );

        // Refresh the tables
        await fetchRecentViolations();

        const type = document.getElementById('filter-type')?.value || '';
        const date = document.getElementById('filter-date')?.value || '';

        await fetchAllViolations(type, date);

        await fetchDeletedViolations();

    } finally {
        if (button) {
    button.disabled = false;
    button.innerHTML = `
        🗑 Delete Selected
        (<span id="selected-count">0</span>)
    `;
}

        updateBulkDeleteButton();
    }
}

// =====================================================
// DELETED VIOLATIONS
// =====================================================

async function fetchDeletedViolations() {
    const tbody = document.getElementById('deleted-viol-tbody');

    if (!tbody) return;

    tbody.innerHTML = `
        <tr>
            <td colspan="10" class="empty-row">Loading...</td>
        </tr>
    `;

    try {
        const response = await fetch('/api/deleted-violations', {
            credentials: 'include'
        });

        const rows = response.ok ? await response.json() : [];

        if (!response.ok) {
            throw new Error(
                rows.error || 'Failed to load deleted violations.'
            );
        }

        deletedViolations = rows;

        if (!rows.length) {
            tbody.innerHTML = `
                <tr>
                    <td colspan="10" class="empty-row">
                        No deleted violations found.
                    </td>
                </tr>
            `;
            return;
        }

        tbody.innerHTML = rows.map(r => `
            <tr>
                <td class="mono">${r.date ?? '—'}</td>
                <td class="mono">${r.time ?? '—'}</td>
                <td class="mono">
                    ${r.plate ? r.plate.toUpperCase() : '—'}
                </td>
                <td>${r.location ?? '—'}</td>
                <td>${typeBadge(r.type)}</td>
                <td>${reviewBadge(r.review_status)}</td>
                <td>${r.deleted_at ?? '—'}</td>
                <td>${r.deleted_by ?? '—'}</td>

                <td>
                    <button class="evidence-btn"
                        onclick="viewDeletedEvidence('${r.id}')">
                        👁 View
                    </button>
                </td>

                <td>
                    ${isAdmin() ? `
                        <button class="act-btn restore"
                            title="Restore Violation"
                            onclick="restoreViolation('${r.id}')">
                            ↩
                        </button>
                    ` : '—'}
                </td>
            </tr>
        `).join('');

    } catch (error) {
        console.error(error);

        tbody.innerHTML = `
            <tr>
                <td colspan="10" class="empty-row">
                    Failed to load deleted violations.
                </td>
            </tr>
        `;
    }
}

// Real-time Deleted Violations updates
window.addEventListener('trafficSenseUpdate', event => {
    const data = event.detail;

    if (data.event === 'violation_deleted') {
        fetchDeletedViolations();
    }
});

// =====================================================
// RESTORE DELETED VIOLATION
// =====================================================

async function restoreViolation(violationId) {
    if (!confirm('Are you sure you want to restore this violation?')) {
        return;
    }

    try {
        const response = await fetch(
            `/api/deleted-violations/${encodeURIComponent(violationId)}/restore`,
            {
                method: 'POST',
                credentials: 'include'
            }
        );

        const data = await response.json();

        if (!response.ok) {
            throw new Error(
                data.error || 'Failed to restore violation.'
            );
        }

        alert(data.message);

        await fetchDeletedViolations();
        await fetchRecentViolations();
        await applyFilters();

    } catch (error) {
        alert(error.message);
    }
}

// =====================================================
// VIEW DELETED VIOLATION EVIDENCE
// =====================================================

function viewDeletedEvidence(violationId) {
    const record = deletedViolations.find(
        r => String(r.id) === String(violationId)
    );

    if (!record) return;

    currentViolations.push(record);

    openViolationModal(violationId);
}

// =====================================================
// BADGES AND CONFIDENCE
// =====================================================

function typeBadge(type) {
    if (!type) {
        return '<span class="badge badge-plate">Unknown</span>';
    }

    const t = type.toLowerCase();

    if (t.includes('helmet')) {
        return '<span class="badge badge-helmet">No Helmet</span>';
    }

    if (t.includes('speed')) {
        return '<span class="badge badge-speed">Overspeeding</span>';
    }

    if (t.includes('plate')) {
        return '<span class="badge badge-plate">No Plate</span>';
    }

    return `<span class="badge badge-plate">${type}</span>`;
}

function reviewBadge(status) {
    const s = (status || 'Pending').toLowerCase();

    if (s === 'confirmed') {
        return '<span class="badge badge-review-confirmed">Confirmed</span>';
    }

    if (s === 'dismissed') {
        return '<span class="badge badge-review-dismissed">Dismissed</span>';
    }

    return '<span class="badge badge-review-pending">Pending</span>';
}

function confidencePill(conf) {
    if (conf === undefined || conf === null) {
        return '<span class="conf-pill">—</span>';
    }

    const pct = Number(conf);

    const cls = pct >= 85
        ? 'conf-high'
        : pct >= 70
            ? 'conf-mid'
            : 'conf-low';

    return `<span class="conf-pill ${cls}">${pct.toFixed(1)}%</span>`;
}

// =====================================================
// RENDER VIOLATION ROW
// =====================================================

function renderViolationRow(
    r,
    idx,
    showActions = true,
    selectable = false
) {
    const isPending =
        (r.review_status || 'Pending').toLowerCase() === 'pending';

    // Checkbox appears only on the All Violations page for admins
    const checkboxCell = selectable && isAdmin()
        ? `
            <td onclick="event.stopPropagation()">
                <input
                    type="checkbox"
                    class="violation-select"
                    value="${r.id}"
                    ${selectedViolationIds.has(String(r.id)) ? 'checked' : ''}
                    onchange="toggleViolationSelection('${r.id}', this.checked)"
                    aria-label="Select violation"
                >
            </td>
        `
        : '';

    const actions = showActions
        ? `
            <div class="action-btns">
                ${
                    isPending
                        ? `
                            <button class="act-btn confirm"
                                title="Confirm"
                                onclick="event.stopPropagation(); reviewViolation('${r.id}', 'Confirmed')">
                                ✓ Confirm
                            </button>

                            <button class="act-btn dismiss"
                                title="Dismiss"
                                onclick="event.stopPropagation(); reviewViolation('${r.id}', 'Dismissed')">
                                ✕ Dismiss
                            </button>
                        `
                        : '<span class="reviewed-label">Already Reviewed</span>'
                }

                ${
                    isAdmin() && !selectable
                        ? `
                            <button class="act-btn delete"
                                title="Move to Deleted Violations"
                                aria-label="Delete violation"
                                onclick="event.stopPropagation(); deleteViolation('${r.id}')">
                                🗑
                            </button>
                        `
                        : ''
                }
            </div>
        `
        : '';

    return `
        <tr class="clickable-row"
            onclick="openViolationModal('${r.id}')">

            ${checkboxCell}

            <td class="mono">${r.date ?? '—'}</td>

            <td class="mono">${r.time ?? '—'}</td>

            <td class="mono">
                ${r.plate ? r.plate.toUpperCase() : '—'}
            </td>

            <td>${r.location ?? r.place ?? '—'}</td>

            <td>${typeBadge(r.type)}</td>

            <td>${confidencePill(r.confidence)}</td>

            <td>${reviewBadge(r.review_status)}</td>

            <td>${r.reviewed_by ?? '—'}</td>

            <td>
                <button class="evidence-btn"
                    onclick="event.stopPropagation(); openViolationModal('${r.id}')">
                    👁 View Evidence
                </button>
            </td>

            ${showActions ? `<td>${actions}</td>` : ''}
        </tr>
    `;
}

// =====================================================
// DASHBOARD — RECENT 5 VIOLATIONS
// =====================================================

async function fetchRecentViolations() {
    const tbody = document.getElementById('viol-tbody');

    if (!tbody) return;

    try {
        const res = await fetch('/api/violations', {
            credentials: 'include'
        });

        const rows = res.ok ? await res.json() : [];

        currentViolations = rows;

        updateViolationBadge(rows);

        if (!rows.length) {
            tbody.innerHTML = `
                <tr>
                    <td colspan="10" class="empty-row">
                        No violations recorded yet
                    </td>
                </tr>
            `;

            return;
        }

        tbody.innerHTML = rows
            .slice(0, 5)
            .map((r, i) => renderViolationRow(r, i))
            .join('');

        renderAlerts(rows);

    } catch (error) {
        console.error('Recent violations error:', error);

        tbody.innerHTML = `
            <tr>
                <td colspan="10" class="empty-row">
                    Failed to load violations
                </td>
            </tr>
        `;
    }
}

// =====================================================
// VIOLATIONS PAGE — ALL VIOLATIONS WITH FILTER
// =====================================================

async function fetchAllViolations(typeFilter = '', dateFilter = '') {
    const tbody = document.getElementById('all-viol-tbody');

    if (!tbody) return;

    initializeBulkDeleteControls();

    tbody.innerHTML = `
        <tr>
            <td colspan="11" class="empty-row">Loading...</td>
        </tr>
    `;

    try {
        const res = await fetch('/api/violations?limit=10000', {
  credentials: 'include'
});

        let rows = res.ok ? await res.json() : [];

        if (!res.ok) {
            throw new Error('Failed to load violations.');
        }

        if (typeFilter) {
            rows = rows.filter(r => r.type === typeFilter);
        }

        if (dateFilter) {
            rows = rows.filter(r => r.date === dateFilter);
        }

        currentViolations = rows;

        if (!rows.length) {
            tbody.innerHTML = `
                <tr>
                    <td colspan="11" class="empty-row">
                        No violations found
                    </td>
                </tr>
            `;

            updateBulkDeleteButton();
            return;
        }

        tbody.innerHTML = rows
            .map((r, i) => renderViolationRow(r, i, true, true))
            .join('');

        updateBulkDeleteButton();

    } catch (error) {
        console.error('All violations error:', error);

        tbody.innerHTML = `
            <tr>
                <td colspan="11" class="empty-row">
                    Failed to load violations
                </td>
            </tr>
        `;

        updateBulkDeleteButton();
    }
}

async function applyFilters() {
    const type = document.getElementById('filter-type')?.value || '';
    const date = document.getElementById('filter-date')?.value || '';

    await fetchAllViolations(type, date);
}

// =====================================================
// ALERTS PAGE
// =====================================================

function renderAlerts(rows) {
    const list = document.getElementById('alerts-list');

    if (!list) return;

    if (!rows.length) {
        list.innerHTML = `
            <div style="color:var(--text-muted);padding:2rem;text-align:center">
                No alerts
            </div>
        `;

        return;
    }

    list.innerHTML = rows.slice(0, 10).map(r => {
        const isHelmet = r.type?.toLowerCase().includes('helmet');

        return `
            <div class="alert-item ${isHelmet ? '' : 'speed'}">

                <div class="alert-icon">
                    ${
                        isHelmet
                            ? `
                                <svg viewBox="0 0 24 24" fill="none"
                                    stroke="currentColor" stroke-width="2" width="20">
                                    <path d="M12 2a9 9 0 0 1 9 9v2H3v-2a9 9 0 0 1 9-9z"/>
                                </svg>
                            `
                            : `
                                <svg viewBox="0 0 24 24" fill="none"
                                    stroke="currentColor" stroke-width="2" width="20">
                                    <path d="M12 2a10 10 0 1 0 10 10"/>
                                    <path d="M12 6v6l4 2"/>
                                </svg>
                            `
                    }
                </div>

                <div class="alert-body">
                    <div class="alert-title">
                        ${r.type ?? 'Unknown Violation'}
                    </div>

                    <div class="alert-sub">
                        ${r.plate ? r.plate.toUpperCase() : '—'}
                        · ${r.location ?? r.place ?? '—'}
                    </div>
                </div>

                <div class="alert-time">${r.time ?? '—'}</div>

            </div>
        `;
    }).join('');
}

// =====================================================
// VIOLATION DETAILS MODAL
// =====================================================

async function openViolationModal(violationId) {
    const r = currentViolations.find(
        v => String(v.id) === String(violationId)
    );

    if (!r) {
        console.error('Violation not found:', violationId);
        return;
    }

    activeViolationId = r.id;

    document.getElementById('modal-image').src =
        r.image_url || '';

    document.getElementById('modal-id').textContent =
        r.id ? `#${String(r.id).slice(-6).toUpperCase()}` : '—';

    document.getElementById('modal-type').innerHTML =
        typeBadge(r.type);

    document.getElementById('modal-time').textContent =
        `${r.date ?? '—'} ${r.time ?? '—'}`;

    document.getElementById('modal-place').textContent =
        r.address ??
        r.location ??
        r.place ??
        (r.lat && r.lng
            ? `${r.lat.toFixed(5)}, ${r.lng.toFixed(5)}`
            : '—');

    document.getElementById('modal-vehicle').textContent =
        r.plate ? r.plate.toUpperCase() : '—';

    const confEl = document.getElementById('modal-confidence');

    if (confEl) {
        confEl.textContent =
            r.confidence !== undefined && r.confidence !== null
                ? `${Number(r.confidence).toFixed(1)}%`
                : '—';
    }

    const reviewEl = document.getElementById('modal-review');

    if (reviewEl) {
        reviewEl.innerHTML = reviewBadge(r.review_status);
    }

    // Plate correction fields
    const originalPlate = document.getElementById('modal-original-plate');
    const correctedPlate = document.getElementById('modal-corrected-plate');
    const correctionReason = document.getElementById('modal-correction-reason');
    const correctionButton = document.getElementById('save-plate-correction');
    const correctionMessage = document.getElementById('plate-correction-message');

    if (originalPlate) {
        originalPlate.value = r.ocr_plate || r.plate || '';
    }

    if (correctedPlate) {
        correctedPlate.value = r.plate || '';
        correctedPlate.disabled = r.plate_corrected === true;
    }

    if (correctionReason) {
        correctionReason.value = r.plate_correction_reason || '';
        correctionReason.disabled = r.plate_corrected === true;
    }

    if (correctionButton) {
        correctionButton.disabled = r.plate_corrected === true;

        correctionButton.textContent =
            r.plate_corrected === true
                ? 'Plate Already Corrected'
                : 'Save Plate Correction';
    }

    if (correctionMessage) {
        correctionMessage.textContent =
            r.plate_corrected === true
                ? `Corrected by ${r.plate_corrected_by || 'staff'}`
                : '';
    }

    document.getElementById('violation-modal').style.display = 'flex';

    // Mark violation as read in MongoDB
    if (r.is_read !== true) {
        try {
            const response = await fetch(
                `/api/violations/${encodeURIComponent(violationId)}/read`,
                {
                    method: 'POST',
                    credentials: 'include'
                }
            );

            if (!response.ok) {
                throw new Error('Failed to mark violation as read.');
            }

            r.is_read = true;

            await fetchRecentViolations();

        } catch (error) {
            console.error('Mark as read error:', error);
        }
    }
}

// =====================================================
// SAVE PLATE CORRECTION
// =====================================================

async function savePlateCorrection() {
    if (!activeViolationId) {
        alert('No violation selected.');
        return;
    }

    const correctedPlate = document
        .getElementById('modal-corrected-plate')
        .value.trim();

    const reason = document
        .getElementById('modal-correction-reason')
        .value.trim();

    const message = document.getElementById(
        'plate-correction-message'
    );

    const button = document.getElementById(
        'save-plate-correction'
    );

    if (!correctedPlate) {
        message.textContent = 'Please enter the correct plate number.';
        return;
    }

    if (!reason) {
        message.textContent = 'Please provide a reason for the correction.';
        return;
    }

    const formData = new FormData();

    formData.append('corrected_plate', correctedPlate);
    formData.append('reason', reason);

    button.disabled = true;
    button.textContent = 'Saving...';
    message.textContent = '';

    try {
        const response = await fetch(
            `/api/violations/${encodeURIComponent(activeViolationId)}/correct-plate`,
            {
                method: 'POST',
                body: formData,
                credentials: 'include'
            }
        );

        const data = await response.json();

        if (!response.ok) {
            throw new Error(
                data.error || 'Failed to correct plate number.'
            );
        }

        const r = currentViolations.find(
            v => String(v.id) === String(activeViolationId)
        );

        if (r) {
            r.plate = data.corrected_plate;
            r.plate_corrected = true;
            r.plate_correction_reason = reason;
            r.plate_corrected_by = data.corrected_by;
        }

        document.getElementById('modal-vehicle').textContent =
            data.corrected_plate;

        document.getElementById('modal-corrected-plate').disabled = true;

        document.getElementById('modal-correction-reason').disabled = true;

        button.textContent = 'Plate Already Corrected';

        message.textContent = 'Plate number corrected successfully.';

        fetchRecentViolations();

    } catch (error) {
        message.textContent = error.message;

        button.disabled = false;
        button.textContent = 'Save Plate Correction';
    }
}

// =====================================================
// CLOSE MODAL
// =====================================================

function closeViolationModal(e) {
    if (e && e.target.id !== 'violation-modal') return;

    document.getElementById('violation-modal').style.display = 'none';
}

// =====================================================
// CONFIRM / DISMISS VIOLATION
// =====================================================

async function reviewViolation(violationId, status) {
    const action = status === 'Confirmed' ? 'confirm' : 'dismiss';

    if (!confirm(`Are you sure you want to ${action} this violation?`)) {
        return;
    }

    const formData = new FormData();

    formData.append('review_status', status);

    try {
        const response = await fetch(
            `/api/violations/${encodeURIComponent(violationId)}/review`,
            {
                method: 'POST',
                body: formData,
                credentials: 'include'
            }
        );

        const data = await response.json();

        if (!response.ok) {
            throw new Error(
                data.error || 'Unable to review violation.'
            );
        }

        alert(data.message);

        await applyFilters();
        await fetchRecentViolations();

    } catch (error) {
        alert(error.message);
    }
}

// =====================================================
// SINGLE DELETE — DASHBOARD ACTION
// =====================================================

async function deleteViolation(violationId) {
    if (!confirm(
        'Are you sure you want to delete this violation?\n\n' +
        'It will be moved to Deleted Violations.'
    )) {
        return;
    }

    try {
        const response = await fetch(
            `/api/violations/${encodeURIComponent(violationId)}`,
            {
                method: 'DELETE',
                credentials: 'include'
            }
        );

        const data = await response.json();

        if (!response.ok) {
            throw new Error(
                data.error || 'Failed to delete violation.'
            );
        }

        alert(data.message);

        if (String(activeViolationId) === String(violationId)) {
            document.getElementById('violation-modal').style.display = 'none';
            activeViolationId = null;
        }

        await applyFilters();
        await fetchRecentViolations();
        await fetchDeletedViolations();

    } catch (error) {
        alert(error.message);
    }
}

// =====================================================
// AUTOMATIC REFRESH
// =====================================================

setInterval(fetchRecentViolations, 5000);

fetchRecentViolations();
fetchAllViolations();

// =====================================================
// REAL-TIME VIOLATION UPDATES
// =====================================================

window.addEventListener('trafficSenseUpdate', async event => {
    const data = event.detail;

    if (data.event === 'new_violation') {
        console.log('New violation detected:', data.violation_id);

        await fetchRecentViolations();

        const type = document.getElementById('filter-type')?.value || '';
        const date = document.getElementById('filter-date')?.value || '';

        await fetchAllViolations(type, date);
    }
});

// =====================================================
// DELETED VIOLATIONS NAVIGATION
// =====================================================

document.addEventListener('DOMContentLoaded', () => {
    initializeBulkDeleteControls();

    const deletedNav = document.querySelector(
        '[data-page="deleted-violations"]'
    );

    if (deletedNav) {
        deletedNav.addEventListener('click', () => {
            fetchDeletedViolations();
        });
    }

    document
        .getElementById('save-plate-correction')
        ?.addEventListener('click', savePlateCorrection);
});
