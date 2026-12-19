
const $ = s => document.querySelector(s);

function tab(t) {
    document.querySelectorAll("[data-t]").forEach(b =>
        b.setAttribute("aria-selected", b.dataset.t === t)
    );

    $("#inForm").hidden = t !== "in";
    $("#upForm").hidden = t !== "up";
    $("#done").hidden = true;
    document.querySelector(".tabs").hidden = false;
}

document.querySelectorAll("[data-t]").forEach(b => {
    b.onclick = () => tab(b.dataset.t);
});

document.querySelectorAll(".show").forEach(b => {
    b.onclick = () => {
        const i = $("#" + b.dataset.for);
        i.type = i.type === "password" ? "text" : "password";
        b.textContent = i.type === "password" ? "Show" : "Hide";
    };
});

const say = (el, t, ok) => {
    el.className = "msg" + (ok ? " good" : " err");
    el.textContent = t;
};

// DOCTOR LOGIN
$("#inForm").onsubmit = async e => {
    e.preventDefault();

    const id = $("#liId").value.trim();
    const password = $("#liPw").value;

    if (!id || !password) {
        return say($("#inMsg"), "Enter your Doctor ID and password.");
    }

    const button = $("#inForm").querySelector('[type="submit"]');
    button.disabled = true;

    try {
        const response = await fetch(
            "http://127.0.0.1:5001/api/doctors/login",
            {
                method: "POST",
                headers: {
                    "Content-Type": "application/json"
                },
                body: JSON.stringify({
                    login_id: id,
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
            location.href = "patient.html";
        }, 500);

    } catch (error) {
        say($("#inMsg"), error.message || "Unable to connect to server.");
    } finally {
        button.disabled = false;
    }
};

// SIGNUP: temporarily disabled until registration is connected
$("#next").onclick = () => {
    say($("#s1Msg"), "Doctor registration will be connected separately.");
};

$("#upForm").onsubmit = e => {
    e.preventDefault();
    say($("#s2Msg"), "Registration is not connected yet.");
};

$("#toIn").onclick = () => tab("in");

if (location.hash === "#up") {
    tab("up");
}
