
const $ = selector => document.querySelector(selector);
const isForwardedPort = location.hostname.endsWith(".devtunnels.ms") &&
    location.hostname.includes("-8000.");
const apiHost = isForwardedPort
    ? location.hostname.replace("-8000.", "-5001.")
    : `${location.hostname || "127.0.0.1"}:5001`;
const API = window.POLYGARD_API_URL ||
    `http${location.protocol === "https:" ? "s" : ""}://` +
    `${apiHost}/api`;

function tab(type) {
    document.querySelectorAll("[data-t]").forEach(button => {
        button.setAttribute("aria-selected", button.dataset.t === type);
    });

    $("#inForm").hidden = type !== "in";
    $("#upForm").hidden = type !== "up";
    $("#done").hidden = true;
}

document.querySelectorAll("[data-t]").forEach(button => {
    button.onclick = () => tab(button.dataset.t);
});

document.querySelectorAll(".show").forEach(button => {
    button.onclick = () => {
        const input = $("#" + button.dataset.for);
        input.type = input.type === "password" ? "text" : "password";
        button.textContent = input.type === "password" ? "Show" : "Hide";
    };
});

function say(element, message, success = false) {
    element.className = "msg" + (success ? " good" : " err");
    element.textContent = message;
}

// Doctor login
$("#inForm").onsubmit = async event => {
    event.preventDefault();

    const loginId = $("#liId").value.trim();
    const password = $("#liPw").value;

    if (!loginId || !password) {
        say($("#inMsg"), "Enter your Doctor ID and password.");
        return;
    }

    const button = $("#inForm").querySelector('[type="submit"]');
    button.disabled = true;

    say($("#inMsg"), "Connecting to server...", true);

    try {
        const response = await fetch(
            `${API}/doctors/login`,
            {
                method: "POST",
                headers: {
                    "Content-Type": "application/json"
                },
                body: JSON.stringify({
                    login_id: loginId,
                    password: password
                })
            }
        );

        const data = await response.json();

        if (!response.ok) {
            throw new Error(data.error || "Login failed.");
        }

        sessionStorage.setItem("polyguardToken", data.token);

        sessionStorage.setItem(
            "polygardDoctor",
            JSON.stringify(data.doctor)
        );

        say($("#inMsg"), "Login successful. Opening dashboard...", true);

        setTimeout(() => {
            window.location.href = "patient.html";
        }, 500);

    } catch (error) {
        say($("#inMsg"), error.message || "Unable to connect to server.");
    } finally {
        button.disabled = false;
    }
};

$("#upForm").onsubmit = async event => {
    event.preventDefault();

    const fullName = $("#suName").value.trim();
    const email = $("#suMail").value.trim();
    const registrationNumber = $("#suLic").value.trim();
    const password = $("#suPw").value;

    if (!fullName || !email || !registrationNumber || !password) {
        say($("#s1Msg"), "Complete all fields before creating your account.");
        return;
    }

    if (password !== $("#suPw2").value) {
        say($("#s1Msg"), "The passwords do not match.");
        return;
    }

    if (password.length < 8) {
        say($("#s1Msg"), "Password must be at least 8 characters.");
        return;
    }

    const button = $("#upForm").querySelector('[type="submit"]');
    button.disabled = true;

    try {
        const response = await fetch(`${API}/doctors/register`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                full_name: fullName,
                email,
                registration_number: registrationNumber,
                password
            })
        });
        const data = await response.json();

        if (!response.ok) {
            throw new Error(data.error || "Registration failed.");
        }

        $("#newId").textContent = data.doctor.registration_number;
        $("#upForm").hidden = true;
        $("#done").hidden = false;
    } catch (error) {
        say($("#s1Msg"), error.message || "Unable to connect to server.");
    } finally {
        button.disabled = false;
    }
};

$("#toIn").onclick = () => {
    $("#done").hidden = true;
    tab("in");
};

if (window.location.hash === "#up") {
    tab("up");
}
