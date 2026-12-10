
document.addEventListener("DOMContentLoaded", () => {
    const bell = document.getElementById("admin-notif-btn");
    const badge = document.getElementById("admin-notif-count");
    const dropdown = document.getElementById("admin-notif-dropdown");
    const list = document.getElementById("admin-notif-list");
    const total = document.getElementById("admin-notif-total");

    if (!bell || !badge || !dropdown || !list || !total) {
        console.error("Admin notification elements not found.");
        return;
    }

    async function loadAdminNotificationCount() {
        try {
            const response = await fetch("/api/admin/notifications/count");

            if (!response.ok) {
                throw new Error("Failed to load notification count");
            }

            const data = await response.json();
            const count = Number(data.unread_count) || 0;

            badge.textContent = count > 99 ? "99+" : count;
            badge.hidden = count === 0;
            total.textContent = `${count} unread`;

        } catch (error) {
            console.error("Notification count error:", error);
        }
    }

    async function loadAdminNotifications() {
        list.innerHTML = `<p class="notification-empty">Loading notifications...</p>`;

        try {
            const response = await fetch("/api/admin/notifications");

            if (!response.ok) {
                throw new Error("Failed to load notifications");
            }

            const data = await response.json();
            const notifications = data.notifications || [];

            if (notifications.length === 0) {
                list.innerHTML = `
                    <p class="notification-empty">No notifications yet.</p>
                `;
                return;
            }

            list.innerHTML = notifications.map(notification => `
                <div class="notification-item ${notification.is_read ? "" : "unread"}"
                     data-id="${notification.id}">
                    <strong>${escapeHTML(notification.title)}</strong>
                    <p>${escapeHTML(notification.message)}</p>
                    <small>${formatNotificationDate(notification.created_at)}</small>
                </div>
            `).join("");

            list.querySelectorAll(".notification-item").forEach(item => {
                item.addEventListener("click", async () => {
                    await markNotificationAsRead(item.dataset.id, item);
                });
            });

        } catch (error) {
            console.error("Notification loading error:", error);
            list.innerHTML = `
                <p class="notification-empty">Unable to load notifications.</p>
            `;
        }
    }

    async function markNotificationAsRead(id, item) {
        try {
            const response = await fetch(
                `/api/admin/notifications/${encodeURIComponent(id)}/read`,
                { method: "POST" }
            );

            if (!response.ok) {
                throw new Error("Failed to mark notification as read");
            }

            item.classList.remove("unread");

            await loadAdminNotificationCount();

        } catch (error) {
            console.error("Mark notification read error:", error);
        }
    }

    function escapeHTML(value) {
        return String(value ?? "").replace(/[&<>"']/g, char => ({
            "&": "&amp;",
            "<": "&lt;",
            ">": "&gt;",
            '"': "&quot;",
            "'": "&#39;"
        })[char]);
    }

    function formatNotificationDate(value) {
        if (!value) return "";

        const date = new Date(value);

        return Number.isNaN(date.getTime())
            ? ""
            : date.toLocaleString();
    }

    bell.addEventListener("click", async (event) => {
        event.stopPropagation();

        dropdown.hidden = !dropdown.hidden;

        if (!dropdown.hidden) {
            await loadAdminNotifications();
            await loadAdminNotificationCount();
        }
    });

    document.addEventListener("click", (event) => {
        if (!event.target.closest(".notification-wrapper")) {
            dropdown.hidden = true;
        }
    });

    // Initial unread count
    loadAdminNotificationCount();

    // Automatic count refresh
    setInterval(loadAdminNotificationCount, 5000);

    // Allow WebSocket listener to refresh the badge
    window.loadAdminNotificationCount = loadAdminNotificationCount;
    window.loadAdminNotifications = loadAdminNotifications;
});
