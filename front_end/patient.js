
const isForwardedPort = location.hostname.endsWith(".devtunnels.ms") &&
    location.hostname.includes("-8000.");
const apiHost = isForwardedPort
    ? location.hostname.replace("-8000.", "-5001.")
    : `${location.hostname || "127.0.0.1"}:5001`;
const API = window.POLYGARD_API_URL ||
    `http${location.protocol === "https:" ? "s" : ""}://` +
    `${apiHost}/api`;

const $ = selector => document.querySelector(selector);

const token = sessionStorage.getItem("polyguardToken");
const doctor = JSON.parse(
    sessionStorage.getItem("polygardDoctor") || "null"
);

let currentPatient = null;
let currentMedicalId = "";

function selectPageTab(name) {
    document.querySelectorAll("[data-page-tab]").forEach(tab => {
        const selected = tab.dataset.pageTab === name;
        tab.setAttribute("aria-selected", selected);
    });

    $("#lookupView").hidden = name !== "lookup";
    $("#newPatientView").hidden = name !== "add-patient";
}

document.querySelectorAll("[data-page-tab]").forEach(tab => {
    tab.onclick = () => selectPageTab(tab.dataset.pageTab);
});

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

$("#patientForm").onsubmit = async event => {
    event.preventDefault();

    const name = $("#newPatientName").value.trim();
    const ageValue = $("#newPatientAge").value.trim();
    const age = Number(ageValue);
    const gender = $("#newPatientGender").value || null;
    const phone = $("#newPatientPhone").value.trim() || null;
    const email = $("#newPatientEmail").value.trim() || null;

    if (!name || !ageValue || !Number.isInteger(age) || age < 0 || age > 120) {
        showMessage($("#patientFormMsg"), "Enter a name and a whole-number age between 0 and 120.");
        return;
    }

    const button = $("#patientForm").querySelector('[type="submit"]');
    button.disabled = true;

    try {
        const data = await apiRequest("/patients", {
            method: "POST",
            body: JSON.stringify({ name, age, gender, phone, email })
        });

        currentPatient = data.patient;
        currentMedicalId = data.patient.medical_id;
        $("#mid").value = currentMedicalId;
        $("#patientForm").reset();
        selectPageTab("lookup");
        renderPatient();
        showMessage(
            $("#idMsg"),
            `Patient added. Medical ID: ${currentMedicalId}. ` +
                "No email sent yet; share the ID securely.",
            true
        );
        $("#record").scrollIntoView({ behavior: "smooth", block: "start" });
    } catch (error) {
        showMessage($("#patientFormMsg"), error.message);
    } finally {
        button.disabled = false;
    }
};

