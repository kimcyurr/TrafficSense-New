
document.addEventListener("DOMContentLoaded", () => {
    const API_BASE = "http://127.0.0.1:8000";

    const tbody = document.getElementById("admin-appeals-tbody");
    const filter = document.getElementById("appeal-filter");
    const modal = document.getElementById("appeal-modal");

    const $ = id => document.getElementById(id);

    if (!tbody || !modal) {
        console.error("Appeals table or modal was not found.");
        return;
    }

    let appealItems = [];
    let selectedAppealId = null;

    function escapeHTML(value) {
        return String(value ?? "").replace(/[&<>"']/g, char => ({
            "&": "&amp;",
            "<": "&lt;",
            ">": "&gt;",
            '"': "&quot;",
            "'": "&#039;"
        })[char]);
    }

    function formatDate(value) {
        if (!value) return "—";

        const date = new Date(value);

        return Number.isNaN(date.getTime())
            ? "—"
            : date.toLocaleString();
    }

    function statusClass(status) {
        const value = String(status || "").toLowerCase();

        if (value === "accepted") return "status-accepted";
        if (value === "rejected") return "status-rejected";

        return "status-pending";
    }

    async function loadAdminAppeals() {
        tbody.innerHTML = `
            <tr>
                <td colspan="6" class="empty-row">Loading appeals...</td>
            </tr>
        `;

        try {
            const response = await fetch(`${API_BASE}/api/appeals`, {
                method: "GET",
                credentials: "include",
                headers: { "Accept": "application/json" }
            });

            const data = await response.json();

            if (!response.ok || data.success === false) {
                throw new Error(
                    data.detail || data.error || "Unable to load appeals."
                );
            }

            appealItems = data.appeals || [];
            renderAppeals();

        } catch (error) {
            console.error("Appeals loading error:", error);

            tbody.innerHTML = `
                <tr>
                    <td colspan="6" class="empty-row">
                        ${escapeHTML(error.message)}
                    </td>
                </tr>
            `;
        }
    }

    function renderAppeals() {
        const selectedStatus = filter?.value || "all";

        const filtered = appealItems.filter(item =>
            selectedStatus === "all" ||
            item.status === selectedStatus
        );

        if (filtered.length === 0) {
            tbody.innerHTML = `
                <tr>
                    <td colspan="6" class="empty-row">
                        No appeals found.
                    </td>
                </tr>
            `;
            return;
        }

        tbody.innerHTML = filtered.map(item => `
            <tr>
                <td>${escapeHTML(formatDate(item.submitted_at))}</td>
                <td>${escapeHTML(item.driver_name || item.driver_username || "—")}</td>
                <td>${escapeHTML(item.violation_id || "—")}</td>
                <td>${escapeHTML(
                    (item.reason || "").substring(0, 60)
                )}${(item.reason || "").length > 60 ? "..." : ""}</td>
                <td>
                    <span class="${statusClass(item.status)}">
                        ${escapeHTML(item.status || "Pending")}
                    </span>
                </td>
                <td>
                    <button
                        type="button"
                        class="apply-btn"
                        data-appeal-id="${escapeHTML(item.id)}">
                        View
                    </button>
                </td>
            </tr>
        `).join("");
    }

    function getEvidenceUrl(path) {
        if (!path) return "";

        const value = String(path).replace(/\\/g, "/");

        if (/^https?:\/\//i.test(value)) {
            return value;
        }

        if (value.startsWith("/")) {
            return API_BASE + value;
        }

        return API_BASE + "/" + value;
    }

    function openAppealModal(appealId) {
        const item = appealItems.find(
            appeal => appeal.id === appealId
        );

        if (!item) return;

        selectedAppealId = item.id;

        const violation = item.violation || {};

        $("appeal-driver").textContent =
    item.driver_name || item.driver_username || "—";

        $("appeal-date").textContent =
            formatDate(item.submitted_at);

        $("appeal-status").textContent =
            item.status || "Pending";

        $("appeal-violation-type").textContent =
            violation.type || "Unknown";

        $("appeal-plate").textContent =
            violation.plate_number || "Unknown";

        $("appeal-location").textContent =
            violation.location || "Unknown location";

        $("appeal-reason").textContent =
            item.reason || "No appeal reason provided.";

        $("appeal-admin-decision").value =
            item.admin_decision || "";

        $("appeal-review-message").textContent = "";

        // Display original violation evidence.
        const evidenceImage = $("appeal-evidence");
        const noEvidence = $("appeal-no-evidence");

        evidenceImage.style.display = "none";
        noEvidence.style.display = "block";
        evidenceImage.removeAttribute("src");

        const evidenceUrl = getEvidenceUrl(violation.evidence);

        if (evidenceUrl) {
            evidenceImage.onload = () => {
                evidenceImage.style.display = "block";
                noEvidence.style.display = "none";
            };

            evidenceImage.onerror = () => {
                evidenceImage.style.display = "none";
                noEvidence.style.display = "block";
            };

            evidenceImage.src = evidenceUrl;
        }

        const alreadyReviewed = item.status !== "Pending";

        $("accept-appeal-btn").style.display =
            alreadyReviewed ? "none" : "";

        $("reject-appeal-btn").style.display =
            alreadyReviewed ? "none" : "";

        modal.style.display = "flex";
    }

    window.closeAppealModal = function(event) {
        if (event && event.target !== modal) return;

        modal.style.display = "none";
        selectedAppealId = null;
    };

    window.reviewAdminAppeal = async function(reviewStatus) {
        if (!selectedAppealId) return;

        const adminDecision =
            $("appeal-admin-decision").value.trim();

        const message = $("appeal-review-message");

        if (!adminDecision) {
            message.textContent =
                "Please provide an explanation for your decision.";
            return;
        }

        if (adminDecision.length > 2000) {
            message.textContent =
                "Your decision must not exceed 2000 characters.";
            return;
        }

        const confirmed = confirm(
            `Are you sure you want to ${reviewStatus.toLowerCase()} this appeal?`
        );

        if (!confirmed) return;

        const acceptButton = $("accept-appeal-btn");
        const rejectButton = $("reject-appeal-btn");

        acceptButton.disabled = true;
        rejectButton.disabled = true;
        message.textContent = "Processing appeal...";

        try {
            const formData = new FormData();

            formData.append("review_status", reviewStatus);
            formData.append("admin_decision", adminDecision);

            const response = await fetch(
                `${API_BASE}/api/appeals/${encodeURIComponent(selectedAppealId)}/review`,
                {
                    method: "POST",
                    credentials: "include",
                    body: formData
                }
            );

            const data = await response.json();

            if (!response.ok || data.success === false) {
                throw new Error(
                    data.detail || data.error || "Unable to review appeal."
                );
            }

            alert(data.message || "Appeal reviewed successfully.");

            modal.style.display = "none";
            selectedAppealId = null;

            await loadAdminAppeals();

        } catch (error) {
            console.error("Appeal review error:", error);
            message.textContent = error.message;

        } finally {
            acceptButton.disabled = false;
            rejectButton.disabled = false;
        }
    };

    // Handle View buttons.
    tbody.addEventListener("click", event => {
        const button = event.target.closest("[data-appeal-id]");

        if (!button) return;

        openAppealModal(button.dataset.appealId);
    });

    // Handle status filter.
    if (filter) {
        filter.addEventListener("change", renderAppeals);
    }

    // Allow the HTML Refresh button to call this function.
    window.loadAdminAppeals = loadAdminAppeals;

    // Load appeals when the page opens.
    // Real-time Appeal updates
window.addEventListener("trafficSenseUpdate", (event) => {
    const data = event.detail;

    if (
        data.event === "new_appeal" ||
        data.event === "appeal_updated"
    ) {
        console.log("Appeal update received:", data.event);

        loadAdminAppeals();
    }
});

// Load appeals when the page opens.
loadAdminAppeals();
});
