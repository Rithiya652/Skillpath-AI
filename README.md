# SkillPath AI

SkillPath AI is a personal learning and placement sidekick built with Flask, Python, MongoDB, and OpenAI. The frontend is served by Flask and uses HTML, CSS, and JavaScript.

## What it does

- Asks for context before generating a plan
- Builds a career-focused, assessment-aware learning roadmap
- Generates daily tasks from the roadmap and adapts them to feedback
- Tracks learning activities, assessments, and user feedback
- Saves user-specific memories in MongoDB for future conversations
- Uses OpenAI when an API key is configured; otherwise, it clearly identifies built-in local guidance
- Compares Session 1 and Session 5 snapshots to show how feedback changes later guidance
- Supports email/password accounts

## Requirements

- Python 3.10 or newer
- MongoDB (local or Atlas) for persistent storage
- Node.js/npm only if you want to use the `npm start` convenience command

## Setup

From Command Prompt:

```bat
cd /d "C:\New folder\backend"
py -m pip install -r requirements.txt
copy .env.example .env
```

Edit `backend\.env` and set `MONGODB_URI`, a private `JWT_SECRET`, and `OPENAI_API_KEY` if you want live OpenAI responses. OpenAI is optional; without a key, the app uses built-in guidance. Keep `.env` private and never commit it.

## Run the application

Start from the backend folder:

```bat
npm start
```

If npm is unavailable, use Python directly:

```bat
py app.py
```

Open `http://127.0.0.1:5000`. The Flask server serves both the frontend and API; no separate frontend process is needed. If MongoDB is unreachable, the app uses temporary in-memory demo storage, and that data is lost when the server stops.

## Tests

From the backend folder, run tests with a safe, unreachable local MongoDB URI so the test fixture uses its isolated mock database:

```bat
set MONGODB_URI=mongodb://127.0.0.1:1
set MONGODB_SERVER_SELECTION_TIMEOUT_MS=100
py -m pytest -q
```

See [API reference](docs/API.md) and [architecture](docs/architecture.md).
