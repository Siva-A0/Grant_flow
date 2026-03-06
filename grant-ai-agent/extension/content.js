/**
 * content.js - GrantFlow AI Form Autofill Content Script
 * ------------------------------------------------------
 * Works across many grant sites by:
 *  1) Extracting labels from multiple sources
 *  2) Supporting standard + custom text controls
 *  3) Retrying once for dynamically-rendered forms
 */

var BACKEND = "http://localhost:5000";

var NARRATIVE_KEYWORDS = [
    "describe", "description", "mission", "impact", "explain", "purpose",
    "vision", "goal", "objective", "background", "overview", "summary",
    "tell us", "how will", "what is your", "project", "experience", "motivation"
];

function normalizeLabel(text) {
    return (text || "")
        .toLowerCase()
        .replace(/[\r\n\t]+/g, " ")
        .replace(/[^\w\s]/g, " ")
        .replace(/\s+/g, " ")
        .trim();
}

function sanitizeLabel(text) {
    return (text || "")
        .replace(/\*/g, "")
        .replace(/\s+/g, " ")
        .trim();
}

function isVisible(el) {
    if (!el) return false;
    const style = window.getComputedStyle(el);
    if (style.display === "none" || style.visibility === "hidden" || style.opacity === "0") return false;
    if (el.getClientRects().length === 0) return false;
    return true;
}

function textFromAriaLabelledBy(el) {
    const idref = el.getAttribute("aria-labelledby");
    if (!idref) return "";
    return idref
        .split(/\s+/)
        .map(id => document.getElementById(id))
        .filter(Boolean)
        .map(node => (node.textContent || "").trim())
        .filter(Boolean)
        .join(" ")
        .trim();
}

function nearestQuestionText(el) {
    const container = el.closest("[role='listitem'], .freebirdFormviewerViewNumberedItemContainer, .field, .form-group, .question, .input-group, .gfield, li");
    if (container) {
        const candidates = container.querySelectorAll("legend, h1, h2, h3, h4, label, [role='heading'], .question-title, .gfield_label, .freebirdFormviewerComponentsQuestionBaseTitle");
        for (const c of candidates) {
            const t = sanitizeLabel(c.textContent || "");
            if (t && t.length > 2) return t;
        }
    }

    let prev = el.previousElementSibling;
    let hops = 0;
    while (prev && hops < 3) {
        const t = sanitizeLabel(prev.textContent || "");
        if (t && t.length > 2) return t;
        prev = prev.previousElementSibling;
        hops++;
    }

    return "";
}

function getFieldLabel(el) {
    if (el.id) {
        const label = document.querySelector(`label[for="${el.id}"]`);
        if (label && label.textContent.trim()) return sanitizeLabel(label.textContent);
    }

    const parentLabel = el.closest("label");
    if (parentLabel) {
        const text = sanitizeLabel(parentLabel.textContent.replace(el.value || "", ""));
        if (text) return text;
    }

    const ariaLabelled = textFromAriaLabelledBy(el);
    if (ariaLabelled) return sanitizeLabel(ariaLabelled);

    const ariaLabel = el.getAttribute("aria-label");
    if (ariaLabel) return sanitizeLabel(ariaLabel);

    if (el.placeholder) return sanitizeLabel(el.placeholder);

    const title = el.getAttribute("title");
    if (title) return sanitizeLabel(title);

    const nearest = nearestQuestionText(el);
    if (nearest) return nearest;

    if (el.name) return sanitizeLabel(el.name.replace(/[_-]/g, " "));
    if (el.id) return sanitizeLabel(el.id.replace(/[_-]/g, " "));

    return null;
}

function isEditableCustomTextbox(el) {
    if (!el) return false;
    if (el.matches("div[role='textbox'], [contenteditable='true']")) return true;
    return false;
}

function collectFields() {
    const fields = [];
    const nodes = document.querySelectorAll("input, textarea, select, div[role='textbox'], [contenteditable='true']");

    nodes.forEach(el => {
        if (el.id === "grantflow-toast" || el.closest("#grantflow-toast")) return;
        if (!isVisible(el)) return;

        if (el.tagName === "INPUT") {
            const skipTypes = ["hidden", "submit", "button", "reset", "image", "file", "radio"];
            if (skipTypes.includes((el.type || "").toLowerCase())) return;
        }

        if (el.disabled || el.readOnly) return;
        if (!isEditableCustomTextbox(el) && el.getAttribute("aria-disabled") === "true") return;

        const label = getFieldLabel(el);
        if (!label) return;

        fields.push({ element: el, label });
    });

    return fields;
}

