const seatButtons = document.querySelectorAll(".seat");
const panel = document.getElementById("seat-panel");

const field = {
    title: document.getElementById("panel-title"),
    berth: document.getElementById("panel-berth"),
    status: document.getElementById("panel-status"),
    vacant: document.getElementById("panel-vacant"),
    occupied: document.getElementById("panel-occupied"),
    note: document.getElementById("panel-note")
};

const statusText = {
    vacant: "Vacant for your whole journey",
    partial: "Vacant for only part of your journey",
    occupied: "Occupied for your whole journey",
    unknown: "Unknown: no reliable data"
};

function selectSeat(button) {
    document.querySelectorAll(".seat.selected").forEach(old => {
        old.classList.remove("selected");
        old.setAttribute("aria-pressed", "false");
    });

    button.classList.add("selected");
    button.setAttribute("aria-pressed", "true");

    const data = button.dataset;
    field.title.textContent = `Seat ${data.coach}-${data.seat}`;
    field.berth.textContent = `Berth: ${data.berth}`;
    field.status.textContent = statusText[data.status];
    field.vacant.textContent = `Vacant: ${data.vacant || "none"}`;
    field.occupied.textContent = `Occupied: ${data.occupied || "none"}`;
    field.note.textContent = data.note;

    panel.classList.add("has-selection");
}

seatButtons.forEach(button => {
    button.addEventListener("click", () => selectSeat(button));
});

// Filters
const filterStatus = document.getElementById("filter-status");
const filterCoach = document.getElementById("filter-coach");
const filterBerth = document.getElementById("filter-berth");
const filterReset = document.getElementById("filter-reset");
const filterCount = document.getElementById("filter-count");
const filterEmpty = document.getElementById("filter-empty");

function applyFilters() {
    let shown = 0;

    seatButtons.forEach(button => {
        const data = button.dataset;
        const show =
            (filterStatus.value === "all" || data.status === filterStatus.value) &&
            (filterCoach.value === "all" || data.coach === filterCoach.value) &&
            (filterBerth.value === "all" || data.berthCode === filterBerth.value);

        button.hidden = !show;
        if (show) shown++;
    });

    // Hide a coach box when none of its seats match
    document.querySelectorAll(".coach").forEach(coach => {
        coach.hidden = !coach.querySelector(".seat:not([hidden])");
    });

    filterCount.textContent = `Showing ${shown} of ${seatButtons.length} seats`;
    filterEmpty.hidden = shown !== 0;
}

[filterStatus, filterCoach, filterBerth].forEach(select => {
    select.addEventListener("change", applyFilters);
});

filterReset.addEventListener("click", () => {
    filterStatus.value = "all";
    filterCoach.value = "all";
    filterBerth.value = "all";
    applyFilters();
});

applyFilters();
