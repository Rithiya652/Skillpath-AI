# Testing report

The Flask API tests use pytest and an isolated mongomock database. Coverage includes authentication, onboarding, roadmap generation, task completion, assessments, feedback adaptation, memory CRUD and user isolation, and session comparison.

Run from the backend folder with a local unreachable MongoDB URI to ensure tests cannot connect to a configured Atlas database:

```bat
set MONGODB_URI=mongodb://127.0.0.1:1
set MONGODB_SERVER_SELECTION_TIMEOUT_MS=100
py -m pytest -q
```
