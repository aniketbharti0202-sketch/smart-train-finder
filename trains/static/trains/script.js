const form = document.querySelector("form");
const source = document.getElementById("source");
const destination = document.getElementById("destination");
const dateInput = document.getElementById("date");
const swapButton = document.getElementById("swap");
const message = document.getElementById("message");

// Block past dates
const now = new Date();
const year = now.getFullYear();
const month = String(now.getMonth() + 1).padStart(2, "0");
const day = String(now.getDate()).padStart(2, "0");
dateInput.min = `${year}-${month}-${day}`;

// Read station codes from the datalist
const options = document.querySelectorAll("#stations option");
const stationCodes = Array.from(options).map(option => option.value);

function showMessage(text, type) {
    message.textContent = text;
    message.className = `alert alert-${type} mt-3 mb-0`;
}

swapButton.addEventListener("click", function () {
    const oldSource = source.value;
    source.value = destination.value;
    destination.value = oldSource;
    message.classList.add("d-none");
    clearSeats();
});

form.addEventListener("submit", function (event) {
    const from = source.value.trim().toUpperCase();
    const to = destination.value.trim().toUpperCase();

    // Stop the form only when the input is wrong. Otherwise Django handles it.
    if (!stationCodes.includes(from) || !stationCodes.includes(to)) {
        event.preventDefault();
        showMessage("Choose both stations from the suggestions.", "danger");
    } else if (from === to) {
        event.preventDefault();
        showMessage("From and To must be different stations.", "danger");
    }
});

document.querySelectorAll(".show-seats").forEach(button => {
    button.addEventListener("click", () => {
        clearSeats();
        showSeats(button.dataset.from, button.dataset.to);
    });
});
