const settingsForm = document.getElementById("settings-form");
const groupsContainer = document.getElementById("settings-groups");
const statusElement = document.getElementById("settings-status");

const SELECT_OPTIONS = {
    PROVIDER: ["ollama", "lmstudio", "cloud"],
    EMBEDDING_PROVIDER: ["ollama", "lmstudio", "cloud"],
    LOG_LEVEL: ["DEBUG", "INFO", "WARNING", "ERROR"]
};


// Your simple show/hide — also flips the button label
function toggleVisibility(id) {
    const input = document.getElementById(id);
    input.type = input.type === "password" ? "text" : "password";

    const button = input.closest(".config-field").querySelector(".show-button");
    if (button) {
        button.textContent = input.type === "password" ? "Show" : "Hide";
    }
}


// Build the collapsible sections from the API response
function renderSettings(groups) {
    groupsContainer.innerHTML = "";

    groups.forEach((group, index) => {
        const section = document.createElement("details");
        section.className = "config-section";
        if (index === 0) {
            section.open = true;
        }

        const summary = document.createElement("summary");
        summary.className = "summary-size";
        summary.textContent = group.name;
        section.appendChild(summary);

        for (const setting of group.settings) {
            section.appendChild(buildField(setting));
        }

        groupsContainer.appendChild(section);
    });
}


// One label + helper text + input (plus a Show button for secrets)
function buildField(setting) {
    const field = document.createElement("div");
    field.className = "config-field";

    const label = document.createElement("label");
    label.htmlFor = setting.key;
    label.textContent = setting.key.replaceAll("_", " ");

    const help = document.createElement("small");
    help.className = "helper-text";
    help.textContent = setting.help;

    let input;

    if (setting.type === "textarea") {
        input = document.createElement("textarea");
        input.rows = 5;
    } else if (SELECT_OPTIONS[setting.key]) {
        input = document.createElement("select");
        for (const option of SELECT_OPTIONS[setting.key]) {
            const element = document.createElement("option");
            element.value = option;
            element.textContent = option;
            input.appendChild(element);
        }
    } else {
        input = document.createElement("input");
        input.type = setting.secret ? "password" : "text";
    }

    input.id = setting.key;
    input.name = setting.key;
    input.value = setting.value;

    field.append(label, help, input);

    // Small show/hide button, only for secret keys
    if (setting.secret) {
        const toggleContainer = document.createElement("div");
        toggleContainer.className = "toggle-container";

        const button = document.createElement("button");
        button.type = "button";
        button.className = "show-button";
        button.textContent = "Show";
        button.addEventListener("click", () => toggleVisibility(setting.key));

        const text = document.createElement("span");
        text.className = "toggle-text";
        text.textContent = "Hidden by default";

        toggleContainer.append(button, text);
        field.appendChild(toggleContainer);
    }

    return field;
}


// Load current .env values on page load
fetch("/api/settings/")
    .then(response => {
        if (!response.ok) throw new Error("Could not load settings.");
        return response.json();
    })
    .then(data => renderSettings(data.groups))
    .catch(error => {
        groupsContainer.innerHTML = "";
        groupsContainer.textContent = error.message;
    });


// Save settings back to .env
settingsForm.addEventListener("submit", async (event) => {
    event.preventDefault();

    statusElement.textContent = "Saving...";
    statusElement.className = "settings-status";

    const updates = {};
    for (const input of settingsForm.querySelectorAll("input[name], select, textarea")) {
        if (input.type === "checkbox") continue;
        updates[input.name] = input.value;
    }

    try {
        const response = await fetch("/api/settings/", {
            method: "PUT",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(updates)
        });

        const result = await response.json();
        if (!response.ok) throw new Error(result.detail || "Save failed.");

        statusElement.textContent = "Saved. Restart the server to apply.";
        statusElement.className = "settings-status success";

    } catch (error) {
        statusElement.textContent = error.message;
        statusElement.className = "settings-status error";
    }
});