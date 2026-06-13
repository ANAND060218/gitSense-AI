# gitSense AI 🚀

### *AI-Powered Repository Security & Project Orchestration Agent*

gitSense AI is an intelligent repository manager and technical coordinator. By combining the **Google Gemini API** (via the new `google-genai` SDK) and the **GitHub API** (via `PyGithub`), gitSense AI monitors developer activities, performs local security audits, tracks milestone progression against roadmaps, and automates task assignment workflows through an interactive web-based console.

---

## 🌟 Key Features

* **AI PM Dashboard**: Group commits, PRs, and issues into logical accomplishments and track percentage progress against your `roadmap.md` milestones.
* **Privacy-First Local Scrubber**: Automatically redacts API keys, passwords, database strings, and private keys locally before sending diffs to external LLM clients.
* **Vulnerability & Architecture Scanner**: Scans commit history and diff payloads for structural defects (e.g. SQL injection concatenations, insecure defaults) and security hazards.
* **Smart Issue Auto-Assignment**: Evaluates open issues, compares them to past commit logs to determine developer ownership by folder, and recommends the best developer for assignment.
* **Interactive Agent Chat Console**: Query the agent about project status, request code improvements, or auto-generate Mermaid workflow diagrams.
* **One-Click GitHub Actions**: Dispatch issue assignments directly to GitHub with a single click from the web UI.

---

## 📐 Architecture Flow

```mermaid
graph TD
    A[Local Code Repository] -->|Fetch Diffs/Commits| B[Git Scrubber]
    B -->|Redact Credentials| C[Clean Context]
    C -->|Analyze roadmap.md| D[Gemini LLM]
    D -->|Structured Output| E[gitSense AI Dashboard]
    E -->|Interactive Chat Console| F[Assign tasks & Trigger Github API]
    F -->|Webhook / API| A
    style B fill:#8a2be2,stroke:#fff,stroke-width:2px,color:#fff
    style D fill:#3b82f6,stroke:#fff,stroke-width:2px,color:#fff
    style E fill:#10b981,stroke:#fff,stroke-width:2px,color:#fff
```

---

## 🛠️ Technology Stack

* **Backend**: Python 3.10+, Flask, Pydantic, python-dotenv
* **AI Engine**: Google GenAI SDK (`google-genai`), Gemini 2.0 / 1.5 Flash
* **GitHub Integration**: PyGithub REST API client
* **Frontend**: HTML5, Vanilla CSS3 (modern glassmorphic design), JavaScript (ES6+), Mermaid.js

---

## 🚀 Installation & Setup

### 1. Clone the Repository
```bash
git clone https://github.com/ANAND060218/gitSense-AI.git
cd gitSense-AI
```

### 2. Configure Environment Variables
Create a `.env` file in the root directory:
```env
GITHUB_TOKEN=your_github_personal_access_token
GEMINI_API_KEY=your_gemini_api_key
SENTINEL_REPOS=owner/repo1,owner/repo2
```

### 3. Install Dependencies
```bash
pip install -r requirements.txt
```

### 4. Run the Server
```bash
python app.py
```
Open your browser and navigate to `http://127.0.0.1:5000` to access the dashboard settings and execute analysis.
