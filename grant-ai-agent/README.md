# GrantFlow AI – Grant Application Automation System

An AI-powered system that automates the full grant application lifecycle:
**discover → match → check eligibility → autofill forms**.

---

## 🗂️ Project Structure

```
grant-ai-agent/
├── backend/              # Python Flask API
│   ├── app.py            # Main Flask app (all routes)
│   ├── database.py       # SQLite setup
│   ├── models.py         # Data access layer
│   ├── grant_engine.py   # Grant matching & ranking
│   ├── eligibility_checker.py
│   ├── ai_engine.py      # Gemini AI integration
│   └── requirements.txt
├── frontend/             # Vanilla HTML/CSS/JS
│   ├── index.html        # Landing page
│   ├── login.html        # Login / Register
│   ├── dashboard.html    # User dashboard
│   ├── profile.html      # Org profile form
│   ├── grants.html       # Grant listing + eligibility
│   ├── styles.css
│   └── app.js
├── extension/            # Chrome Extension (Manifest V3)
│   ├── manifest.json
│   ├── background.js     # Service worker
│   ├── content.js        # Form scanner & autofill
│   ├── popup.html
│   └── popup.js
├── knowledge_base/
│   └── sample_org.json   # Sample org data
└── database/
    └── grants.json       # Grant dataset
```

---

## ⚙️ Setup Instructions

### 1. Install Backend Dependencies

```bash
cd grant-ai-agent/backend
pip install -r requirements.txt
```

### 2. Set Your Gemini API Key

Get a free key at [aistudio.google.com](https://aistudio.google.com).

**Windows PowerShell:**
```powershell
$env:GEMINI_API_KEY = "your-api-key-here"
```

**Or edit `ai_engine.py` line 15 directly:**
```python
GEMINI_API_KEY = "your-api-key-here"
```

### 3. Run the Backend

```bash
cd grant-ai-agent/backend
python app.py
```

Backend runs at **http://localhost:5000**

### 4. Serve the Frontend

Use VS Code Live Server or any HTTP server:

```bash
# Option A: Python HTTP server
cd grant-ai-agent/frontend
python -m http.server 5500

# Option B: VS Code – right-click index.html → Open with Live Server
```

Frontend at **http://localhost:5500**

### 5. Load the Chrome Extension

1. Open Chrome → `chrome://extensions`
2. Enable **Developer Mode** (top right toggle)
3. Click **Load unpacked**
4. Select the `grant-ai-agent/extension/` folder
5. The GrantFlow AI icon appears in your toolbar

---

## 🚀 Usage Flow

1. **Register** at `http://localhost:5500/login.html`
2. **Fill Profile** at `profile.html` – this becomes your AI knowledge base
3. **Browse Grants** at `grants.html` – sorted by AI match score
4. Click **Check Eligibility** to verify fit
5. Click **Apply Now** to open the grant's website
6. Click the **GrantFlow AI extension icon** in Chrome
7. Enter your **User ID** (shown in the URL after login)
8. Click **Auto Fill Grant Application**
9. Watch the form fill itself! ✨

---

## 🔌 API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/register` | Create account |
| POST | `/login` | Authenticate |
| POST | `/logout` | Sign out |
| GET | `/profile` | Get org profile |
| POST | `/profile` | Save org profile |
| GET | `/grants` | Ranked grant list |
| POST | `/eligibility` | Check grant eligibility |
| POST | `/autofill` | AI form field mapping |
| POST | `/generate_answer` | AI narrative answer |
| GET | `/health` | Backend health check |

---

## 🤖 How the AI Works

1. User's organization profile is stored in SQLite + JSON knowledge base
2. When the Chrome extension is activated on a grant page:
   - `content.js` scans all `<input>`, `<textarea>`, `<select>` fields
   - Extracts labels via `<label>`, `aria-label`, `placeholder`, `name`, or `id`
   - Sends field names to `POST /autofill`
3. The backend feeds field names + org profile to **Gemini 1.5 Flash**
4. Gemini returns a JSON mapping of `{field: value}` pairs
5. For narrative fields (containing "describe", "mission", "impact" etc.), `POST /generate_answer` generates a paragraph response
6. The content script fills each DOM field and highlights it

---

## 🛠️ Tech Stack

| Layer | Technology |
|-------|-----------|
| Backend | Python, Flask, Flask-CORS |
| AI | Google Gemini 1.5 Flash |
| Database | SQLite |
| Frontend | HTML5, CSS3, Vanilla JS |
| Extension | Chrome Extension Manifest V3 |

---

## 📝 Notes for Hackathon Judges

- The system is **fully modular** – each Python file has one clear responsibility
- The **grant matching engine** uses a weighted scoring system (sector 3pts, location 2pts, org-type 2pts)
- The **eligibility checker** evaluates 3 criteria and reports a confidence score
- The **Chrome extension** works on ANY grant website (not locked to one domain)
- The frontend is a **dark-mode glassmorphism UI** that looks great in demos