function isNarrativeField(label) {
    const lower = (label || "").toLowerCase();
    return NARRATIVE_KEYWORDS.some(kw => lower.includes(kw));
}

function markFilled(el) {
    try {
        el.setAttribute("data-grantflow-filled", "1");
    } catch (_) { }
}

function isAlreadyFilledByGrantFlow(el) {
    return el.getAttribute("data-grantflow-filled") === "1";
}

function fillField(el, value) {
    if (!value || !el) return;

    const nativeInputValueSetter = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, "value")?.set;
    const nativeTextareaSetter = Object.getOwnPropertyDescriptor(window.HTMLTextAreaElement.prototype, "value")?.set;

    if (el.tagName === "INPUT" && (el.type || "").toLowerCase() === "checkbox") {
        const v = String(value).toLowerCase().trim();
        const shouldCheck = ["yes", "true", "1", "on", "agree", "accepted"].includes(v);
        el.checked = shouldCheck;
        el.dispatchEvent(new Event("input", { bubbles: true }));
        el.dispatchEvent(new Event("change", { bubbles: true }));
        markFilled(el);
        return;
    }

    if (el.tagName === "SELECT") {
        const opts = Array.from(el.options);
        const lv = String(value).toLowerCase();
        const match = opts.find(o =>
            String(o.text).toLowerCase() === lv || String(o.value).toLowerCase() === lv
        ) || opts.find(o =>
            String(o.text).toLowerCase().includes(lv) || lv.includes(String(o.text).toLowerCase())
        );
        if (match) {
            el.value = match.value;
            el.dispatchEvent(new Event("change", { bubbles: true }));
            markFilled(el);
        }
        return;
    }

    if (isEditableCustomTextbox(el)) {
        el.focus();
        if (el.hasAttribute("contenteditable") || el.tagName === "DIV") {
            el.textContent = String(value);
        } else {
            el.value = String(value);
        }
        el.dispatchEvent(new Event("input", { bubbles: true }));
        el.dispatchEvent(new Event("change", { bubbles: true }));
        el.dispatchEvent(new Event("blur", { bubbles: true }));
        markFilled(el);
        return;
    }

    if (el.tagName === "TEXTAREA" && nativeTextareaSetter) {
        nativeTextareaSetter.call(el, value);
    } else if (el.tagName === "INPUT" && nativeInputValueSetter) {
        nativeInputValueSetter.call(el, value);
    } else {
        el.value = value;
    }

    el.dispatchEvent(new Event("input", { bubbles: true }));
    el.dispatchEvent(new Event("change", { bubbles: true }));

    el.style.transition = "background 0.4s";
    el.style.background = "rgba(108, 99, 255, 0.15)";
    setTimeout(() => { el.style.background = ""; }, 2000);
    markFilled(el);
}

function showToast(message, type = "info") {
    const existing = document.getElementById("grantflow-toast");
    if (existing) existing.remove();

    const toast = document.createElement("div");
    toast.id = "grantflow-toast";
    const colors = {
        info: "#6c63ff",
        success: "#22d3a0",
        error: "#f87171",
        loading: "#fbbf24"
    };
    Object.assign(toast.style, {
        position: "fixed",
        bottom: "24px",
        right: "24px",
        background: colors[type] || colors.info,
        color: "#fff",
        padding: "12px 20px",
        borderRadius: "10px",
        fontFamily: "Inter, sans-serif",
        fontSize: "14px",
        fontWeight: "600",
        boxShadow: "0 8px 32px rgba(0,0,0,0.3)",
        zIndex: "999999",
        maxWidth: "320px",
        lineHeight: "1.4",
        transition: "opacity 0.3s",
    });
    toast.textContent = message;
    document.body.appendChild(toast);

    if (type !== "loading") {
        setTimeout(() => {
            toast.style.opacity = "0";
            setTimeout(() => toast.remove(), 400);
        }, 4000);
    }
    return toast;
}

function callBackend(path, body) {
    return new Promise((resolve, reject) => {
        chrome.runtime.sendMessage(
            { type: "API_FETCH", path, method: "POST", body },
            (resp) => {
                if (chrome.runtime.lastError) {
                    reject(new Error(chrome.runtime.lastError.message));
                    return;
                }
                if (!resp) {
                    reject(new Error("No response from background."));
                    return;
                }
                resolve(resp);
            }
        );
    });
}

