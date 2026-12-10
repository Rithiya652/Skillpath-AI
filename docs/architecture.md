# Architecture

The application is a Flask web app. Flask serves the static HTML/CSS/JavaScript frontend and the JSON API on port 5000.

- `backend/app.py` defines API routes, JWT-protected user data, and static frontend hosting.
- `backend/db.py` configures MongoDB persistence and falls back to isolated in-memory demo storage when MongoDB is unreachable.
- `backend/utils/auth.py` implements JWT authentication; passwords are hashed with bcrypt.
- `backend/agents/skillpath_agent.py` uses OpenAI when configured and includes a labeled local guidance fallback. Both paths use the learner profile and persistent user memories.
- `backend/memory/memory_store.py` stores and retrieves user-scoped goals, preferences, assessment results, and progress.
- `frontend/index.html`, `frontend/js/app.js`, and `frontend/css/style.css` provide the interface. Chart.js renders persisted assessment scores when its CDN asset is available.

MongoDB collections used: `users`, `student_profiles`, `conversations`, `session_history`, `learning_roadmaps`, `daily_tasks`, `assessment_results`, `feedback`, and `user_memories`.

Session snapshots are saved per user for Session 1 and Session 5. The comparison reports memory and feedback changes alongside completed tasks and assessment scores.
