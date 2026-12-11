import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import app
from db import database


@pytest.fixture(autouse=True)
def clean_database():
    for name in database.list_collection_names():
        database[name].drop()
    yield
    for name in database.list_collection_names():
        database[name].drop()


@pytest.fixture
def client():
    app.config["TESTING"] = True
    return app.test_client()


def register(client, email="student@example.com"):
    response = client.post("/api/auth/register", json={
        "full_name": "Demo Student",
        "email": email,
        "password": "secure123",
    })
    assert response.status_code == 201
    return response.get_json()["token"]


def auth(token):
    return {"Authorization": f"Bearer {token}"}


def onboard(client, token):
    return client.post("/api/profile/onboarding", headers=auth(token), json={
        "full_name": "Demo Student",
        "career_goal": "Python Developer",
        "preferred_domain": "Software Development",
        "current_skill_level": "beginner",
        "daily_study_time": "1 hour",
        "preferred_learning_style": "practical",
        "known_skills": "HTML",
    })


def test_registration_login_jwt_and_me(client):
    token = register(client)
    assert token
    me = client.get("/api/auth/me", headers=auth(token))
    assert me.status_code == 200
    login = client.post("/api/auth/login", json={
        "email": "student@example.com", "password": "secure123"
    })
    assert login.status_code == 200
    protected = client.get("/api/tasks", headers={})
    assert protected.status_code == 401


def test_flask_serves_frontend_and_health(client):
    homepage = client.get("/")
    assert homepage.status_code == 200
    assert b"SkillPath AI" in homepage.data
    assert client.get("/js/app.js").status_code == 200
    assert client.get("/api/health").get_json()["status"] == "ok"


def test_onboarding_roadmap_and_task_completion(client):
    token = register(client)
    profile = onboard(client, token)
    assert profile.status_code == 201
    roadmap = client.post("/api/roadmap/generate", headers=auth(token), json={})
    assert roadmap.status_code == 200
    assert roadmap.get_json()["roadmap"]["stages"]
    task = client.post("/api/tasks", headers=auth(token), json={
        "title": "Practice Python loops",
        "description": "Write five loop exercises",
        "duration_minutes": 20,
    })
    assert task.status_code == 201
    task_id = task.get_json()["task"]["_id"]
    completed = client.put(f"/api/tasks/{task_id}", headers=auth(token),
                           json={"status": "completed"})
    assert completed.status_code == 200
    assert completed.get_json()["task"]["status"] == "completed"


def test_feedback_personalizes_assistant_and_daily_tasks(client, monkeypatch):
    monkeypatch.setattr("agents.skillpath_agent.OPENAI_API_KEY", "")
    token = register(client)
    assert onboard(client, token).status_code == 201
    assert client.post("/api/roadmap/generate", headers=auth(token), json={}).status_code == 200
    initial_tasks = client.post("/api/tasks/generate", headers=auth(token), json={})
    assert initial_tasks.status_code == 201
    assert len(initial_tasks.get_json()["tasks"]) == 2
    first_feedback = client.post("/api/feedback", headers=auth(token), json={
        "category": "Too lengthy",
        "content": "Please make the lessons shorter.",
    })
    assert first_feedback.status_code == 200
    client.post("/api/feedback", headers=auth(token), json={
        "category": "Need additional exercises",
        "content": "I learn by doing more practice.",
    })

    answer = client.post("/api/assistant/chat", headers=auth(token), json={
        "message": "Explain a Python variable",
    })
    assert answer.status_code == 200
    assert answer.get_json()["provider"] == "local-fallback"
    assert "step-by-step guidance" in answer.get_json()["reply"]

    generated = client.post("/api/tasks/generate", headers=auth(token), json={})
    assert generated.status_code == 200
    body = generated.get_json()
    assert len(body["tasks"]) == 3
    assert all(task["duration_minutes"] <= 15 for task in body["tasks"])
    assert all("hands-on example" in task["description"] for task in body["tasks"])

    repeated = client.post("/api/tasks/generate", headers=auth(token), json={})
    assert repeated.status_code == 200
    assert [task["_id"] for task in repeated.get_json()["tasks"]] == [
        task["_id"] for task in body["tasks"]
    ]


def test_assistant_uses_session_history_and_starts_requested_topic(client, monkeypatch):
    monkeypatch.setattr("agents.skillpath_agent.OPENAI_API_KEY", "")
    token = register(client)
    assert onboard(client, token).status_code == 201
    session_id = "python-flask-conversation"

    first = client.post("/api/assistant/chat", headers=auth(token), json={
        "session_id": session_id,
        "message": "I want to become a Python Flask Developer.",
    })
    assert first.status_code == 200
    assert "Python Flask Developer" in first.get_json()["reply"]

    second = client.post("/api/assistant/chat", headers=auth(token), json={
        "session_id": session_id,
        "message": "I know Python basics but I am a beginner in Flask.",
    })
    assert second.status_code == 200
    assert "Python basics" in second.get_json()["reply"]
    assert "Flask" in second.get_json()["reply"]

    third = client.post("/api/assistant/chat", headers=auth(token), json={
        "session_id": session_id,
        "message": "Yes, start Stage 1.",
    })
    assert third.status_code == 200
    reply = third.get_json()["reply"]
    assert "begin Stage 1" in reply
    assert "variables" in reply.lower()
    assert "Exercise:" in reply
    assert reply != first.get_json()["reply"]

    history = client.get(
        "/api/assistant/history",
        headers=auth(token),
        query_string={"session_id": session_id},
    )
    assert history.status_code == 200
    assert len(history.get_json()["history"]) == 6

    memories = client.get("/api/memory", headers=auth(token)).get_json()["memories"]
    saved = {memory["key"]: memory["value"] for memory in memories}
    assert saved["career_goal"] == "Python Flask Developer"
    assert "python basics" in saved["known_skills"].lower()
    assert saved["learning_progress"] == "Stage 1 in progress"
    assert saved["current_topic"] == "Python fundamentals: variables and types"


