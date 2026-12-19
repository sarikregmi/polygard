
const API = "http://127.0.0.1:5001/api";

const $ = selector => document.querySelector(selector);

const token = sessionStorage.getItem("polyguardToken");
const doctor = JSON.parse(
    sessionStorage.getItem("polygardDoctor") || "null"
);

let currentPatient = null;
let currentMedicalId = "";

const escapeHTML = value =>
    String(value ?? "").replace(/[&<>"']/g, char => ({
        "&": "&amp;",
        "<": "&lt;",
        ">": "&gt;",
        '"': "&quot;",
        "'": "&#39;"
    })[char]);

function showMessage(element, message, success = false) {
    element.className = "msg " + (success ? "good" : "err");
    element.textContent = message;
}

if (!token || !doctor) {
    location.replace("login.html");
} else {
    $("#doctor").textContent = doctor.full_name || "Doctor";
    $("#docId").textContent = doctor.registration_number || "-";
    $("#hospital").textContent = "PolyGuard";
}

$("#logout").onclick = () => {
    sessionStorage.removeItem("polyguardToken");
    sessionStorage.removeItem("polygardDoctor");
    location.replace("login.html");
};

// Common API request function
async function apiRequest(path, options = {}) {
    const response = await fetch(API + path, {
        ...options,
        headers: {
            "Content-Type": "application/json",
            "Authorization": `Bearer ${token}`,
            ...(options.headers || {})
        }
    });

    const data = await response.json().catch(() => ({}));

    if (response.status === 401) {
        sessionStorage.removeItem("polyguardToken");
        sessionStorage.removeItem("polygardDoctor");
        location.replace("login.html");
        throw new Error("Your session expired. Please log in again.");
    }

    if (!response.ok) {
        throw new Error(data.error || data.message || "Request failed.");
    }

    return data;
}

// Patient lookup
$("#idForm").onsubmit = async event => {
    event.preventDefault();

    const medicalId = $("#mid").value.trim().toUpperCase();

    if (!medicalId) {
        showMessage($("#idMsg"), "Enter a Medical ID.");
        return;
    }

    const button = $("#idForm").querySelector('[type="submit"]');
    button.disabled = true;

    try {
        showMessage($("#idMsg"), "Searching for patient...", true);

        const data = await apiRequest(
            `/patients/medical-id/${encodeURIComponent(medicalId)}`
        );

        currentPatient = data.patient || data;
        currentMedicalId = medicalId;

        renderPatient();

        showMessage($("#idMsg"), "Patient record opened successfully.", true);
    } catch (error) {
        $("#record").hidden = true;
        showMessage($("#idMsg"), error.message);
    } finally {
        button.disabled = false;
    }
};

// Use the test patient's actual Medical ID
$("#fill").onclick = () => {
    $("#mid").value = "NP-6789-3826-3";
    $("#mid").focus();
};

// Render patient details
function renderPatient() {
    const patient = currentPatient;

    $("#record").hidden = false;

    $("#pName").textContent = patient.name || "Unknown patient";

    $("#pMeta").textContent =
        `${patient.gender || "Gender not provided"}, ` +
        `${patient.age ?? "Age not provided"} years old · ` +
        `Medical ID ${patient.medical_id || currentMedicalId}`;

    const medications = patient.medications || [];
    const conditions = patient.conditions || [];

    $("#polyBadge").textContent =
        `${medications.length} active medicines`;

    $("#polyBadge").className =
        "badge" + (medications.length >= 5 ? "" : " ok");

    // Prescriber information is not currently stored in the API response.
    $("#docFilter").innerHTML =
        '<option value="">Prescriber information unavailable</option>';
    $("#docFilter").disabled = true;

    renderMedications(medications);
    renderConditions(conditions);

    // Reports are not yet connected to the backend.
    $("#tab-rep").innerHTML =
        '<p class="empty">Patient reports are not connected yet.</p>';

    // Activity history is not yet connected to the backend.
    $("#timeline").innerHTML =
        '<li class="empty">Activity history is not available yet.</li>';

    // AI interaction analysis is not connected yet.
    $("#alertList").innerHTML =
        '<li class="empty">AI medication analysis is not connected yet. No interaction assessment has been performed.</li>';
}

// Render medications
function renderMedications(medications) {
    if (!medications.length) {
        $("#medTbl").innerHTML =
            '<p class="empty">No medications found for this patient.</p>';
        return;
    }

    $("#medTbl").innerHTML = `
        <div class="tbl">
            <table>
                <thead>
                    <tr>
                        <th>Medicine</th>
                        <th>Dosage</th>
                        <th>Frequency</th>
                    </tr>
                </thead>
                <tbody>
                    ${medications.map(med => `
                        <tr>
                            <td><b>${escapeHTML(med.name)}</b></td>
                            <td>${escapeHTML(med.dosage || "-")}</td>
                            <td>${escapeHTML(med.frequency || "-")}</td>
                        </tr>
                    `).join("")}
                </tbody>
            </table>
        </div>
    `;
}

// Render conditions
function renderConditions(conditions) {
    if (!conditions.length) {
        $("#tab-cond").innerHTML =
            '<p class="empty">No conditions found for this patient.</p>';
        return;
    }

    $("#tab-cond").innerHTML = `
        <ul class="list">
            ${conditions.map(condition => `
                <li>
                    <b>${escapeHTML(condition.name)}</b>
                </li>
            `).join("")}
        </ul>
    `;
}

// Tab navigation
document.querySelectorAll("[role=tab]").forEach(tab => {
    tab.onclick = () => {
        document.querySelectorAll("[role=tab]").forEach(item => {
            item.setAttribute("aria-selected", item === tab);
        });

        document.querySelectorAll(".panel").forEach(panel => {
            panel.hidden = panel.id !== "tab-" + tab.dataset.tab;
        });
    };
});

// Add medication or condition
$("#addForm").onsubmit = async event => {
    event.preventDefault();

    if (!currentPatient) {
        showMessage($("#addMsg"), "Open a patient record first.");
        return;
    }

    const type = $("#kind").value;
    const details = $("#text").value.trim();

    if (!details) {
        showMessage($("#addMsg"), "Enter the details first.");
        return;
    }

    if (type === "note") {
        showMessage(
            $("#addMsg"),
            "Clinical notes are not supported by the backend yet."
        );
        return;
    }

    let path;
    let body;

    if (type === "cond") {
        path = `/patients/${currentPatient.id}/conditions`;
        body = { name: details };
    } else if (type === "med") {
        const parts = details.split("|").map(part => part.trim());

        if (parts.length !== 3 || parts.some(part => !part)) {
            showMessage(
                $("#addMsg"),
                "For medication, enter: Name | Dosage | Frequency"
            );
            return;
        }

        path = `/patients/${currentPatient.id}/medications`;
        body = {
            name: parts[0],
            dosage: parts[1],
            frequency: parts[2]
        };
    }

    const button = $("#addForm").querySelector('[type="submit"]');
    button.disabled = true;

    try {
        await apiRequest(path, {
            method: "POST",
            body: JSON.stringify(body)
        });

        // Reload the patient record from the database.
        const data = await apiRequest(
            `/patients/medical-id/${encodeURIComponent(currentMedicalId)}`
        );

        currentPatient = data.patient || data;
        renderPatient();

        $("#text").value = "";

        showMessage($("#addMsg"), "Entry saved successfully.", true);
    } catch (error) {
        showMessage($("#addMsg"), error.message);
    } finally {
        button.disabled = false;
    }
};
