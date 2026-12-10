
// document.addEventListener("DOMContentLoaded", () => {
//   const tbody = document.getElementById("registered-plates-tbody");
//   const searchInput = document.getElementById("registered-plate-search");
//   const statusFilter = document.getElementById("registered-plate-status");
//   const refreshButton = document.getElementById("registered-plate-refresh");
//   const message = document.getElementById("registered-plates-message");

//   if (!tbody) return;

//   const API = "/api/registered-plates";
//   let registrations = [];

//   function escapeHTML(value) {
//     return String(value ?? "").replace(/[&<>"']/g, char => ({
//       "&": "&amp;",
//       "<": "&lt;",
//       ">": "&gt;",
//       '"': "&quot;",
//       "'": "&#39;"
//     })[char]);
//   }

//   function showMessage(text, isError = false) {
//     message.textContent = text;
//     message.style.color = isError ? "#e05252" : "#2dd4a0";
//   }

//   function formatDate(value) {
//     if (!value) return "—";

//     const date = new Date(value);

//     return isNaN(date.getTime())
//       ? "—"
//       : date.toLocaleString();
//   }

//   async function loadRegistrations() {
//     tbody.innerHTML = `
//       <tr>
//         <td colspan="8" class="empty-row">Loading registrations...</td>
//       </tr>`;

//     try {
//       const status = statusFilter.value;

//       const response = await fetch(
//         `${API}?status=${encodeURIComponent(status)}`,
//         { credentials: "include" }
//       );

//       if (!response.ok) {
//         throw new Error(
//           response.status === 401
//             ? "Please log in as an administrator."
//             : response.status === 403
//               ? "You are not authorized to view registrations."
//               : "Failed to load registrations."
//         );
//       }

//       const data = await response.json();
//       registrations = data.registrations || [];

//       renderRegistrations();

//     } catch (error) {
//       tbody.innerHTML = `
//         <tr>
//           <td colspan="8" class="empty-row">
//             ${escapeHTML(error.message)}
//           </td>
//         </tr>`;
//     }
//   }

//   function renderRegistrations() {
//     const keyword = searchInput.value.trim().toLowerCase();

//     const filtered = registrations.filter(item => {
//       return (
//         (item.plate_number || "").toLowerCase().includes(keyword) ||
//         (item.driver_name || "").toLowerCase().includes(keyword) ||
//         (item.driver_username || "").toLowerCase().includes(keyword) ||
//         (item.driver_email || "").toLowerCase().includes(keyword)
//       );
//     });

//     if (!filtered.length) {
//       tbody.innerHTML = `
//         <tr>
//           <td colspan="8" class="empty-row">
//             No registered plates found.
//           </td>
//         </tr>`;
//       return;
//     }

//     tbody.innerHTML = filtered.map(item => {
//       const status = item.status || "Pending";
//       const statusClass =
//         status === "Verified" ? "verified" :
//         status === "Rejected" ? "rejected" : "pending";

//       const actions = status === "Pending"
//         ? `
//           <button class="apply-btn" data-action="approve"
//             data-id="${escapeHTML(item.id)}">Approve</button>
//           <button class="apply-btn" data-action="reject"
//             data-id="${escapeHTML(item.id)}">Reject</button>
//         `
//         : "—";

//       return `
//         <tr>
//           <td><strong>${escapeHTML(item.plate_number)}</strong></td>
//           <td>${escapeHTML(item.driver_name)}</td>
//           <td>${escapeHTML(item.driver_username)}</td>
//           <td>${escapeHTML(item.driver_email)}</td>
//           <td>${escapeHTML(formatDate(item.submitted_at))}</td>
//           <td>
//             <span class="registration-status ${statusClass}">
//               ${escapeHTML(status)}
//             </span>
//           </td>
//           <td>
//             <button class="apply-btn"
//               data-action="document"
//               data-id="${escapeHTML(item.id)}">
//               View OR/CR
//             </button>
//           </td>
//           <td>${actions}</td>
//         </tr>`;
//     }).join("");
//   }

