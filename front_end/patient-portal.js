const isForwardedPort = location.hostname.endsWith(".devtunnels.ms") &&
    location.hostname.includes("-8000.");
const apiHost = isForwardedPort
    ? location.hostname.replace("-8000.", "-5001.")
    : `${location.hostname || "127.0.0.1"}:5001`;
const API = window.POLYGARD_API_URL ||
    `http${location.protocol === "https:" ? "s" : ""}://` +
    `${apiHost}/api`;
const $ = selector => document.querySelector(selector);

const accessForm = $("#patientAccessForm");
const accessMessage = $("#patientAccessMsg");
const patientRecord = $("#patientPortalRecord");

function renderList(selector, items, formatItem, emptyMessage) {
    const list = $(selector);
    list.replaceChildren();

    if (!Array.isArray(items) || items.length === 0) {
        const emptyItem = document.createElement("li");
        emptyItem.textContent = emptyMessage;
        list.append(emptyItem);
        return;
    }

    items.forEach(item => {
        const listItem = document.createElement("li");
        listItem.textContent = formatItem(item);
        list.append(listItem);
    });
}

accessForm.onsubmit = async event => {
    event.preventDefault();

    const button = accessForm.querySelector('[type="submit"]');
    button.disabled = true;
    accessMessage.className = "patient-access-message";
    accessMessage.textContent = "Checking the details on file...";

    try {
        const response = await fetch(`${API}/patient-portal/access`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                medical_id: $("#portalMedicalId").value.trim().toUpperCase(),
                phone: $("#portalPhone").value.trim(),
                email: $("#portalEmail").value.trim()
            })
        });
        const data = await response.json().catch(() => ({}));
        if (!response.ok) {
            throw new Error(data.error || "Unable to open the patient record.");
        }
        if (!data.patient) {
            throw new Error("The patient record response was invalid.");
        }

        const patient = data.patient;
        $("#portalPatientName").textContent = patient.name || "Patient record";
        $("#portalPatientMeta").textContent =
            `${patient.age ?? "Age not provided"} years old · ` +
            `${patient.gender || "Gender not provided"} · ` +
            `Medical ID ${patient.medical_id}`;
        renderList(
            "#portalConditions",
            patient.conditions,
            condition => condition.name || "Condition",
            "No conditions are recorded."
        );
        renderList(
            "#portalMedications",
            patient.medications,
            medication => {
                const details = [
                    medication.dosage,
                    medication.frequency
                ].filter(Boolean).join(" · ");
                return `${medication.name || "Medication"}` +
                    `${details ? ` — ${details}` : ""}`;
            },
            "No medications are recorded."
        );

        accessForm.reset();
        accessForm.hidden = true;
        patientRecord.hidden = false;
        accessMessage.className = "patient-access-message";
        accessMessage.textContent =
            "Record opened. Enter all three details again to view another record.";
    } catch (error) {
        accessMessage.className = "patient-access-message err";
        accessMessage.textContent = error.message;
    } finally {
        button.disabled = false;
    }
};

$("#patientAccessAgain").onclick = () => {
    patientRecord.hidden = true;
    accessForm.hidden = false;
    accessForm.reset();
    $("#portalPatientName").textContent = "";
    $("#portalPatientMeta").textContent = "";
    $("#portalConditions").replaceChildren();
    $("#portalMedications").replaceChildren();
    accessMessage.textContent = "";
    accessMessage.className = "patient-access-message";
    $("#portalMedicalId").focus();
};
