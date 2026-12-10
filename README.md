# SkillPath AI

SkillPath AI is a full-stack learning and placement sidekick built with Flask, MongoDB, JavaScript, HTML, CSS, and Bootstrap-compatible custom UI components.

## Features

- JWT authentication and bcrypt password hashing
- Student onboarding and personalized roadmaps
- AI chat with optional OpenAI integration
- Persistent MongoDB memories that are isolated per user
- Daily tasks, quizzes, feedback, adaptive recommendations
- Session 1 vs Session 5 behavioral comparison
- MongoDB fallback for local demos

## Run locally

```powershell
cd backend
py -m pip install -r requirements.txt
Copy-Item ..\.env.example ..\.env
py app.py
```

Open `http://127.0.0.1:5000`.

MongoDB is optional. If no server is available, the app transparently uses `mongomock` and labels itself in demo-memory mode. Set `OPENAI_API_KEY` for live LLM responses; otherwise the app uses safe built-in guidance.

## Tests

```powershell
cd backend
py -m pytest -q
```

## API documentation

See `docs/API.md`.
