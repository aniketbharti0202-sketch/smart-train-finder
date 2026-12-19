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
