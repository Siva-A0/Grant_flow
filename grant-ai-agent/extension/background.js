/**
 * background.js – Service Worker for GrantFlow AI Extension
 * ----------------------------------------------------------
 * Handles messages from the popup and coordinates with content scripts.
 */

const API_BASE = "http://localhost:5000";

// ── Message handler ───────────────────────────────────────────────────────────
chrome.runtime.onMessage.addListener((message, sender, sendResponse) => {

    if (message.type === "TRIGGER_AUTOFILL") {
        // Popup asked us to trigger autofill in the active tab
        chrome.tabs.query({ active: true, currentWindow: true }, (tabs) => {
            if (!tabs[0]) {
                sendResponse({ success: false, error: "No active tab found." });
                return;
            }

            // content.js is already declared in manifest content_scripts.
            chrome.tabs.sendMessage(tabs[0].id, { type: "START_AUTOFILL" }, (resp) => {
                if (!chrome.runtime.lastError) {
                    sendResponse(resp || { success: true });
                    return;
                }

                // Fallback only when there is no receiver in this tab.
                chrome.scripting.executeScript({
                    target: { tabId: tabs[0].id },
                    files: ["content.js"],
                }).then(() => {
                    chrome.tabs.sendMessage(tabs[0].id, { type: "START_AUTOFILL" }, (resp2) => {
                        if (chrome.runtime.lastError) {
                            sendResponse({ success: false, error: chrome.runtime.lastError.message });
                        } else {
                            sendResponse(resp2 || { success: true });
                        }
                    });
                }).catch((err) => {
                    sendResponse({ success: false, error: err.message });
                });
            });
        });

        return true; // keep message channel open for async response
    }

    if (message.type === "API_FETCH") {
        const path = message.path || "";
        const method = message.method || "GET";
        const body = message.body;

        fetch(`${API_BASE}${path}`, {
            method,
            headers: { "Content-Type": "application/json" },
            body: body ? JSON.stringify(body) : undefined,
            credentials: "omit",
        }).then(async (resp) => {
            let data = null;
            try {
                data = await resp.json();
            } catch (_) {
                data = null;
            }
            sendResponse({ ok: resp.ok, status: resp.status, data });
        }).catch((err) => {
            sendResponse({ ok: false, status: 0, error: err.message });
        });
        return true;
    }

    if (message.type === "GET_USER_ID") {
        // Content script needs the stored user_id for the /autofill API call
        chrome.storage.local.get(["user_id"], (result) => {
            sendResponse({ user_id: result.user_id || null });
        });
        return true;
    }

    if (message.type === "SET_USER_ID") {
        chrome.storage.local.set({ user_id: message.user_id }, () => {
            sendResponse({ success: true });
        });
        return true;
    }

    if (message.type === "AUTOFILL_STATUS") {
        // Content script is reporting back status — relay to popup if open
        chrome.runtime.sendMessage({ type: "AUTOFILL_STATUS", ...message }).catch(() => { });
        sendResponse({ ok: true });
        return false;
    }
});

// ── On install: open options or dashboard? ────────────────────────────────────
chrome.runtime.onInstalled.addListener((details) => {
    if (details.reason === "install") {
        console.log("[GrantFlow AI] Extension installed. Visit the GrantFlow dashboard to log in.");
    }
});