async function callNarrativeAPI(body) {
    let resp = await callBackend("/generate-answer", body);
    if (resp.ok) return resp;
    return callBackend("/generate_answer", body);
}

function findBestFieldMatch(regularFields, answerField) {
    const target = normalizeLabel(answerField);
    if (!target) return null;

    let match = regularFields.find(f => !isAlreadyFilledByGrantFlow(f.element) && normalizeLabel(f.label) === target);
    if (match) return match;

    match = regularFields.find(f => {
        if (isAlreadyFilledByGrantFlow(f.element)) return false;
        const candidate = normalizeLabel(f.label);
        return candidate.includes(target) || target.includes(candidate);
    });
    if (match) return match;

    const targetTokens = new Set(target.split(" ").filter(Boolean));
    let best = null;
    let bestScore = 0;
    for (const field of regularFields) {
        if (isAlreadyFilledByGrantFlow(field.element)) continue;
        const candidateTokens = new Set(normalizeLabel(field.label).split(" ").filter(Boolean));
        let overlap = 0;
        targetTokens.forEach(t => {
            if (candidateTokens.has(t)) overlap++;
        });
        if (overlap > bestScore) {
            best = field;
            bestScore = overlap;
        }
    }
    return bestScore >= 2 ? best : null;
}

async function doAutofillPass(user_id) {
    const fields = collectFields();
    const narrativeFields = fields.filter(f => isNarrativeField(f.label));
    const regularFields = fields.filter(f => !isNarrativeField(f.label));
    let filledCount = 0;

    if (regularFields.length > 0) {
        try {
            const payload = {
                fields: regularFields.map(f => f.label),
                ...(user_id ? { user_id } : {})
            };
            const resp = await callBackend("/autofill", payload);
            if (resp.ok) {
                const raw = resp.data;
                const answers = Array.isArray(raw)
                    ? raw
                    : Object.entries(raw || {}).map(([field, value]) => ({ field, value }));

                answers.forEach(({ field, value }) => {
                    if (!value) return;
                    const match = findBestFieldMatch(regularFields, field);
                    if (!match) return;
                    fillField(match.element, value);
                    filledCount++;
                });
            }
        } catch (err) {
            console.error("[GrantFlow] Regular autofill error:", err);
        }
    }

    for (const f of narrativeFields) {
        if (isAlreadyFilledByGrantFlow(f.element)) continue;
        try {
            const resp = await callNarrativeAPI({
                question: f.label,
                ...(user_id ? { user_id } : {})
            });
            if (resp.ok) {
                const { answer } = resp.data || {};
                if (answer) {
                    fillField(f.element, answer);
                    filledCount++;
                }
            }
        } catch (err) {
            console.error("[GrantFlow] Narrative answer error:", err);
        }
    }

    return { filledCount, totalFields: fields.length };
}

async function runAutofill() {
    const initialFields = collectFields();
    if (initialFields.length === 0) {
        showToast("No form fields found on this page.", "error");
        return;
    }

    showToast(`Scanning ${initialFields.length} fields...`, "loading");

    let user_id = null;
    try {
        const stored = await new Promise(res => chrome.runtime.sendMessage({ type: "GET_USER_ID" }, res));
        user_id = stored?.user_id || null;
    } catch (_) { }

    let totalFilled = 0;
    const firstPass = await doAutofillPass(user_id);
    totalFilled += firstPass.filledCount;

    // Retry once for dynamically rendered forms.
    await new Promise(res => setTimeout(res, 1200));
    const secondPass = await doAutofillPass(user_id);
    totalFilled += secondPass.filledCount;

    const totalFields = Math.max(firstPass.totalFields, secondPass.totalFields);

    const toast = document.getElementById("grantflow-toast");
    if (toast) toast.remove();

    if (totalFilled > 0) {
        showToast(`Filled ${totalFilled} / ${totalFields} fields!`, "success");
    } else {
        showToast("Could not fill any fields. Check your profile.", "error");
    }

    chrome.runtime.sendMessage({
        type: "AUTOFILL_STATUS",
        filledCount: totalFilled,
        totalFields
    }).catch(() => { });
}

chrome.runtime.onMessage.addListener((message, _sender, sendResponse) => {
    if (message.type === "START_AUTOFILL") {
        runAutofill();
        sendResponse({ success: true, message: "Autofill started." });
    }
    return false;
});
