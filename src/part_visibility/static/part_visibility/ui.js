const PART_VISIBILITY_URL = "/plugin/part-visibility/";
let websiteChangesPending = false;
let websiteSyncInFlight = false;

export function openPartVisibility() {
    window.location.assign(PART_VISIBILITY_URL);
}

export function renderVisibilityShortcut(target, context) {
    if (!target) {
        return;
    }

    const link = document.createElement("a");
    link.href = PART_VISIBILITY_URL;
    link.textContent = "Website Parts";
    link.title = "Open Website Parts";
    link.setAttribute("aria-label", "Open Website Parts");
    link.style.display = "flex";
    link.style.alignItems = "center";
    link.style.justifyContent = "center";
    link.style.boxSizing = "border-box";
    link.style.width = "100%";
    link.style.maxWidth = "100%";
    link.style.height = "100%";
    link.style.minHeight = "44px";
    link.style.padding = "0.45rem";
    link.style.borderRadius = "0.35rem";
    link.style.background = "#1971c2";
    link.style.color = "#fff";
    link.style.fontSize = "0.875rem";
    link.style.fontWeight = "600";
    link.style.lineHeight = "1.2";
    link.style.textAlign = "center";
    link.style.textDecoration = "none";
    link.style.whiteSpace = "nowrap";

    void context;
    target.innerHTML = "";
    target.style.height = "100%";
    target.appendChild(link);
}

function setRowState(row, active) {
    row.dataset.active = active ? "1" : "0";

    const badge = row.querySelector("[data-state-badge]");
    if (badge) {
        badge.classList.toggle("shown", active);
        badge.classList.toggle("hidden-state", !active);
        badge.textContent = active ? "Shown" : "Hidden";
    }

    const button = row.querySelector("[data-toggle-button]");
    const input = row.querySelector('input[name="active"]');
    if (button) {
        button.classList.toggle("is-active", active);
        button.setAttribute("aria-pressed", active ? "true" : "false");
        button.setAttribute(
            "aria-label",
            active ? "Hide this part from the website" : "Show this part on the website"
        );
        const primary = button.querySelector("[data-toggle-primary]");
        const secondary = button.querySelector("[data-toggle-secondary]");
        if (primary) {
            primary.textContent = active ? "Shown on website" : "Hidden from website";
        }
        if (secondary) {
            secondary.textContent = active ? "Click to hide" : "Click to show";
        }
    }
    if (input) {
        input.value = active ? "0" : "1";
    }
}

function updateSummary(previous, active) {
    if (previous === active) {
        return;
    }
    const shown = document.querySelector("[data-summary-shown]");
    const hidden = document.querySelector("[data-summary-hidden]");
    if (!shown || !hidden) {
        return;
    }
    const shownValue = Number(shown.textContent) + (active ? 1 : -1);
    const hiddenValue = Number(hidden.textContent) + (active ? -1 : 1);
    shown.textContent = String(Math.max(0, shownValue));
    hidden.textContent = String(Math.max(0, hiddenValue));
}

function showToast(message, failed) {
    const toast = document.querySelector("[data-toast]");
    if (!toast) {
        return;
    }
    toast.textContent = message;
    toast.classList.toggle("error", Boolean(failed));
    toast.hidden = false;
    window.clearTimeout(showToast.timer);
    showToast.timer = window.setTimeout(() => {
        toast.hidden = true;
    }, 4200);
}

function markWebsiteSyncNeeded() {
    websiteChangesPending = true;
    const button = document.querySelector("[data-sync-button]");
    const secondary = button ? button.querySelector("[data-sync-secondary]") : null;
    if (secondary && !button.classList.contains("is-saving")) {
        secondary.textContent = "Changes are waiting to be published";
    }
}

function resetSyncButton(button, primaryText, secondaryText) {
    button.disabled = false;
    button.classList.remove("is-saving");
    const primary = button.querySelector("[data-sync-primary]");
    const secondary = button.querySelector("[data-sync-secondary]");
    if (primary) {
        primary.textContent = primaryText;
    }
    if (secondary) {
        secondary.textContent = secondaryText;
    }
}