def test_assistant_openai_mode_receives_history_and_learner_state(client, monkeypatch):
    captured = {}

    class FakeCompletions:
        def create(self, **kwargs):
            captured.update(kwargs)
            return type("Response", (), {
                "choices": [
                    type("Choice", (), {
                        "message": type("Message", (), {
                            "content": "Use a Flask route for this lesson."
                        })()
                    })()
                ]
            })()

    class FakeOpenAI:
        def __init__(self, api_key):
            assert api_key == "test-key"
            self.chat = type("Chat", (), {
                "completions": FakeCompletions()
            })()

    monkeypatch.setattr("agents.skillpath_agent.OPENAI_API_KEY", "test-key")
    monkeypatch.setattr("agents.skillpath_agent.OPENAI_MODEL", "test-model")
    monkeypatch.setattr("openai.OpenAI", FakeOpenAI)
    token = register(client)
    assert onboard(client, token).status_code == 201

    client.post("/api/assistant/chat", headers=auth(token), json={
        "session_id": "openai-session",
        "message": "I know Python basics but I am a beginner in Flask.",
    })
    answer = client.post("/api/assistant/chat", headers=auth(token), json={
        "session_id": "openai-session",
        "message": "Teach me Flask routes.",
    })

    assert answer.status_code == 200
    assert answer.get_json()["provider"] == "openai"
    assert captured["model"] == "test-model"
    assert captured["messages"][1]["role"] == "user"
    assert "beginner in Flask" in captured["messages"][1]["content"]
    assert captured["messages"][2]["role"] == "assistant"
    assert captured["messages"][3]["content"] == "Teach me Flask routes."


def test_assessment_feedback_memory_and_user_isolation(client):
    token = register(client)
    start = client.post("/api/assessment/start", headers=auth(token), json={})
    assert start.status_code == 200
    submit = client.post("/api/assessment/submit", headers=auth(token), json={
        "answers": {"q1": 0, "q2": 1, "q3": 0, "q4": 2}
    })
    assert submit.status_code == 200
    assert submit.get_json()["result"]["score"] == 100
    feedback = client.post("/api/feedback", headers=auth(token), json={
        "category": "Too lengthy",
        "content": "Please shorten explanations",
        "topic": "Loops",
    })
    assert feedback.status_code == 200
    assert feedback.get_json()["memory_updated"] is True
    memory = client.post("/api/memory", headers=auth(token), json={
        "key": "preferred_language", "value": "Python", "category": "goal"
    })
    assert memory.status_code == 201
    memory_id = memory.get_json()["memory"]["_id"]
    listed = client.get("/api/memory", headers=auth(token))
    assert listed.status_code == 200
    assert len(listed.get_json()["memories"]) >= 1
    updated = client.put(f"/api/memory/{memory_id}", headers=auth(token),
                         json={"value": "Python and SQL"})
    assert updated.status_code == 200
    deleted = client.delete(f"/api/memory/{memory_id}", headers=auth(token))
    assert deleted.status_code == 200


def test_demo_comparison_uses_persisted_data(client):
    token = register(client)
    assert onboard(client, token).status_code == 201
    first = client.post("/api/demo/session", headers=auth(token), json={"session": 1})
    assert first.status_code == 200
    feedback = client.post("/api/feedback", headers=auth(token), json={
        "category": "Need more practical examples",
        "content": "Show me real examples.",
    })
    assert feedback.status_code == 200
    task = client.post("/api/tasks", headers=auth(token), json={
        "title": "Build an example", "duration_minutes": 20,
    })
    task_id = task.get_json()["task"]["_id"]
    client.put(f"/api/tasks/{task_id}", headers=auth(token),
               json={"status": "completed"})
    fifth = client.post("/api/demo/session", headers=auth(token), json={"session": 5})
    assert fifth.status_code == 200
    comparison = client.get("/api/demo/comparison", headers=auth(token))
    assert comparison.status_code == 200
    body = comparison.get_json()["comparison"]
    assert body["session_5"]["feedback_count"] > body["session_1"]["feedback_count"]
    assert body["session_5"]["completed_tasks"] > body["session_1"]["completed_tasks"]
    assert any("Practice activities:" in change for change in body["changes_applied"])


def test_demo_requires_both_session_numbers_and_rejects_invalid_values(client):
    token = register(client)
    invalid = client.post("/api/demo/session", headers=auth(token), json={"session": 3})
    assert invalid.status_code == 400
    incomplete = client.get("/api/demo/comparison", headers=auth(token))
    assert incomplete.get_json()["comparison"] is None