$("#patientContactForm").onsubmit = async event => {
    event.preventDefault();
    if (!currentPatient) {
        showMessage($("#contactMsg"), "Open a patient record first.");
        return;
    }

    const button = $("#patientContactForm").querySelector('[type="submit"]');
    button.disabled = true;

    try {
        const data = await apiRequest(
            `/patients/${currentPatient.id}/contact`,
            {
                method: "PUT",
                body: JSON.stringify({
                    phone: $("#contactPhone").value.trim(),
                    email: $("#contactEmail").value.trim()
                })
            }
        );
        currentPatient = data.patient;
        renderPatient();
        showMessage(
            $("#contactMsg"),
            "Contact details saved. They are not verified; no email was sent.",
            true
        );
    } catch (error) {
        showMessage($("#contactMsg"), error.message);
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
    $("#contactPhone").value = patient.phone || "";
    $("#contactEmail").value = patient.email || "";
    $("#contactMsg").textContent = "";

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
    $("#notesMsg").textContent = "";
    loadPatientNotes(patient.id);

    // Reports are not yet connected to the backend.
    $("#tab-rep").innerHTML =
        '<p class="empty">Patient reports are not connected yet.</p>';

    loadPatientActivity(patient.id);
    $("#aiReviewWeight").value = "";
    $("#geminiReviewResult").hidden = true;
    $("#geminiReviewMsg").className = "msg";
    $("#geminiReviewMsg").textContent = "No Gemini review has been run.";

    // Analysis is run only when the doctor requests it.
    $("#alertList").innerHTML =
        '<li class="empty">Select “Review with Gemini” to check the saved medicines.</li>';
    $("#assessmentLimitations").hidden = true;
    $("#limitationsList").replaceChildren();
    $("#analysisMsg").className = "msg";
    $("#analysisMsg").textContent = "No assessment has been run.";
}

function renderInteractionFindings(risks, status) {
    const findings = (Array.isArray(risks) ? risks : [])
        .filter(risk => [
            "ddinter_listed_pair",
            "duplicate_active_ingredient"
        ].includes(risk.risk_type));

    if (findings.length) {
        $("#alertList").innerHTML = findings.map(risk => `
            <li>
                <b>${escapeHTML(
                    risk.medications?.join(" + ") || "Medication pair"
                )}</b>
                <span class="lvl">${
                    risk.risk_type === "duplicate_active_ingredient"
                        ? "Possible duplicate ingredient"
                        : `DDInter: ${escapeHTML(
                            risk.ddinter_levels?.join(", ") || "level unavailable"
                        )}${risk.ddinter_level_conflict ? " · source levels differ" : ""}`
                }</span>
            </li>
        `).join("")
        return;
    }

    if (status === "completed") {
        $("#alertList").innerHTML =
            '<li class="empty">No DDInter-listed pair found; this is not an all-clear.</li>';
    } else if (status === "incomplete") {
        $("#alertList").innerHTML =
            '<li class="empty">No listed pair was returned for matched names; some medicines could not be checked.</li>';
    } else if (status === "not_requested") {
        $("#alertList").innerHTML =
            '<li class="empty">No medication pairs were available to check.</li>';
    } else {
        $("#alertList").innerHTML =
            '<li class="empty">No DDInter result is available for this review.</li>';
    }
}

function renderMedicationRiskSection(section, assessmentId, listId) {
    $(assessmentId).textContent = section.assessment;
    const list = $(listId);
    list.replaceChildren();

    if (!section.concerns.length) {
        const item = document.createElement("li");
        item.textContent = "No specific concern identified in this review.";
        list.append(item);
        return;
    }

    section.concerns.forEach(concern => {
        const item = document.createElement("li");
        const medicines = document.createElement("b");
        medicines.textContent = Array.isArray(concern.medications) &&
            concern.medications.length
            ? concern.medications.join(" + ")
            : "Review point";
        item.append(medicines);

        if (Array.isArray(concern.compounds) && concern.compounds.length) {
            const compounds = document.createElement("p");
            compounds.textContent =
                `DDInter-matched compound name (not product verification): ` +
                concern.compounds.join(", ");
            item.append(compounds);
        }

        const description = document.createElement("p");
        description.textContent = concern.concern;
        item.append(description);

        const check = document.createElement("p");
        check.textContent = `Clinician check: ${concern.clinician_check}`;
        item.append(check);
        list.append(item);
    });
}

function renderGeminiReview(data) {
    const review = data.review;
    const sections = [
        review?.general_risks,
        review?.condition_specific_risks
    ];
    const polypharmacy = review?.polypharmacy_assessment;
    const polypharmacyLabels = {
        potential_concern: "Potential concern identified",
        no_specific_concern: "No specific concern identified",
        not_assessable: "No reliable classification",
    };
    if (
        sections.some(section =>
            !section ||
            typeof section.assessment !== "string" ||
            !Array.isArray(section.concerns)
        ) ||
        !polypharmacy ||
        !polypharmacyLabels[polypharmacy.status] ||
        typeof polypharmacy.assessment !== "string" ||
        typeof polypharmacy.clinician_check !== "string"
    ) {
        throw new Error("Gemini returned an invalid review.");
    }

    renderMedicationRiskSection(
        review.general_risks,
        "#geminiGeneralRiskAssessment",
        "#geminiGeneralRisks"
    );
    renderMedicationRiskSection(
        review.condition_specific_risks,
        "#geminiConditionRiskAssessment",
        "#geminiConditionRisks"
    );
    $("#geminiPolypharmacyStatus").textContent =
        polypharmacyLabels[polypharmacy.status];
    $("#geminiPolypharmacyAssessment").textContent =
        polypharmacy.assessment;
    $("#geminiPolypharmacyCheck").textContent =
        `Clinician check: ${polypharmacy.clinician_check}`;
    $("#geminiReviewNotice").textContent =
        `${data.notice || "AI output requires clinician review"} ` +
        `(model: ${data.model || "Gemini"}).`;
    $("#geminiReviewResult").hidden = false;
}

function renderInteractionReport(report) {
    if (!report || typeof report !== "object") {
        throw new Error("DDInter returned an invalid report.");
    }

    const status = report.interaction_check_status || "unavailable";
    renderInteractionFindings(report.potential_risks, status);
    const limitations = [...new Set([
        ...(report.processing_warnings || []),
        ...(report.missing_information || []).map(
            item => `Missing information: ${item}`
        )
    ])];
    const pairCount = Number.isInteger(report.interaction_pair_count)
        ? report.interaction_pair_count
        : 0;
    const findingCount = Number.isInteger(report.interaction_findings_count)
        ? report.interaction_findings_count
        : 0;
    const mappings = Array.isArray(report.ddinter_medication_mappings)
        ? report.ddinter_medication_mappings
        : [];
    const unmatchedCount = mappings.filter(
        mapping => mapping.status !== "matched"
    ).length;

    let statusMessage;
    if (status === "incomplete") {
        statusMessage =
            `DDInter checked ${pairCount} pair(s); ` +
            `${unmatchedCount} medicine(s) could not be matched.`;
    } else if (status === "completed") {
        statusMessage =
            `DDInter checked ${pairCount} pair(s); ` +
            `${findingCount} listed finding(s).`;
    } else if (status === "not_requested") {
        statusMessage = "No current medicines were available to check.";
    } else {
        statusMessage =
            "DDInter check unavailable. Do not treat this as an all-clear.";
    }

    $("#limitationsList").innerHTML = limitations.map(item => `
        <li>${escapeHTML(item)}</li>
    `).join("");
    $("#assessmentLimitations").hidden = limitations.length === 0;
    $("#limitationsSummary").textContent =
        `Additional limitations (${limitations.length})`;

    $("#analysisMsg").className = `msg analysis-status ${status}`;
    $("#analysisMsg").textContent = statusMessage;
}

async function loadPatientActivity(patientId) {
    const timeline = $("#timeline");
    timeline.innerHTML = '<li class="empty">Loading activity history...</li>';

    try {
        const data = await apiRequest(`/patients/${patientId}/activity`);
        if (currentPatient?.id !== patientId) {
            return;
        }

        if (!Array.isArray(data.activity)) {
            throw new Error("The activity history response was invalid.");
        }

        if (!data.activity.length) {
            timeline.innerHTML =
                '<li class="empty">No activity has been recorded yet.</li>';
            return;
        }

        const actionLabels = {
            patient_created: "Patient record created",
            patient_viewed: "Patient record viewed",
            patient_contact_updated: "Patient contact details updated",
            condition_added: "Condition added",
            clinical_note_added: "Clinical note added",
            medication_added: "Medication added",
            medication_removed: "Medication removed",
            analysis_requested: "Medication assessment requested",
            gemini_review_requested: "Gemini medication review requested"
        };

        timeline.innerHTML = data.activity.map(activity => {
            const action = actionLabels[activity.action] ||
                String(activity.action || "Patient record updated")
                    .replace(/_/g, " ");
            const date = new Date(activity.occurred_at);
            const formattedDate = Number.isNaN(date.getTime())
                ? activity.occurred_at
                : date.toLocaleString();

            return `
                <li>
                    <b>${escapeHTML(action)}</b>
                    <span>by ${escapeHTML(activity.doctor_name)}</span>
                    <time datetime="${escapeHTML(activity.occurred_at)}">
                        ${escapeHTML(formattedDate)}
                    </time>
                </li>
            `;
        }).join("");
    } catch (error) {
        if (currentPatient?.id !== patientId) {
            return;
        }
        timeline.innerHTML =
            `<li class="empty">Unable to load activity history: ` +
            `${escapeHTML(error.message)}</li>`;
    }
}

async function loadPatientNotes(patientId) {
    const notesList = $("#notesList");
    notesList.replaceChildren();

    try {
        const data = await apiRequest(`/patients/${patientId}/notes`);
        if (currentPatient?.id !== patientId) {
            return;
        }
        if (!Array.isArray(data.notes)) {
            throw new Error("The clinical notes response was invalid.");
        }
        if (!data.notes.length) {
            const empty = document.createElement("p");
            empty.className = "empty";
            empty.textContent = "No clinical notes have been added.";
            notesList.append(empty);
            return;
        }

        data.notes.forEach(note => {
            const article = document.createElement("article");
            article.className = "clinical-note";

            const content = document.createElement("p");
            content.textContent = note.content;
            article.append(content);

            const metadata = document.createElement("p");
            metadata.className = "clinical-note-meta";
            const date = new Date(note.created_at);
            const formattedDate = Number.isNaN(date.getTime())
                ? note.created_at
                : date.toLocaleString();
            metadata.textContent =
                `Added by ${note.doctor_name} · ${formattedDate}`;
            article.append(metadata);
            notesList.append(article);
        });
    } catch (error) {
        if (currentPatient?.id !== patientId) {
            return;
        }
        const message = document.createElement("p");
        message.className = "empty";
        message.textContent = `Unable to load clinical notes: ${error.message}`;
        notesList.append(message);
    }
}

$("#reviewButton").onclick = async () => {
    if (!currentPatient) {
        showMessage($("#analysisMsg"), "Open a patient record first.");
        return;
    }
    const weightValue = $("#aiReviewWeight").value.trim();
    const weight = weightValue ? Number(weightValue) : null;
    if (
        weight !== null &&
        (!Number.isFinite(weight) || weight < 1 || weight > 500)
    ) {
        showMessage($("#geminiReviewMsg"), "Weight must be between 1 and 500 kg.");
        return;
    }

    const patientId = currentPatient.id;
    const button = $("#reviewButton");
    button.disabled = true;
    $("#alertList").replaceChildren();
    $("#assessmentLimitations").hidden = true;
    $("#geminiReviewResult").hidden = true;
    showMessage(
        $("#analysisMsg"),
        "Checking DDInter and preparing the Gemini review...",
        true
    );
    showMessage($("#geminiReviewMsg"), "Review in progress...", true);

    try {
        const result = await apiRequest(
            `/patients/${patientId}/review`,
            {
                method: "POST",
                body: JSON.stringify({
                    consent: true,
                    weight_kg: weight
                })
            }
        );
        if (currentPatient?.id !== patientId) {
            return;
        }
        renderInteractionReport(result.interaction_report);
        if (result.gemini_status === "completed") {
            renderGeminiReview(result);
            showMessage(
                $("#geminiReviewMsg"),
                "Gemini review complete; clinician review is required.",
                true
            );
        } else {
            showMessage(
                $("#geminiReviewMsg"),
                result.gemini_error || "Gemini review is unavailable."
            );
        }
    } catch (error) {
        showMessage($("#analysisMsg"), error.message);
        showMessage($("#geminiReviewMsg"), "Gemini review was not completed.");
    } finally {
        button.disabled = false;
        if (currentPatient?.id === patientId) {
            await loadPatientActivity(patientId);
        }
    }
};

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
document.querySelectorAll("#recordTabs [role=tab]").forEach(tab => {
    tab.onclick = () => {
        document.querySelectorAll("#recordTabs [role=tab]").forEach(item => {
            item.setAttribute("aria-selected", item === tab);
        });

        document.querySelectorAll(".panel").forEach(panel => {
            panel.hidden = panel.id !== "tab-" + tab.dataset.tab;
        });
    };
});

function updateEntryFields() {
    const type = $("#kind").value;
    const isMedication = type === "med";
    $("#entryDetails").hidden = isMedication;
    $("#text").required = !isMedication;
    $("#medicationFields").hidden = !isMedication;
    $("#entryDetails label").textContent =
        type === "cond" ? "Condition details" : "Clinical note";
    $("#text").placeholder =
        type === "cond" ? "Enter the condition details" : "Enter a clinical note";
}

$("#kind").onchange = updateEntryFields;
updateEntryFields();

$("#addMedicationAction").onclick = () => {
    $("#recordTabs [data-tab=add]").click();
    $("#kind").value = "med";
    updateEntryFields();
    $("#medName").focus();
};

function renderMedicationSuggestions(result) {
    const suggestions = $("#medicationSuggestions");
    const candidateNames = Array.isArray(result.candidate_names)
        ? result.candidate_names
        : [];
    const names = [...new Set(candidateNames)];

    if (result.normalized_name && !names.includes(result.normalized_name)) {
        names.unshift(result.normalized_name);
    }

    suggestions.replaceChildren();
    names.forEach(name => {
        const button = document.createElement("button");
        button.type = "button";
        button.className = "med-suggestion";
        button.textContent = name;
        button.onclick = () => {
            $("#medName").value = name;
            $("#medName").focus();
        };
        suggestions.append(button);
    });
    suggestions.hidden = names.length === 0;

    let message;
    if (result.normalization_status === "unavailable") {
        message = "RxNorm lookup is unavailable. You can enter the name manually.";
    } else if (result.normalization_status === "unmatched") {
        message = "No matching RxNorm name found. Verify the name and enter it manually.";
    } else if (result.normalization_status === "ambiguous") {
        message = "Several possible matches found. Choose the exact product and strength.";
    } else {
        message = `RxNorm match: ${result.normalized_name || result.original_name}. Verify before saving.`;
    }

    $("#medicationMatchMsg").className = "msg";
    $("#medicationMatchMsg").textContent = message;
}

$("#lookupMedication").onclick = async () => {
    const name = $("#medName").value.trim();
    if (!name) {
        showMessage($("#medicationMatchMsg"), "Enter a medicine name to search.");
        return;
    }

    const button = $("#lookupMedication");
    button.disabled = true;
    $("#medicationSuggestions").hidden = true;
    showMessage($("#medicationMatchMsg"), "Searching RxNorm...", true);

    try {
        const result = await apiRequest("/medications/normalize", {
            method: "POST",
            body: JSON.stringify({ name })
        });
        renderMedicationSuggestions(result);
    } catch (error) {
        showMessage($("#medicationMatchMsg"), error.message);
    } finally {
        button.disabled = false;
    }
};

// Add a clinical note, medication, or condition
$("#addForm").onsubmit = async event => {
    event.preventDefault();

    if (!currentPatient) {
        showMessage($("#addMsg"), "Open a patient record first.");
        return;
    }

    const type = $("#kind").value;
    let path;
    let body;

    if (type === "note") {
        const content = $("#text").value.trim();
        if (!content) {
            showMessage($("#addMsg"), "Enter the clinical note first.");
            return;
        }

        path = `/patients/${currentPatient.id}/notes`;
        body = { content };
    } else if (type === "cond") {
        const details = $("#text").value.trim();
        if (!details) {
            showMessage($("#addMsg"), "Enter the condition details first.");
            return;
        }

        path = `/patients/${currentPatient.id}/conditions`;
        body = { name: details };
    } else if (type === "med") {
        const name = $("#medName").value.trim();
        const dosage = $("#medDosage").value.trim();
        const frequency = $("#medFrequency").value.trim();

        if (!name || !dosage || !frequency) {
            showMessage(
                $("#addMsg"),
                "Enter the medicine name, dosage, and frequency."
            );
            return;
        }

        path = `/patients/${currentPatient.id}/medications`;
        body = { name, dosage, frequency };
    }

    const button = $("#addForm").querySelector('[type="submit"]');
    button.disabled = true;

    try {
        const saveResult = await apiRequest(path, {
            method: "POST",
            body: JSON.stringify(body)
        });

        if (type === "note") {
            $("#text").value = "";
            await Promise.all([
                loadPatientNotes(currentPatient.id),
                loadPatientActivity(currentPatient.id)
            ]);
            $("#recordTabs [data-tab=notes]").click();
            showMessage($("#notesMsg"), "Clinical note saved.", true);
            return;
        }

        // Reload the patient record from the database.
        const data = await apiRequest(
            `/patients/medical-id/${encodeURIComponent(currentMedicalId)}`
        );

        currentPatient = data.patient || data;
        renderPatient();

        if (type === "med") {
            $("#medName").value = "";
            $("#medDosage").value = "";
            $("#medFrequency").value = "";
            $("#medicationSuggestions").replaceChildren();
            $("#medicationSuggestions").hidden = true;
            $("#medicationMatchMsg").textContent = "";
            if (saveResult.interaction_report) {
                renderInteractionReport(saveResult.interaction_report);
                const status =
                    saveResult.interaction_report.interaction_check_status;
                const message = status === "unavailable"
                    ? "Medication saved, but the local DDInter check is unavailable."
                    : status === "incomplete"
                        ? "Medication saved; some names could not be matched locally."
                        : "Medication saved and checked against local DDInter data.";
                showMessage($("#addMsg"), message, status !== "unavailable");
            } else {
                showMessage(
                    $("#analysisMsg"),
                    "Medication saved, but no automatic interaction report was returned."
                );
                showMessage($("#addMsg"), "Medication saved.", true);
            }
        } else {
            $("#text").value = "";
            showMessage($("#addMsg"), "Entry saved successfully.", true);
        }
    } catch (error) {
        showMessage($("#addMsg"), error.message);
    } finally {
        button.disabled = false;
    }
};
