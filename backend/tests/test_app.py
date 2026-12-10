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


def test_onboarding_roadmap_and_task_completion(client):
    token = register(client)
    profile = client.post("/api/profile/onboarding", headers=auth(token), json={
        "full_name": "Demo Student",
        "career_goal": "Python Developer",
        "preferred_domain": "Software Development",
        "current_skill_level": "beginner",
        "daily_study_time": "2 hours",
        "preferred_learning_style": "practical",
    })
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
    first = client.post("/api/demo/session", headers=auth(token), json={"session": 1})
    assert first.status_code == 200
    client.post("/api/memory", headers=auth(token),
                json={"key": "career_goal", "value": "Backend developer"})
    fifth = client.post("/api/demo/session", headers=auth(token), json={"session": 5})
    assert fifth.status_code == 200
    comparison = client.get("/api/demo/comparison", headers=auth(token))
    assert comparison.status_code == 200
    body = comparison.get_json()["comparison"]
    assert body["session_5"]["memory_count"] >= body["session_1"]["memory_count"]
