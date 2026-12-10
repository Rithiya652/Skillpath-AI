# Architecture

SkillPath AI uses a modular Flask REST backend and a responsive static frontend.

- `db.py` connects to MongoDB and falls back to an in-process mongomock database for demos.
- `utils/auth.py` signs and verifies JWTs.
- `memory/memory_store.py` owns persistent, user-isolated memory CRUD and retrieval.
- `agents/skillpath_agent.py` retrieves relevant memories and uses OpenAI when configured. It has a safe built-in fallback.
- Frontend JavaScript calls documented REST endpoints and maintains the JWT in browser local storage.

Persistent collections include users, student_profiles, conversations, session_history, learning_roadmaps, daily_tasks, assessments, assessment_results, feedback, and user_memories.
