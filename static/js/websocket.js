
(function () {
    let socket = null;
    let reconnectTimer = null;

    function connectWebSocket() {
        if (
            socket &&
            (socket.readyState === WebSocket.OPEN ||
             socket.readyState === WebSocket.CONNECTING)
        ) {
            return;
        }

        const protocol =
            window.location.protocol === "https:" ? "wss:" : "ws:";

        socket = new WebSocket(
            `${protocol}//${window.location.host}/ws/violations`
        );

        socket.onopen = () => {
            console.log("Connected to TrafficSense live updates.");

            if (reconnectTimer) {
                clearTimeout(reconnectTimer);
                reconnectTimer = null;
            }
        };

        socket.onmessage = (event) => {
            try {
                const data = JSON.parse(event.data);

                console.log("WebSocket event received:", data.event);

                window.dispatchEvent(
                    new CustomEvent("trafficSenseUpdate", {
                        detail: data
                    })
                );

            } catch (error) {
                console.error("WebSocket message error:", error);
            }
        };

        socket.onclose = () => {
            console.log("WebSocket disconnected. Reconnecting...");

            if (!reconnectTimer) {
                reconnectTimer = setTimeout(() => {
                    reconnectTimer = null;
                    connectWebSocket();
                }, 3000);
            }
        };

        socket.onerror = (error) => {
            console.error("TrafficSense WebSocket error:", error);
        };
    }

    connectWebSocket();
})();
