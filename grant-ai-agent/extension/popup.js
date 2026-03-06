/**
 * popup.js – GrantFlow AI Extension Popup Logic
 * -----------------------------------------------
 * Handles the popup UI: reading stored user_id, triggering autofill,
 * and displaying status/results back to the user.
 */

const BACKEND = "http://localhost:5000";

// DOM elements
const autofillBtn = document.getElementById("autofill-btn");
const statusText = document.getElementById("status-text");
const progressWrap = document.getElementById("progress-wrap");
const progressFill = document.getElementById("progress-fill");
const progressPct = document.getElementById("progress-pct");
const resultsContainer = document.getElementById("results-container");
const userIdInput = document.getElementById("user-id-input");
const openDashboard = document.getElementById("open-dashboard");

// ── Restore stored user_id ────────────────────────────────────────────────────
chrome.storage.local.get(["user_id"], (result) => {
    if (result.user_id) userIdInput.value = result.user_id;
});

// Save user_id when changed
userIdInput.addEventListener("change", () => {
    const val = parseInt(userIdInput.value);
    if (val) {
        chrome.runtime.sendMessage({ type: "SET_USER_ID", user_id: val });
        setStatus("✅ User ID saved.", "success");
    }
});

// ── UI helpers ────────────────────────────────────────────────────────────────
function setStatus(msg, type = "default") {
    const colors = {
        default: "#9196b5",
        loading: "#fbbf24",
        success: "#22d3a0",
        error: "#f87171",
    };
    statusText.style.color = colors[type] || colors.default;
    statusText.textContent = msg;
}

function showProgress(pct) {
    progressWrap.style.display = "block";
    progressFill.style.width = pct + "%";
    progressPct.textContent = pct + "%";
}

function showResults(filledCount, totalFields) {
    resultsContainer.innerHTML = `
    <div class="result-item">
      <strong>Fields found:</strong> ${totalFields}
    </div>
    <div class="result-item">
      <strong>Fields filled:</strong> ${filledCount}
    </div>
    <div class="result-item" style="border-color:${filledCount > 0 ? '#22d3a0' : '#f87171'};">
      ${filledCount > 0
            ? `✅ Successfully filled <strong>${filledCount}</strong> field(s)!`
            : "⚠️ No fields could be filled. Check your profile."}
    </div>
  `;
}

// ── Main autofill trigger ─────────────────────────────────────────────────────
autofillBtn.addEventListener("click", async () => {
    // Save user ID first if entered
    const uid = parseInt(userIdInput.value);
    if (uid) {
        await new Promise(res => chrome.runtime.sendMessage({ type: "SET_USER_ID", user_id: uid }, res));
    }

    autofillBtn.disabled = true;
    autofillBtn.textContent = "⏳ Working…";
    setStatus("Injecting autofill into the page…", "loading");
    showProgress(10);
    resultsContainer.innerHTML = "";

    try {
        // Check backend is reachable first
        setStatus("Checking backend connection…", "loading");
        showProgress(20);

        let backendOk = false;
        try {
            const health = await fetch(`${BACKEND}/health`, { signal: AbortSignal.timeout(3000) });
            backendOk = health.ok;
        } catch (_) { }

        if (!backendOk) {
            setStatus("❌ Cannot reach backend. Is it running on port 5000?", "error");
            showProgress(0);
            autofillBtn.disabled = false;
            autofillBtn.textContent = "✨ Auto Fill Grant Application";
            return;
        }

        showProgress(40);
        setStatus("Scanning form fields…", "loading");

        // Send trigger to background → content script
        chrome.runtime.sendMessage({ type: "TRIGGER_AUTOFILL" }, (response) => {
            if (chrome.runtime.lastError) {
                setStatus("Error: " + chrome.runtime.lastError.message, "error");
                showProgress(0);
                autofillBtn.disabled = false;
                autofillBtn.textContent = "✨ Auto Fill Grant Application";
                return;
            }

            showProgress(70);
            setStatus("Sending fields to AI engine…", "loading");
        });

    } catch (err) {
        setStatus("Error: " + err.message, "error");
        showProgress(0);
        autofillBtn.disabled = false;
        autofillBtn.textContent = "✨ Auto Fill Grant Application";
    }
});

// ── Listen for status updates from content script ─────────────────────────────
chrome.runtime.onMessage.addListener((message) => {
    if (message.type === "AUTOFILL_STATUS") {
        showProgress(100);
        const { filledCount, totalFields } = message;

        if (filledCount > 0) {
            setStatus(`✅ Done! Filled ${filledCount} of ${totalFields} fields.`, "success");
        } else {
            setStatus("⚠️ Form scanned but no fields matched. Check your profile.", "error");
        }

        showResults(filledCount || 0, totalFields || 0);
        autofillBtn.disabled = false;
        autofillBtn.textContent = "✨ Auto Fill Grant Application";
    }
});

// ── Open dashboard ────────────────────────────────────────────────────────────
openDashboard.addEventListener("click", () => {
    chrome.tabs.create({ url: "http://localhost:5500/dashboard.html" });
});
