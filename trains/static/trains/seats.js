// SAMPLE data. Each pair is a reservation: [boarding, leaving]
const route = ["GWL", "VGLJ", "BINA", "BPL"];

const seats = [
    { id: "S2-23", reservations: [["GWL", "BINA"]] },
    { id: "S2-24", reservations: [["GWL", "VGLJ"]] },
    { id: "S3-41", reservations: [] },
    { id: "S4-34", reservations: [["GWL", "VGLJ"], ["VGLJ", "BINA"]] },
    { id: "S5-10", reservations: [["GWL", "BPL"]] },
    { id: "S5-11", reservations: null }
];

const styles = {
    vacant: ["btn-success", "Vacant"],
    partial: ["btn-warning", "Partial"],
    occupied: ["btn-danger", "Occupied"],
    unknown: ["btn-secondary", "Unknown"]
};

function isValid(reservations) {
    return Array.isArray(reservations) && reservations.every(([a, b]) =>
        route.indexOf(a) !== -1 && route.indexOf(a) < route.indexOf(b));
}

function checkSeat(seat, start, end) {
    if (!isValid(seat.reservations)) {
        return { status: "unknown", details: ["No reliable data"] };
    }

    const details = [];
    let free = 0;

    for (let leg = start; leg < end; leg++) {
        const occupied = seat.reservations.some(([a, b]) =>
            route.indexOf(a) <= leg && leg < route.indexOf(b));

        if (!occupied) free++;
        details.push(`${route[leg]} to ${route[leg + 1]}: ${occupied ? "Occupied" : "Vacant"}`);
    }

    let status = "partial";
    if (free === end - start) status = "vacant";
    if (free === 0) status = "occupied";

    return { status, details };
}

function clearSeats() {
    document.getElementById("seats").innerHTML = "";
    document.getElementById("details").textContent = "";
}

function showSeats(from, to) {
    const start = route.indexOf(from);
    const end = route.indexOf(to);

    if (start === -1 || end === -1 || start >= end) {
        showMessage("This sample train runs GWL, VGLJ, BINA, BPL in that order only.", "warning");
        return;
    }

    showMessage(`SAMPLE seats for ${from} to ${to}. Tap a seat for details.`, "info");

    seats.forEach(seat => {
        const result = checkSeat(seat, start, end);
        const [colour, label] = styles[result.status];

        const column = document.createElement("div");
        column.className = "col-6 col-md-4";

        const button = document.createElement("button");
        button.type = "button";
        button.className = `btn ${colour} w-100`;
        button.textContent = `${seat.id}: ${label}`;
        button.addEventListener("click", () => {
            document.getElementById("details").textContent =
                `${seat.id} | ${result.details.join(" | ")}`;
        });

        column.appendChild(button);
        document.getElementById("seats").appendChild(column);
    });
}