//   async function approveRegistration(id) {
//     if (!confirm("Are you sure you want to approve this plate registration?")) {
//       return;
//     }

//     try {
//       const response = await fetch(
//         `${API}/${encodeURIComponent(id)}/approve`,
//         {
//           method: "POST",
//           credentials: "include"
//         }
//       );

//       const data = await response.json();

//       if (!response.ok) {
//         throw new Error(data.detail || "Approval failed.");
//       }

//       showMessage(data.message || "Registration approved.");
//       await loadRegistrations();

//     } catch (error) {
//       showMessage(error.message, true);
//     }
//   }

//   async function rejectRegistration(id) {
//     const reason = prompt("Enter the reason for rejecting this registration:");

//     if (reason === null) return;

//     if (!reason.trim()) {
//       showMessage("A rejection reason is required.", true);
//       return;
//     }

//     const formData = new FormData();
//     formData.append("reason", reason.trim());

//     try {
//       const response = await fetch(
//         `${API}/${encodeURIComponent(id)}/reject`,
//         {
//           method: "POST",
//           body: formData,
//           credentials: "include"
//         }
//       );

//       const data = await response.json();

//       if (!response.ok) {
//         throw new Error(data.detail || "Rejection failed.");
//       }

//       showMessage(data.message || "Registration rejected.");
//       await loadRegistrations();

//     } catch (error) {
//       showMessage(error.message, true);
//     }
//   }

//   tbody.addEventListener("click", event => {
//     const button = event.target.closest("button[data-action]");
//     if (!button) return;

//     const id = button.dataset.id;
//     const action = button.dataset.action;

//     if (action === "approve") {
//       approveRegistration(id);
//     } else if (action === "reject") {
//       rejectRegistration(id);
//     } else if (action === "document") {
//       window.open(
//         `${API}/${encodeURIComponent(id)}/document`,
//         "_blank",
//         "noopener"
//       );
//     }
//   });

//   searchInput.addEventListener("input", renderRegistrations);
//   statusFilter.addEventListener("change", loadRegistrations);
//   refreshButton.addEventListener("click", loadRegistrations);

//   // Load when the Registered Plates page is opened.
//   document.querySelectorAll(
//     '.nav-item[data-page="registered-plates"]'
//   ).forEach(link => {
//     link.addEventListener("click", loadRegistrations);
//   });

//   loadRegistrations();
// });



