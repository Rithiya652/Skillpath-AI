# SkillPath AI API

Flask API, served with the frontend at `http://127.0.0.1:5000`. Protected endpoints require `Authorization: Bearer <JWT>`.

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/api/auth/register` | Register student |
| POST | `/api/auth/login` | Login |
| POST | `/api/auth/demo` | Create a demo-user session |
| POST | `/api/auth/logout` | Logout |
| GET | `/api/auth/me` | Current user and profile |
| POST | `/api/profile/onboarding` | Create or update onboarding profile |
| GET, PUT | `/api/profile` | Read or update profile |
| POST | `/api/assistant/chat` | Send chat message |
| GET | `/api/assistant/history` | Retrieve chat history |
| POST | `/api/roadmap/generate` | Generate personalized roadmap |
| GET, PUT | `/api/roadmap` | Read or update roadmap |
| GET, POST | `/api/tasks` | List or create tasks |
| POST | `/api/tasks/generate` | Create idempotent daily tasks adapted to roadmap and feedback |
| PUT, DELETE | `/api/tasks/{task_id}` | Update or delete task |
| POST | `/api/assessment/start` | Start quiz |
| POST | `/api/assessment/submit` | Submit answers |
| GET | `/api/assessment/results` | Assessment history |
| POST | `/api/feedback` | Submit feedback |
| GET | `/api/feedback/history` | Feedback history |
| GET, POST | `/api/memory` | List or create memory |
| PUT, DELETE | `/api/memory/{memory_id}` | Update or delete memory |
| POST | `/api/demo/session` | Capture Session 1 or Session 5 snapshot |
| GET | `/api/demo/sessions` | Session snapshots |
| GET | `/api/demo/comparison` | Compare saved Session 1 and Session 5 progress and adaptations |
| GET | `/api/health` | API and database mode |

OpenAI chat responses return a `provider` value of `openai` or `local-fallback`; the fallback is used when no OpenAI API key is configured or a request fails.
