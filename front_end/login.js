
const $ = selector => document.querySelector(selector);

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
            "http://127.0.0.1:5001/api/doctors/login",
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

// Registration is not connected in this version
$("#upForm").onsubmit = event => {
    event.preventDefault();

    say(
        $("#s1Msg"),
        "Doctor registration is not connected yet."
    );
};

$("#toIn").onclick = () => tab("in");

if (window.location.hash === "#up") {
    tab("up");
}