document.addEventListener("DOMContentLoaded", () => {
    const tbody = document.getElementById("registered-plates-tbody");
    const searchInput = document.getElementById("registered-plate-search");
    const statusFilter = document.getElementById("registered-plate-status");
    const refreshButton = document.getElementById("registered-plate-refresh");
    const message = document.getElementById("registered-plates-message");

    const detailsPanel = document.getElementById("registered-plate-details");
    const plateInfo = document.getElementById("registered-plate-info");
    const violationSummary = document.getElementById("registered-plate-violation-summary");
    const violationContainer = document.getElementById("registered-plate-violations");
    const closeDetailsButton = document.getElementById("close-plate-details");

    if (!tbody) return;

    const API = "/api/registered-plates";

    let registrations = [];
    let selectedRegistrationId = null;

    function escapeHTML(value) {
        return String(value ?? "").replace(/[&<>"']/g, char => ({
            "&": "&amp;",
            "<": "&lt;",
            ">": "&gt;",
            '"': "&quot;",
            "'": "&#39;"
        })[char]);
    }

    function showMessage(text, isError = false) {
        if (!message) return;

        message.textContent = text;
        message.style.color = isError ? "#e05252" : "#2dd4a0";
    }

    function formatDate(value) {
        if (!value) return "—";

        const date = new Date(value);

        return Number.isNaN(date.getTime())
            ? "—"
            : date.toLocaleString();
    }

    function statusClass(status) {
        if (status === "Verified" || status === "Confirmed") {
            return "verified";
        }

        if (status === "Rejected" || status === "Dismissed") {
            return "rejected";
        }

        return "pending";
    }

    function hideDetails() {
        selectedRegistrationId = null;

        if (detailsPanel) {
            detailsPanel.classList.add("hidden");
        }

        tbody.querySelectorAll("tr.selected-plate").forEach(row => {
            row.classList.remove("selected-plate");
        });
    }

    async function loadRegistrations() {
        tbody.innerHTML = `
            <tr>
                <td colspan="8" class="empty-row">
                    Loading registrations...
                </td>
            </tr>`;

        try {
            const status = statusFilter.value;

            const response = await fetch(
                `${API}?status=${encodeURIComponent(status)}`,
                { credentials: "include" }
            );

            if (!response.ok) {
                throw new Error(
                    response.status === 401
                        ? "Please log in as an administrator."
                        : response.status === 403
                            ? "You are not authorized to view registrations."
                            : "Failed to load registrations."
                );
            }

            const data = await response.json();

            registrations = data.registrations || [];

            renderRegistrations();

            // Refresh the currently selected registration's details.
            if (selectedRegistrationId) {
                const selected = registrations.find(
                    item => item.id === selectedRegistrationId
                );

                if (selected) {
                    await loadPlateDetails(selected, false);
                } else {
                    hideDetails();
                }
            }

        } catch (error) {
            tbody.innerHTML = `
                <tr>
                    <td colspan="8" class="empty-row">
                        ${escapeHTML(error.message)}
                    </td>
                </tr>`;

            hideDetails();
            showMessage(error.message, true);
        }
    }

    function renderRegistrations() {
        const keyword = searchInput.value.trim().toLowerCase();

        const filtered = registrations.filter(item => {
            return (
                (item.plate_number || "").toLowerCase().includes(keyword) ||
                (item.driver_name || "").toLowerCase().includes(keyword) ||
                (item.driver_username || "").toLowerCase().includes(keyword) ||
                (item.driver_email || "").toLowerCase().includes(keyword)
            );
        });

        if (!filtered.length) {
            tbody.innerHTML = `
                <tr>
                    <td colspan="8" class="empty-row">
                        No registered plates found.
                    </td>
                </tr>`;
            return;
        }

        tbody.innerHTML = filtered.map(item => {
            const status = item.status || "Pending";

            const actions = status === "Pending"
                ? `
                    <button class="apply-btn"
                        data-action="approve"
                        data-id="${escapeHTML(item.id)}">
                        Approve
                    </button>

                    <button class="apply-btn"
                        data-action="reject"
                        data-id="${escapeHTML(item.id)}">
                        Reject
                    </button>
                `
                : "—";

            const selectedClass =
                item.id === selectedRegistrationId ? "selected-plate" : "";

            return `
                <tr
                    class="${selectedClass}"
                    data-registration-id="${escapeHTML(item.id)}"
                    title="Click to view plate details and violation history"
                    style="cursor:pointer;"
                >
                    <td>
                        <strong>${escapeHTML(item.plate_number)}</strong>
                    </td>

                    <td>${escapeHTML(item.driver_name)}</td>

                    <td>${escapeHTML(item.driver_username)}</td>

                    <td>${escapeHTML(item.driver_email)}</td>

                    <td>${escapeHTML(formatDate(item.submitted_at))}</td>

                    <td>
                        <span class="registration-status ${statusClass(status)}">
                            ${escapeHTML(status)}
                        </span>
                    </td>

                    <td>
                        <button class="apply-btn"
                            data-action="document"
                            data-id="${escapeHTML(item.id)}">
                            View OR/CR
                        </button>
                    </td>

                    <td>${actions}</td>
                </tr>`;
        }).join("");
    }

    // Load violation history for the selected registration.
    async function loadPlateDetails(registration, scrollToDetails = true) {
        if (!detailsPanel || !plateInfo || !violationSummary || !violationContainer) {
            showMessage("Plate details HTML elements are missing.", true);
            return;
        }

        selectedRegistrationId = registration.id;

        renderRegistrations();

        detailsPanel.classList.remove("hidden");

        plateInfo.innerHTML = `
            <p>Loading driver information...</p>
        `;

        violationSummary.innerHTML = "";

        violationContainer.innerHTML = `
            <p class="empty-row">Loading violation history...</p>
        `;

        if (scrollToDetails) {
            detailsPanel.scrollIntoView({
                behavior: "smooth",
                block: "start"
            });
        }

        try {
            const response = await fetch(
                `${API}/${encodeURIComponent(registration.id)}/violations`,
                { credentials: "include" }
            );

            if (!response.ok) {
                const errorData = await response.json().catch(() => ({}));

                throw new Error(
                    errorData.detail || "Failed to load violation history."
                );
            }

            const data = await response.json();

            // Avoid displaying stale results if another row was selected.
            if (selectedRegistrationId !== registration.id) return;

            const driver = data.registration || registration;
            const violations = data.violations || [];

            renderPlateInformation(driver);
            renderViolationSummary(data);
            renderViolationHistory(violations);

        } catch (error) {
            if (selectedRegistrationId !== registration.id) return;

            violationContainer.innerHTML = `
                <p class="empty-row">
                    ${escapeHTML(error.message)}
                </p>
            `;

            showMessage(error.message, true);
        }
    }

    function renderPlateInformation(driver) {
        const status = driver.status || "Pending";

        plateInfo.innerHTML = `
            <div class="plate-details-grid">

                <div class="plate-detail-card">
                    <small>Plate Number</small>
                    <strong>${escapeHTML(driver.plate_number)}</strong>
                </div>

                <div class="plate-detail-card">
                    <small>Driver Name</small>
                    <strong>${escapeHTML(driver.driver_name)}</strong>
                </div>

                <div class="plate-detail-card">
                    <small>Username</small>
                    <strong>${escapeHTML(driver.driver_username)}</strong>
                </div>

                <div class="plate-detail-card">
                    <small>Email Address</small>
                    <strong>${escapeHTML(driver.driver_email)}</strong>
                </div>

                <div class="plate-detail-card">
                    <small>Registration Status</small>
                    <strong>
                        <span class="registration-status ${statusClass(status)}">
                            ${escapeHTML(status)}
                        </span>
                    </strong>
                </div>

                <div class="plate-detail-card">
                    <small>Date Submitted</small>
                    <strong>${escapeHTML(formatDate(driver.submitted_at))}</strong>
                </div>

                <div class="plate-detail-card">
                    <small>Reviewed By</small>
                    <strong>${escapeHTML(driver.reviewed_by || "Not reviewed")}</strong>
                </div>

                <div class="plate-detail-card">
                    <small>Reviewed At</small>
                    <strong>${escapeHTML(formatDate(driver.reviewed_at))}</strong>
                </div>

            </div>

            ${
                driver.rejection_reason
                    ? `<p style="color:#b42323;margin-top:12px;">
                        Rejection reason: ${escapeHTML(driver.rejection_reason)}
                       </p>`
                    : ""
            }
        `;
    }

    function renderViolationSummary(data) {
        const total = data.total ?? (data.violations || []).length;

        violationSummary.innerHTML = `
            <div class="plate-details-grid">

                <div class="plate-detail-card">
                    <small>Total Violations</small>
                    <strong>${escapeHTML(total)}</strong>
                </div>

                <div class="plate-detail-card">
                    <small>Confirmed</small>
                    <strong>${escapeHTML(data.confirmed_count ?? 0)}</strong>
                </div>

                <div class="plate-detail-card">
                    <small>Pending Review</small>
                    <strong>${escapeHTML(data.pending_count ?? 0)}</strong>
                </div>

                <div class="plate-detail-card">
                    <small>Dismissed</small>
                    <strong>${escapeHTML(data.dismissed_count ?? 0)}</strong>
                </div>
            </div>
        `;
    }


function renderViolationHistory(violations) {
    if (!violations.length) {
        violationContainer.innerHTML = `
            <div class="empty-row">
                <p>No violations found for this registered plate.</p>
            </div>
        `;
        return;
    }

    violationContainer.innerHTML = `
        <div class="violation-history-list">

            ${violations.map(item => {
                const status = item.review_status || "Pending";

                // Payment information is applicable to confirmed violations.
                const paymentStatus = String(
                    item.payment_status || "Unpaid"
                );

                const isPaid = paymentStatus.toLowerCase() === "paid";

                const paymentBadgeClass = isPaid
                    ? "verified"
                    : "pending";

                const fineAmount = new Intl.NumberFormat("en-PH", {
                    style: "currency",
                    currency: "PHP",
                    minimumFractionDigits: 2
                }).format(Number(item.fine_amount) || 0);

                const paymentDetails = status === "Confirmed"
                    ? `
                        <div class="plate-detail-card" style="margin-top:16px;">
                            <div class="violation-history-header">
                                <h3>Payment Information</h3>

                                <span class="registration-status ${paymentBadgeClass}">
                                    ${isPaid ? "Paid" : "Unpaid"}
                                </span>
                            </div>

                            <div class="plate-details-grid">

                                <div>
                                    <small>Fine Amount</small>
                                    <strong>${escapeHTML(fineAmount)}</strong>
                                </div>

                                <div>
                                    <small>Payment Status</small>
                                    <strong>${isPaid ? "Paid" : "Unpaid"}</strong>
                                </div>

                                <div>
                                    <small>Payment Reference</small>
                                    <strong>
                                        ${escapeHTML(item.payment_reference || "Not yet paid")}
                                    </strong>
                                </div>

                                <div>
                                    <small>Due Date</small>
                                    <strong>
                                        ${escapeHTML(item.due_date || "—")}
                                    </strong>
                                </div>

                                <div>
                                    <small>Paid Date</small>
                                    <strong>
                                        ${escapeHTML(
                                            item.paid_at
                                                ? formatDate(item.paid_at)
                                                : "Not yet paid"
                                        )}
                                    </strong>
                                </div>

                            </div>

                            <small style="display:block;margin-top:12px;">
                                Simulated payment for TrafficSense demonstration.
                                No real money is charged.
                            </small>
                        </div>
                    `
                    : "";

                const notificationText = item.notification_sent
                    ? `
                        <p class="notification-sent">
                            ✓ Driver notification sent
                        </p>
                    `
                    : status === "Confirmed"
                        ? `
                            <p class="notification-not-sent">
                                No driver notification recorded
                            </p>
                        `
                        : "";

                const evidence = item.image_url
                    ? `
                        <div style="margin-top:12px;">
                            <a href="${escapeHTML(item.image_url)}"
                               target="_blank"
                               rel="noopener noreferrer">

                                <img
                                    class="violation-evidence"
                                    src="${escapeHTML(item.image_url)}"
                                    alt="Violation evidence"
                                    loading="lazy"
                                >
                            </a>

                            <small>Click the image to view full evidence.</small>
                        </div>
                    `
                    : `<p>No evidence image available.</p>`;

                return `
                    <div class="violation-history-card">

                        <div class="violation-history-header">
                            <h3>${escapeHTML(item.type || "Unknown Violation")}</h3>

                            <span class="registration-status ${statusClass(status)}">
                                ${escapeHTML(status)}
                            </span>
                        </div>

                        <div class="plate-details-grid">

                            <div>
                                <small>Date</small>
                                <strong>${escapeHTML(item.date || "—")}</strong>
                            </div>

                            <div>
                                <small>Time</small>
                                <strong>${escapeHTML(item.time || "—")}</strong>
                            </div>

                            <div>
                                <small>Location</small>
                                <strong>${escapeHTML(item.location || "Unknown location")}</strong>
                            </div>

                            <div>
                                <small>Confidence</small>
                                <strong>
                                    ${item.confidence != null
                                        ? escapeHTML(item.confidence) + "%"
                                        : "—"}
                                </strong>
                            </div>

                            <div>
                                <small>Speed</small>
                                <strong>
                                    ${item.speed != null
                                        ? escapeHTML(item.speed) + " km/h"
                                        : "—"}
                                </strong>
                            </div>

                            <div>
                                <small>Reviewed By</small>
                                <strong>${escapeHTML(item.reviewed_by || "Not reviewed")}</strong>
                            </div>

                            <div>
                                <small>Camera</small>
                                <strong>${escapeHTML(item.camera || "—")}</strong>
                            </div>

                            <div>
                                <small>Plate Correction</small>
                                <strong>
                                    ${item.plate_corrected
                                        ? "Corrected by admin"
                                        : "Not corrected"}
                                </strong>
                            </div>

                        </div>

                        ${
                            item.plate_correction_reason
                                ? `<p>Correction reason: ${escapeHTML(item.plate_correction_reason)}</p>`
                                : ""
                        }

                        ${
                            item.plate_corrected_by
                                ? `<p>Corrected by: ${escapeHTML(item.plate_corrected_by)}</p>`
                                : ""
                        }

                        ${paymentDetails}

                        <div style="margin-top:12px;">
                            <strong>Evidence Photo</strong>
                            ${evidence}
                        </div>

                        ${notificationText}

                    </div>
                `;
            }).join("")}

        </div>
    `;
}


    async function approveRegistration(id) {
        if (!confirm("Are you sure you want to approve this plate registration?")) {
            return;
        }

        try {
            const response = await fetch(
                `${API}/${encodeURIComponent(id)}/approve`,
                {
                    method: "POST",
                    credentials: "include"
                }
            );

            const data = await response.json();

            if (!response.ok) {
                throw new Error(data.detail || "Approval failed.");
            }

            showMessage(data.message || "Registration approved.");

            await loadRegistrations();

        } catch (error) {
            showMessage(error.message, true);
        }
    }

    async function rejectRegistration(id) {
        const reason = prompt("Enter the reason for rejecting this registration:");

        if (reason === null) return;

        if (!reason.trim()) {
            showMessage("A rejection reason is required.", true);
            return;
        }

        const formData = new FormData();
        formData.append("reason", reason.trim());

        try {
            const response = await fetch(
                `${API}/${encodeURIComponent(id)}/reject`,
                {
                    method: "POST",
                    body: formData,
                    credentials: "include"
                }
            );

            const data = await response.json();

            if (!response.ok) {
                throw new Error(data.detail || "Rejection failed.");
            }

            showMessage(data.message || "Registration rejected.");

            await loadRegistrations();

        } catch (error) {
            showMessage(error.message, true);
        }
    }

    // Handle buttons and clickable registration rows.
    tbody.addEventListener("click", event => {
        const button = event.target.closest("button[data-action]");

        if (button) {
            const id = button.dataset.id;
            const action = button.dataset.action;

            event.stopPropagation();

            if (action === "approve") {
                approveRegistration(id);
            } else if (action === "reject") {
                rejectRegistration(id);
            } else if (action === "document") {
                window.open(
                    `${API}/${encodeURIComponent(id)}/document`,
                    "_blank",
                    "noopener"
                );
            }

            return;
        }

        const row = event.target.closest("tr[data-registration-id]");

        if (!row) return;

        const id = row.dataset.registrationId;

        const registration = registrations.find(
            item => item.id === id
        );

        if (registration) {
            loadPlateDetails(registration);
        }
    });

    if (closeDetailsButton) {
        closeDetailsButton.addEventListener("click", hideDetails);
    }

    searchInput.addEventListener("input", renderRegistrations);

    statusFilter.addEventListener("change", () => {
        hideDetails();
        loadRegistrations();
    });

    refreshButton.addEventListener("click", loadRegistrations);

    // Load when the Registered Plates page is opened.
    document.querySelectorAll(
        '.nav-item[data-page="registered-plates"]'
    ).forEach(link => {
        link.addEventListener("click", loadRegistrations);
    });

    loadRegistrations();
    // Listen for new plate registration submissions.
window.addEventListener("trafficSenseUpdate", async (event) => {
    const data = event.detail;

    if (data.event === "new_plate_registration") {
        console.log(
            "New plate registration:",
            data.plate_number
        );

        await loadRegistrations();

        showMessage(
            `New plate registration received: ${data.plate_number}`
        );
    }
});
});
