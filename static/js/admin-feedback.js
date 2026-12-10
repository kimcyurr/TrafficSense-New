
document.addEventListener("DOMContentLoaded", () => {
    const API_BASE = "http://127.0.0.1:8000";

    const tbody = document.getElementById("admin-feedback-tbody");
    const filter = document.getElementById("feedback-filter");
    const modal = document.getElementById("feedback-modal");

    const $ = id => document.getElementById(id);

    let feedbackItems = [];
    let selectedFeedbackId = null;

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

    async function loadAdminFeedback() {
        tbody.innerHTML = `
            <tr>
                <td colspan="6" class="empty-row">Loading feedback...</td>
            </tr>
        `;

        try {
            const response = await fetch(`${API_BASE}/api/feedback`, {
                method: "GET",
                credentials: "include",
                headers: { "Accept": "application/json" }
            });

            if (response.status === 401 || response.status === 403) {
                throw new Error("Admin session expired. Please log in again.");
            }

            const data = await response.json();

            if (!response.ok || data.success === false) {
                throw new Error(data.detail || data.error || "Unable to load feedback.");
            }

            feedbackItems = data.feedback || [];
            renderFeedback();

        } catch (error) {
            console.error("Feedback loading error:", error);

            tbody.innerHTML = `
                <tr>
                    <td colspan="6" class="empty-row">
                        ${escapeHTML(error.message)}
                    </td>
                </tr>
            `;
        }
    }

    function renderFeedback() {
        const selectedStatus = filter?.value || "all";

        const filtered = feedbackItems.filter(item =>
            selectedStatus === "all" || item.status === selectedStatus
        );

        if (filtered.length === 0) {
            tbody.innerHTML = `
                <tr>
                    <td colspan="6" class="empty-row">
                        No feedback found.
                    </td>
                </tr>
            `;
            return;
        }

        tbody.innerHTML = filtered.map(item => `
            <tr>
                <td>${escapeHTML(formatDate(item.submitted_at))}</td>
                <td>${escapeHTML(item.driver_username)}</td>
                <td>${escapeHTML(item.category)}</td>
                <td>${escapeHTML(item.subject)}</td>
                <td>
                    <span class="${statusClass(item.status)}">
                        ${escapeHTML(item.status || "Pending")}
                    </span>
                </td>
                <td>
                    <button
                        type="button"
                        class="apply-btn"
                        data-feedback-id="${escapeHTML(item.id)}">
                        View
                    </button>
                </td>
            </tr>
        `).join("");
    }

    function openFeedbackModal(feedbackId) {
        const item = feedbackItems.find(
            feedback => feedback.id === feedbackId
        );

        if (!item) return;

        selectedFeedbackId = item.id;

        $("feedback-driver").textContent = item.driver_username || "—";
        $("feedback-category").textContent = item.category || "—";
        $("feedback-date").textContent = formatDate(item.submitted_at);
        $("feedback-status").textContent = item.status || "Pending";
        $("feedback-subject").textContent = item.subject || "No subject";
        $("feedback-message").textContent = item.message || "";

        $("feedback-admin-response").value = item.admin_response || "";
        $("feedback-review-message").textContent = "";

        const alreadyReviewed = item.status !== "Pending";

        $("accept-feedback-btn").style.display =
            alreadyReviewed ? "none" : "";

        $("reject-feedback-btn").style.display =
            alreadyReviewed ? "none" : "";

        modal.style.display = "flex";
    }

    window.closeFeedbackModal = function(event) {
        if (event && event.target !== modal) return;

        modal.style.display = "none";
        selectedFeedbackId = null;
    };

    window.reviewAdminFeedback = async function(reviewStatus) {
        if (!selectedFeedbackId) return;

        const responseText = $("feedback-admin-response").value.trim();
        const message = $("feedback-review-message");

        const confirmed = confirm(
            `Are you sure you want to ${reviewStatus.toLowerCase()} this feedback?`
        );

        if (!confirmed) return;

        const acceptButton = $("accept-feedback-btn");
        const rejectButton = $("reject-feedback-btn");

        acceptButton.disabled = true;
        rejectButton.disabled = true;
        message.textContent = "Saving review...";

        try {
            const formData = new FormData();

            formData.append("review_status", reviewStatus);
            formData.append("admin_response", responseText);

            const response = await fetch(
                `${API_BASE}/api/feedback/${encodeURIComponent(selectedFeedbackId)}/review`,
                {
                    method: "POST",
                    credentials: "include",
                    body: formData
                }
            );

            const data = await response.json();

            if (!response.ok || data.success === false) {
                throw new Error(
                    data.detail || data.error || "Unable to review feedback."
                );
            }

            alert(data.message || "Feedback reviewed successfully.");

            modal.style.display = "none";
            selectedFeedbackId = null;

            await loadAdminFeedback();

        } catch (error) {
            console.error("Feedback review error:", error);
            message.textContent = error.message;

        } finally {
            acceptButton.disabled = false;
            rejectButton.disabled = false;
        }
    };

    // View feedback button
    tbody.addEventListener("click", event => {
        const button = event.target.closest("[data-feedback-id]");

        if (!button) return;

        openFeedbackModal(button.dataset.feedbackId);
    });

    // Filter feedback
    if (filter) {
        filter.addEventListener("change", renderFeedback);
    }

    // Initial load
    // Real-time Feedback updates
window.addEventListener("trafficSenseUpdate", (event) => {
    const data = event.detail;

    if (data.event === "new_feedback") {
        console.log("New driver feedback received:", data.feedback_id);

        loadAdminFeedback();
    }

    if (data.event === "feedback_updated") {
        console.log("Feedback updated:", data.feedback_id);

        loadAdminFeedback();
    }
});

// Initial load
loadAdminFeedback();

    // Make refresh available to the HTML button
    window.loadAdminFeedback = loadAdminFeedback;
});
