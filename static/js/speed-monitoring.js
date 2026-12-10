
(function () {
    const API_BASE =
        (window.TRAFFICSENSE_CONFIG?.API_BASE ||
         "http://127.0.0.1:8000").replace(/\/$/, "");

    async function updateSpeedMonitoring() {
        try {
            const response = await fetch(
                `${API_BASE}/api/speed-monitoring`,
                { credentials: "include" }
            );

            if (!response.ok) {
                throw new Error("Unable to retrieve speed data");
            }

            const data = await response.json();

            const currentSpeed =
                Number(data.speed || 0);

            const averageSpeed =
                Number(data.average_speed || 0);

            const speedLimit =
                Number(data.speed_limit || 40);

            // Current vehicle speed
            const currentElement =
                document.getElementById("current-speed");

            if (currentElement) {
                currentElement.textContent =
                    currentSpeed.toFixed(1) + " km/h";
            }

            // Average speed
            const averageElement =
                document.getElementById("avg-speed");

            if (averageElement) {
                averageElement.textContent =
                    averageSpeed.toFixed(1) + " km/h";
            }

            // Speed limit
            const limitElement =
                document.getElementById("speed-limit");

            if (limitElement) {
                limitElement.textContent =
                    speedLimit.toFixed(0) + " km/h";
            }

            // Traffic status
            const badge =
                document.getElementById("traffic-badge");

            if (badge) {
                const overspeeding =
                    data.is_overspeeding === true;

                badge.textContent =
                    overspeeding ? "OVERSPEEDING" : "NORMAL";

                badge.classList.toggle(
                    "overspeeding",
                    overspeeding
                );
            }

        } catch (error) {
            console.error(
                "Speed monitoring error:",
                error
            );
        }
    }

    updateSpeedMonitoring();
    setInterval(updateSpeedMonitoring, 1000);
})();
