let currentRange = document.querySelector(".range-btn.active")?.dataset.range || "day";
async function loadVehicleStats(range = currentRange) {
    // Check whether the vehicle statistics exist on this page
    const motoEl = document.getElementById("v-moto");
    const carsEl = document.getElementById("v-cars");
    const trucksEl = document.getElementById("v-trucks");
    const totalEl = document.getElementById("v-total");

    // Stop if this page doesn't contain the vehicle statistics
    if (!motoEl || !carsEl || !trucksEl || !totalEl) {
        return;
    }

    try {
        const res = await fetch(`/api/vehicles/summary?range=${range}`);

        if (!res.ok) {
            throw new Error("Failed to fetch vehicle statistics.");
        }

        const data = await res.json();
        const counts = data.counts || {};

        motoEl.textContent = counts["motorcycle"] || 0;
        carsEl.textContent = counts["car"] || 0;
        trucksEl.textContent = counts["truck"] || 0;
        totalEl.textContent = data.total || 0;

        renderVehicleBars(counts, data.total);

    } catch (err) {
        console.error("Failed to load vehicle stats:", err);
    }
}

document.querySelectorAll(".range-btn").forEach(btn => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".range-btn").forEach(b => b.classList.remove("active"));
    btn.classList.add("active");
    currentRange = btn.dataset.range;
    loadVehicleStats(currentRange);
  });
});

loadVehicleStats();
setInterval(() => loadVehicleStats(currentRange), 5000);