async function submitWebsiteSync(form) {
    const button = form.querySelector("[data-sync-button]");
    if (!button || button.disabled || websiteSyncInFlight) {
        return;
    }

    const primary = button.querySelector("[data-sync-primary]");
    const secondary = button.querySelector("[data-sync-secondary]");
    const primaryText = primary ? primary.textContent : "Sync to Website";
    const secondaryText = "Publish the latest active-part catalog now";

    websiteSyncInFlight = true;
    button.disabled = true;
    button.classList.add("is-saving");
    if (primary) {
        primary.textContent = "Starting Sync";
    }
    if (secondary) {
        secondary.textContent = "Sending the request securely to AWS";
    }

    try {
        const response = await window.fetch(form.action, {
            method: "POST",
            body: new FormData(form),
            credentials: "same-origin",
            keepalive: true,
            headers: {"Accept": "application/json"}
        });
        const payload = await response.json().catch(() => ({}));
        if (!response.ok) {
            throw new Error(payload.error || "The website sync could not be queued.");
        }

        websiteChangesPending = false;
        if (primary) {
            primary.textContent = "Sync Queued";
        }
        if (secondary) {
            secondary.textContent = "The website should update shortly";
        }
        showToast(payload.message || "Website sync queued.", false);

        const cooldown = Math.max(1, Number(payload.cooldown_seconds) || 60);
        window.setTimeout(() => {
            resetSyncButton(button, primaryText, secondaryText);
        }, cooldown * 1000);
    } catch (error) {
        resetSyncButton(button, primaryText, secondaryText);
        showToast(error.message || "The website sync could not be queued.", true);
    } finally {
        websiteSyncInFlight = false;
    }
}

function queueWebsiteSyncOnLeave(form) {
    if (
        !form ||
        form.dataset.syncConfigured !== "1" ||
        !window.FormData ||
        !websiteChangesPending ||
        websiteSyncInFlight
    ) {
        return;
    }

    const payload = new FormData(form);
    payload.set("reason", "page-leave");

    if (navigator.sendBeacon) {
        try {
            if (navigator.sendBeacon(form.action, payload)) {
                websiteChangesPending = false;
                return;
            }
        } catch (error) {
            void error;
        }
    }

    if (window.fetch) {
        websiteChangesPending = false;
        window.fetch(form.action, {
            method: "POST",
            body: payload,
            credentials: "same-origin",
            keepalive: true
        }).catch(() => {});
    }
}

async function submitToggle(form) {
    const row = form.closest("[data-part-row]");
    const button = form.querySelector("[data-toggle-button]");
    if (!row || !button || button.disabled) {
        return;
    }

    const previous = row.dataset.active === "1";
    button.disabled = true;
    button.classList.add("is-saving");

    try {
        const response = await window.fetch(form.action, {
            method: "POST",
            body: new FormData(form),
            credentials: "same-origin",
            headers: {"Accept": "application/json"}
        });
        const payload = await response.json().catch(() => ({}));
        if (!response.ok) {
            throw new Error(payload.error || "The part could not be updated.");
        }
        const active = Boolean(payload.active);
        setRowState(row, active);
        updateSummary(previous, active);
        markWebsiteSyncNeeded();
        showToast(payload.message || "Website visibility updated.", false);
    } catch (error) {
        setRowState(row, previous);
        showToast(error.message || "The part could not be updated.", true);
    } finally {
        button.disabled = false;
        button.classList.remove("is-saving");
    }
}

function openImage(button) {
    const dialog = document.querySelector("[data-image-dialog]");
    const image = dialog ? dialog.querySelector("img") : null;
    const caption = dialog ? dialog.querySelector("[data-image-caption]") : null;
    if (!dialog || !image || typeof dialog.showModal !== "function") {
        window.open(button.dataset.fullImage, "_blank", "noopener");
        return;
    }
    image.src = button.dataset.fullImage;
    image.alt = button.dataset.imageAlt || "Part image";
    if (caption) {
        caption.textContent = button.dataset.imageAlt || "Part image";
    }
    dialog.showModal();
}

function initializePartVisibility() {
    const page = document.querySelector("[data-part-visibility-page]");
    if (!page) {
        return;
    }

    page.addEventListener("submit", (event) => {
        const syncForm = event.target.closest("[data-sync-form]");
        if (syncForm && window.fetch && window.FormData) {
            event.preventDefault();
            submitWebsiteSync(syncForm);
            return;
        }

        const form = event.target.closest("[data-toggle-form]");
        if (!form || !window.fetch || !window.FormData) {
            return;
        }
        event.preventDefault();
        submitToggle(form);
    });

    page.addEventListener("click", (event) => {
        const imageButton = event.target.closest("[data-image-button]");
        if (imageButton) {
            openImage(imageButton);
        }
        const closeButton = event.target.closest("[data-dialog-close]");
        if (closeButton) {
            closeButton.closest("dialog").close();
        }
    });

    const dialog = document.querySelector("[data-image-dialog]");
    if (dialog) {
        dialog.addEventListener("click", (event) => {
            if (event.target === dialog) {
                dialog.close();
            }
        });
    }

    const syncForm = document.querySelector("[data-sync-form]");
    window.addEventListener("pagehide", () => queueWebsiteSyncOnLeave(syncForm));
    document.addEventListener("visibilitychange", () => {
        if (document.visibilityState === "hidden") {
            queueWebsiteSyncOnLeave(syncForm);
        }
    });
}

if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", initializePartVisibility);
} else {
    initializePartVisibility();
}
