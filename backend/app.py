import os
import re
import sys
from datetime import datetime

import bcrypt
from bson import ObjectId
from flask import Flask, jsonify, request, send_from_directory
from flask_cors import CORS

sys.path.insert(0, os.path.dirname(__file__))

from agents.skillpath_agent import SkillPathAgent, generate_roadmap
from db import database, init_indexes, utcnow, using_mongomock
from memory.memory_store import MemoryStore
from utils.auth import auth_required, create_token


ROOT = os.path.dirname(os.path.dirname(__file__))
FRONTEND = os.path.join(ROOT, "frontend")

app = Flask(__name__)
CORS(app)
init_indexes()
agent = SkillPathAgent()
memories = MemoryStore()


def oid(value):
    try:
        return str(value)
    except Exception:
        return value


def serialize(doc):
    if doc is None:
        return None
    if isinstance(doc, list):
        return [serialize(item) for item in doc]
    if isinstance(doc, dict):
        return {key: serialize(value) for key, value in doc.items()}
    if isinstance(doc, ObjectId):
        return str(doc)
    if isinstance(doc, datetime):
        return doc.isoformat()
    return doc


@app.errorhandler(400)
def bad_request(error):
    return jsonify({"error": "Invalid request"}), 400


@app.errorhandler(404)
def not_found(error):
    return jsonify({"error": "Resource not found"}), 404


@app.route("/")
def index():
    return send_from_directory(FRONTEND, "index.html")


@app.route("/<path:path>")
def static_files(path):
    return send_from_directory(FRONTEND, path)


@app.route("/api/health")
def health():
    return jsonify({"status": "ok", "database": "mongo" if not using_mongomock else "demo-memory"})


@app.route("/api/auth/register", methods=["POST"])
def register():
    data = request.get_json(silent=True) or {}
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""
    full_name = (data.get("full_name") or "").strip()
    if not email or "@" not in email:
        return jsonify({"error": "A valid email is required"}), 400
    if len(password) < 8:
        return jsonify({"error": "Password must be at least 8 characters"}), 400
    if not full_name:
        return jsonify({"error": "Full name is required"}), 400
    if database.users.find_one({"email": email}):
        return jsonify({"error": "Email is already registered"}), 409
    now = utcnow()
    result = database.users.insert_one({
        "email": email,
        "full_name": full_name,
        "password_hash": bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode(),
        "created_at": now,
        "updated_at": now,
    })
    token = create_token(result.inserted_id)
    return jsonify({"token": token, "user": {"id": oid(result.inserted_id),
                                             "email": email, "full_name": full_name}}), 201


@app.route("/api/auth/login", methods=["POST"])
def login():
    data = request.get_json(silent=True) or {}
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""
    user = database.users.find_one({"email": email})
    if not user or not bcrypt.checkpw(password.encode(), user["password_hash"].encode()):
        return jsonify({"error": "Invalid email or password"}), 401
    token = create_token(user["_id"])
    return jsonify({"token": token, "user": {"id": oid(user["_id"]),
                                             "email": email,
                                             "full_name": user.get("full_name", "")}})


@app.route("/api/auth/logout", methods=["POST"])
@auth_required
def logout():
    return jsonify({"message": "Logged out. JWT should be discarded by the client."})


@app.route("/api/auth/me")
@auth_required
def me():
    user = database.users.find_one({"_id": ObjectId(request_user_id())})
    if not user:
        return jsonify({"error": "User not found"}), 404
    profile = database.student_profiles.find_one({"user_id": request_user_id()})
    return jsonify({"user": serialize({"id": str(user["_id"]),
                                       "email": user["email"],
                                       "full_name": user.get("full_name", "")}),
                    "profile": serialize(profile)})


def request_user_id():
    from flask import g
    return g.user_id


@app.route("/api/profile/onboarding", methods=["POST"])
@app.route("/api/profile", methods=["POST"])
@auth_required
def save_profile_post():
    data = request.get_json(silent=True) or {}
    required = ["full_name", "career_goal", "current_skill_level"]
    missing = [field for field in required if not data.get(field)]
    if missing:
        return jsonify({"error": "Missing required onboarding fields",
                        "missing": missing}), 400
    now = utcnow()
    doc = {"user_id": request_user_id(), "updated_at": now}
    doc.update({key: value for key, value in data.items() if key not in ("_id", "user_id")})
    existing = database.student_profiles.find_one({"user_id": request_user_id()})
    if existing:
        database.student_profiles.update_one({"_id": existing["_id"]}, {"$set": doc})
        doc["_id"] = existing["_id"]
    else:
        doc["created_at"] = now
        doc["_id"] = database.student_profiles.insert_one(doc).inserted_id
    memories.create(request_user_id(), "career_goal", data["career_goal"], "goal")
    memories.create(request_user_id(), "learning_level", data["current_skill_level"], "skill")
    if data.get("preferred_learning_style"):
        memories.create(request_user_id(), "learning_style",
                        data["preferred_learning_style"], "preference")
    return jsonify({"profile": serialize(doc)}), 201


@app.route("/api/profile", methods=["GET"])
@auth_required
def get_profile():
    profile = database.student_profiles.find_one({"user_id": request_user_id()})
    return jsonify({"profile": serialize(profile)})


@app.route("/api/profile", methods=["PUT"])
@auth_required
def update_profile():
    data = request.get_json(silent=True) or {}
    existing = database.student_profiles.find_one({"user_id": request_user_id()})
    if not existing:
        return jsonify({"error": "Complete onboarding first"}), 404
    updates = {key: value for key, value in data.items() if key not in ("_id", "user_id")}
    updates["updated_at"] = utcnow()
    database.student_profiles.update_one({"_id": existing["_id"]}, {"$set": updates})
    if data.get("career_goal"):
        memories.create(request_user_id(), "career_goal", data["career_goal"], "goal")
    return jsonify({"profile": serialize(database.student_profiles.find_one(
        {"_id": existing["_id"]}))})


@app.route("/api/assistant/chat", methods=["POST"])
@auth_required
def assistant_chat():
    data = request.get_json(silent=True) or {}
    message_value = data.get("message")
    if not isinstance(message_value, str):
        return jsonify({"error": "Message is required"}), 400
    message = message_value.strip()
    if not message:
        return jsonify({"error": "Message is required"}), 400
    if len(message) > 4000:
        return jsonify({"error": "Message is too long"}), 400
    session_id = data.get("session_id", "default")
    if not isinstance(session_id, str) or not session_id.strip():
        return jsonify({"error": "A valid session_id is required"}), 400
    session_id = session_id.strip()[:100]
    profile = database.student_profiles.find_one({"user_id": request_user_id()})
    conversation = database.conversations.find_one({
        "user_id": request_user_id(), "session_id": session_id
    })
    history = conversation["turns"] if conversation else []
    response = agent.chat_with_metadata(
        request_user_id(), message, serialize(profile), history
    )
    now = utcnow()
    turn = {"role": "user", "content": message, "timestamp": now}
    assistant_turn = {
        "role": "assistant",
        "content": response["reply"],
        "provider": response["provider"],
        "timestamp": utcnow(),
    }
    if conversation:
        database.conversations.update_one(
            {"_id": conversation["_id"]},
            {"$push": {"turns": {"$each": [turn, assistant_turn]},},
             "$set": {"updated_at": utcnow()}},
        )
    else:
        database.conversations.insert_one({
            "user_id": request_user_id(),
            "session_id": session_id,
            "turns": [turn, assistant_turn],
            "created_at": now,
            "updated_at": now,
        })
    return jsonify(response)


@app.route("/api/assistant/history")
@auth_required
def assistant_history():
    session_id = request.args.get("session_id", "default").strip()[:100]
    conversation = database.conversations.find_one({
        "user_id": request_user_id(), "session_id": session_id
    })
    return jsonify({"history": serialize(conversation["turns"] if conversation else [])})


@app.route("/api/roadmap/generate", methods=["POST"])
@app.route("/api/roadmap", methods=["POST"])
@auth_required
def generate():
    profile = database.student_profiles.find_one({"user_id": request_user_id()})
    if not profile:
        return jsonify({"error": "Complete onboarding first"}), 400
    assessment = database.assessment_results.find_one(
        {"user_id": request_user_id()}, sort=[("created_at", -1)]
    )
    feedback = list(database.feedback.find(
        {"user_id": request_user_id()}
    ).sort("created_at", -1).limit(50))
    roadmap = generate_roadmap(
        serialize(profile), serialize(assessment), serialize(feedback)
    )
    now = utcnow()
    existing = database.learning_roadmaps.find_one({"user_id": request_user_id()})
    if existing:
        database.learning_roadmaps.update_one(
            {"_id": existing["_id"]},
            {"$set": {"roadmap": roadmap, "updated_at": now}},
        )
        roadmap_id = existing["_id"]
    else:
        roadmap_id = database.learning_roadmaps.insert_one({
            "user_id": request_user_id(), "roadmap": roadmap,
            "created_at": now, "updated_at": now,
        }).inserted_id
    return jsonify({"roadmap": serialize(roadmap), "id": oid(roadmap_id)})


@app.route("/api/roadmap")
@auth_required
def get_roadmap():
    record = database.learning_roadmaps.find_one({"user_id": request_user_id()})
    return jsonify({"roadmap": serialize(record["roadmap"] if record else None)})


@app.route("/api/roadmap", methods=["PUT"])
@auth_required
def update_roadmap():
    data = request.get_json(silent=True) or {}
    record = database.learning_roadmaps.find_one({"user_id": request_user_id()})
    if not record:
        return jsonify({"error": "Generate a roadmap first"}), 404
    database.learning_roadmaps.update_one(
        {"_id": record["_id"]},
        {"$set": {"roadmap": data, "updated_at": utcnow()}},
    )
    return jsonify({"roadmap": serialize(data)})


@app.route("/api/tasks", methods=["GET"])
@auth_required
def get_tasks():
    tasks = list(database.daily_tasks.find({"user_id": request_user_id()})
                 .sort("created_at", -1).limit(50))
    return jsonify({"tasks": serialize(tasks)})


@app.route("/api/tasks/generate", methods=["POST"])
@auth_required
def generate_daily_tasks():
    profile = database.student_profiles.find_one({"user_id": request_user_id()})
    roadmap_record = database.learning_roadmaps.find_one(
        {"user_id": request_user_id()}
    )
    if not profile:
        return jsonify({"error": "Complete onboarding first"}), 400
    if not roadmap_record:
        return jsonify({"error": "Generate a roadmap first"}), 400

    today = utcnow().date().isoformat()
    existing = list(database.daily_tasks.find({
        "user_id": request_user_id(),
        "source": "roadmap",
        "scheduled_for": today,
    }).sort("created_at", 1))
    feedback = list(database.feedback.find(
        {"user_id": request_user_id()}
    ).sort("created_at", -1).limit(10))
    feedback_count = database.feedback.count_documents(
        {"user_id": request_user_id()}
    )
    categories = {item.get("category") for item in feedback}
    preference = database.user_memories.find_one({
        "user_id": request_user_id(),
        "key": "practice_preference",
    })
    response_style = database.user_memories.find_one({
        "user_id": request_user_id(),
        "key": "response_style",
    })
    difficulty_preference = database.user_memories.find_one({
        "user_id": request_user_id(),
        "key": "difficulty_preference",
    })
    wants_practice = bool(preference) or bool(categories.intersection({
        "Need more practical examples", "Need additional exercises",
    }))
    prefers_short = bool(response_style) or bool(categories.intersection({
        "Too lengthy", "Need simpler explanations", "Too difficult",
    }))
    needs_easier = bool(difficulty_preference) or "Too difficult" in categories
    adaptations = []
    if prefers_short:
        adaptations.append("shorter activities")
    if wants_practice:
        adaptations.append("additional hands-on practice")
    if needs_easier:
        adaptations.append("beginner-friendly steps")

    time_value = str(profile.get("daily_study_time", "30 minutes")).lower()
    amount = re.search(r"\d+", time_value)
    available_minutes = int(amount.group()) if amount else 30
    if "hour" in time_value:
        available_minutes *= 60
    available_minutes = max(10, min(available_minutes, 240))
    task_count = 3 if wants_practice else 2
    if available_minutes < 20:
        task_count = 1
    duration = max(5, available_minutes // task_count)
    if prefers_short:
        duration = min(duration, 15)

    roadmap = roadmap_record.get("roadmap", {})
    stages = roadmap.get("stages", [])
    stage = stages[0] if stages else {}
    assessment = database.assessment_results.find_one(
        {"user_id": request_user_id()}, sort=[("created_at", -1)]
    )
    topics = (assessment or {}).get("weak_areas", [])[:2]
    topics.extend(stage.get("topics", []))
    topics = list(dict.fromkeys(topic for topic in topics if topic))
    if not topics:
        topics = ["Review a key concept from your learning roadmap"]

    now = utcnow()
    if existing:
        recorded_feedback_count = max(
            (task.get("feedback_count_at_generation", 0) for task in existing),
            default=0,
        )
        if feedback_count <= recorded_feedback_count:
            return jsonify({
                "tasks": serialize(existing),
                "message": "Today's roadmap tasks are already up to date.",
            })

        updated_tasks = []
        for task in existing:
            objective = task.get("learning_objective") or task["title"]
            updates = {
                "feedback_count_at_generation": feedback_count,
                "adaptations": adaptations,
                "updated_at": now,
            }
            if task.get("status") == "todo":
                updates.update({
                    "duration_minutes": duration,
                    "difficulty": "beginner" if needs_easier else profile.get(
                        "current_skill_level", "beginner"
                    ),
                    "title": f"Practice {objective}" if wants_practice else task["title"],
                    "description": (
                        f"Spend about {duration} minutes working on {objective.lower()}."
                        + (" Use a hands-on example and try one variation yourself."
                           if wants_practice else "")
                        + (" Complete one small step at a time before increasing difficulty."
                           if needs_easier else "")
                    ),
                })
            database.daily_tasks.update_one(
                {"_id": task["_id"], "user_id": request_user_id()},
                {"$set": updates},
            )
            updated_tasks.append(database.daily_tasks.find_one({"_id": task["_id"]}))

        if wants_practice and len(updated_tasks) < task_count:
            topic = topics[len(updated_tasks) % len(topics)]
            extra_task = {
                "user_id": request_user_id(),
                "title": f"Practice {topic}",
                "description": (
                    f"Spend about {duration} minutes applying {topic.lower()} "
                    "in a hands-on example and try one variation yourself."
                ),
                "learning_objective": topic,
                "duration_minutes": duration,
                "difficulty": "beginner" if needs_easier else profile.get(
                    "current_skill_level", "beginner"
                ),
                "stage": stage.get("title", "Fundamentals"),
                "status": "todo",
                "reason": "",
                "source": "roadmap",
                "scheduled_for": today,
                "adaptations": adaptations,
                "feedback_count_at_generation": feedback_count,
                "created_at": now,
                "updated_at": now,
            }
            extra_task["_id"] = database.daily_tasks.insert_one(extra_task).inserted_id
            updated_tasks.append(extra_task)
        return jsonify({
            "tasks": serialize(updated_tasks),
            "message": (
                "Today's pending tasks were adjusted to reflect your feedback"
                + (f": {', '.join(adaptations)}." if adaptations else ".")
            ),
        })

    tasks = []
    for index in range(task_count):
        topic = topics[index % len(topics)]
        if topic in (assessment or {}).get("weak_areas", []):
            title = f"Reinforce {topic}"
        elif wants_practice:
            title = f"Practice {topic}"
        else:
            title = f"Learn {topic}"
        detail = f"Spend about {duration} minutes working on {topic.lower()}."
        if wants_practice:
            detail += " Use a hands-on example and try one variation yourself."
        if needs_easier:
            detail += " Complete one small step at a time before increasing difficulty."
        task = {
            "user_id": request_user_id(),
            "title": title,
            "description": detail,
            "learning_objective": topic,
            "duration_minutes": duration,
            "difficulty": "beginner" if needs_easier else profile.get(
                "current_skill_level", "beginner"
            ),
            "stage": stage.get("title", "Fundamentals"),
            "status": "todo",
            "reason": "",
            "source": "roadmap",
            "scheduled_for": today,
            "adaptations": adaptations,
            "feedback_count_at_generation": feedback_count,
            "created_at": now,
            "updated_at": now,
        }
        task["_id"] = database.daily_tasks.insert_one(task).inserted_id
        tasks.append(task)
    message = (
        "Today's tasks are personalized from your roadmap"
        + (f" with {', '.join(adaptations)}." if adaptations else ".")
    )
    return jsonify({"tasks": serialize(tasks), "message": message}), 201


@app.route("/api/tasks", methods=["POST"])
@auth_required
def create_task():
    data = request.get_json(silent=True) or {}
    title = data.get("title")
    if not isinstance(title, str) or not title.strip():
        return jsonify({"error": "Task title is required"}), 400
    now = utcnow()
    try:
        duration_minutes = int(data.get("duration_minutes", 20))
    except (TypeError, ValueError):
        return jsonify({"error": "Task duration must be a whole number"}), 400
    if not 1 <= duration_minutes <= 480:
        return jsonify({"error": "Task duration must be between 1 and 480 minutes"}), 400
    status = data.get("status", "todo")
    if status not in {"todo", "started", "completed", "postponed", "skipped"}:
        return jsonify({"error": "Invalid task status"}), 400
    task = {
        "user_id": request_user_id(),
        "title": title.strip(),
        "description": data.get("description", ""),
        "learning_objective": data.get("learning_objective", ""),
        "duration_minutes": duration_minutes,
        "difficulty": data.get("difficulty", "beginner"),
        "stage": data.get("stage", "Fundamentals"),
        "status": status,
        "reason": "",
        "created_at": now,
        "updated_at": now,
    }
    task["_id"] = database.daily_tasks.insert_one(task).inserted_id
    return jsonify({"task": serialize(task)}), 201


@app.route("/api/tasks/<task_id>", methods=["PUT"])
@auth_required
def update_task(task_id):
    data = request.get_json(silent=True) or {}
    allowed_statuses = {"todo", "started", "completed", "postponed", "skipped"}
    status = data.get("status")
    if status and status not in allowed_statuses:
        return jsonify({"error": "Invalid task status"}), 400
    reason = data.get("reason", "")
    if status == "skipped" and (not isinstance(reason, str) or not reason.strip()):
        return jsonify({"error": "A reason is required when skipping a task"}), 400
    if not ObjectId.is_valid(task_id):
        return jsonify({"error": "Task not found"}), 404
    updates = {key: value for key, value in data.items()
               if key in ("status", "reason", "description")}
    updates["updated_at"] = utcnow()
    result = database.daily_tasks.find_one_and_update(
        {"_id": ObjectId(task_id), "user_id": request_user_id()},
        {"$set": updates},
        return_document=True,
    )
    if not result:
        return jsonify({"error": "Task not found"}), 404
    if status == "completed":
        memories.create(request_user_id(), "completed_task",
                        result["title"], "progress")
    return jsonify({"task": serialize(result)})


@app.route("/api/tasks/<task_id>", methods=["DELETE"])
@auth_required
def delete_task(task_id):
    if not ObjectId.is_valid(task_id):
        return jsonify({"error": "Task not found"}), 404
    result = database.daily_tasks.delete_one(
        {"_id": ObjectId(task_id), "user_id": request_user_id()}
    )
    if not result.deleted_count:
        return jsonify({"error": "Task not found"}), 404
    return jsonify({"message": "Task deleted"})


ASSESSMENT_QUESTIONS = [
    {"id": "q1", "topic": "Variables", "question": "Which value can a variable store?",
     "options": ["A number", "A function only", "No values", "Only text"], "answer": 0},
    {"id": "q2", "topic": "Loops", "question": "What does a for loop normally repeat?",
     "options": ["A database", "A block of code", "A password", "A file name"], "answer": 1},
    {"id": "q3", "topic": "Functions", "question": "Why use a function?",
     "options": ["To reuse code", "To hide users", "To remove tests", "To stop execution"], "answer": 0},
    {"id": "q4", "topic": "Debugging", "question": "What is the first debugging step?",
     "options": ["Delete the app", "Guess randomly", "Reproduce and inspect", "Ignore errors"], "answer": 2},
]


@app.route("/api/assessment/start", methods=["POST"])
@auth_required
def assessment_start():
    assessment_id = str(ObjectId())
    return jsonify({"assessment_id": assessment_id, "questions": ASSESSMENT_QUESTIONS})


@app.route("/api/assessment/submit", methods=["POST"])
@auth_required
def assessment_submit():
    data = request.get_json(silent=True) or {}
    answers = data.get("answers") or {}
    correct = 0
    weak_areas = []
    for question in ASSESSMENT_QUESTIONS:
        selected = answers.get(question["id"])
        if selected == question["answer"]:
            correct += 1
        else:
            weak_areas.append(question["topic"])
    total = len(ASSESSMENT_QUESTIONS)
    score = round((correct / total) * 100)
    level = "advanced" if score >= 75 else "intermediate" if score >= 50 else "beginner"
    now = utcnow()
    result = {
        "user_id": request_user_id(),
        "assessment_id": data.get("assessment_id"),
        "topic": data.get("topic", "Programming Fundamentals"),
        "answers": answers,
        "correct": correct,
        "total": total,
        "score": score,
        "skill_level": level,
        "weak_areas": weak_areas,
        "created_at": now,
    }
    result["_id"] = database.assessment_results.insert_one(result).inserted_id
    memories.create(request_user_id(), "latest_assessment",
                    f"{score}% in {result['topic']}; level {level}", "assessment")
    if weak_areas:
        memories.create(request_user_id(), "weak_areas",
                        ", ".join(weak_areas), "assessment")
    return jsonify({"result": serialize(result),
                    "recommendation": (
                        "Excellent foundation. Move to applied practice."
                        if score >= 75 else
                        "Revisit weak topics with smaller examples, then retry the quiz."
                    )})


@app.route("/api/assessment/results")
@auth_required
def assessment_results():
    results = list(database.assessment_results.find({"user_id": request_user_id()})
                   .sort("created_at", -1).limit(25))
    return jsonify({"results": serialize(results)})


@app.route("/api/feedback", methods=["POST"])
@auth_required
def submit_feedback():
    data = request.get_json(silent=True) or {}
    category_value = data.get("category")
    content_value = data.get("content")
    if not isinstance(category_value, str) or not isinstance(content_value, str):
        return jsonify({"error": "Feedback category and content are required"}), 400
    category = category_value.strip()
    content = content_value.strip()
    if not category or not content:
        return jsonify({"error": "Feedback category and content are required"}), 400
    if len(category) > 80:
        return jsonify({"error": "Feedback category must be 80 characters or fewer"}), 400
    if len(content) > 2000:
        return jsonify({"error": "Feedback must be 2000 characters or fewer"}), 400
    now = utcnow()
    feedback = {
        "user_id": request_user_id(),
        "session_id": data.get("session_id", "default"),
        "category": category,
        "content": content,
        "related_task": data.get("related_task"),
        "topic": data.get("topic"),
        "created_at": now,
    }
    feedback["_id"] = database.feedback.insert_one(feedback).inserted_id
    preference = None
    adaptations = []
    if category == "Too lengthy":
        preference = "short, step-by-step explanations"
        memories.create(request_user_id(), "response_style",
                        "brief explanations with step-by-step guidance", "feedback")
        adaptations.append("Future explanations will be shorter and step-by-step.")
    elif category == "Need simpler explanations":
        preference = "short, step-by-step explanations"
        memories.create(request_user_id(), "response_style",
                        "simple explanations in small steps", "feedback")
        adaptations.append("Future explanations will use simpler, smaller steps.")
    elif category in ("Need more practical examples", "Need additional exercises"):
        preference = "more examples and practice exercises"
        memories.create(request_user_id(), "practice_preference",
                        "include practical examples and extra exercises", "feedback")
        adaptations.append("Future learning activities will include more hands-on practice.")
    elif category == "Too difficult":
        preference = "smaller steps and simpler difficulty"
        memories.create(request_user_id(), "difficulty_preference",
                        "break concepts into easier steps", "feedback")
        adaptations.append("Future tasks will use smaller steps and beginner-friendly difficulty.")
    if preference:
        memories.create(request_user_id(), "feedback_preference",
                        preference, "feedback")
    return jsonify({"feedback": serialize(feedback),
                    "memory_updated": preference is not None,
                    "adaptations": adaptations})


@app.route("/api/feedback/history")
@auth_required
def feedback_history():
    records = list(database.feedback.find({"user_id": request_user_id()})
                   .sort("created_at", -1).limit(50))
    return jsonify({"feedback": serialize(records)})


@app.route("/api/memory")
@auth_required
def memory_list():
    return jsonify({"memories": serialize(memories.list(request_user_id()))})


@app.route("/api/memory", methods=["POST"])
@auth_required
def memory_create():
    data = request.get_json(silent=True) or {}
    key = (data.get("key") or "").strip()
    value = (data.get("value") or "").strip()
    if not key or not value:
        return jsonify({"error": "Memory key and value are required"}), 400
    memory = memories.create(request_user_id(), key, value,
                             data.get("category", "preference"),
                             data.get("source", "explicit"))
    return jsonify({"memory": serialize(memory)}), 201


@app.route("/api/memory/<memory_id>", methods=["PUT"])
@auth_required
def memory_update(memory_id):
    data = request.get_json(silent=True) or {}
    value = data.get("value")
    if not value:
        return jsonify({"error": "Value is required"}), 400
    if not ObjectId.is_valid(memory_id):
        return jsonify({"error": "Memory not found"}), 404
    memory = memories.update(request_user_id(), memory_id, value)
    if not memory:
        return jsonify({"error": "Memory not found"}), 404
    return jsonify({"memory": serialize(memory)})


@app.route("/api/memory/<memory_id>", methods=["DELETE"])
@auth_required
def memory_delete(memory_id):
    if not ObjectId.is_valid(memory_id):
        return jsonify({"error": "Memory not found"}), 404
    deleted = memories.delete(request_user_id(), memory_id)
    if not deleted:
        return jsonify({"error": "Memory not found"}), 404
    return jsonify({"message": "Memory deleted"})


@app.route("/api/demo/session", methods=["POST"])
@auth_required
def demo_session():
    data = request.get_json(silent=True) or {}
    if isinstance(data.get("session"), bool):
        return jsonify({"error": "Session must be 1 or 5"}), 400
    try:
        session_number = int(data.get("session", 1))
    except (TypeError, ValueError):
        return jsonify({"error": "Session must be 1 or 5"}), 400
    if session_number not in (1, 5):
        return jsonify({"error": "Session must be 1 or 5"}), 400
    now = utcnow()
    profile = database.student_profiles.find_one({"user_id": request_user_id()})
    latest = database.assessment_results.find_one(
        {"user_id": request_user_id()}, sort=[("created_at", -1)]
    )
    memory_count = database.user_memories.count_documents({"user_id": request_user_id()})
    completed = database.daily_tasks.count_documents(
        {"user_id": request_user_id(), "status": "completed"}
    )
    total_tasks = database.daily_tasks.count_documents(
        {"user_id": request_user_id()}
    )
    memory_records = list(database.user_memories.find(
        {"user_id": request_user_id()}
    ).sort("updated_at", -1))
    feedback_records = list(database.feedback.find(
        {"user_id": request_user_id()}
    ).sort("created_at", -1).limit(10))
    record = {
        "user_id": request_user_id(),
        "session_number": session_number,
        "profile_at_session": serialize(profile),
        "memory_count": memory_count,
        "memories": [
            {"key": item["key"], "value": item["value"],
             "category": item.get("category", "preference")}
            for item in memory_records
        ],
        "feedback_count": database.feedback.count_documents(
            {"user_id": request_user_id()}
        ),
        "feedback": [
            {"category": item.get("category"), "content": item.get("content")}
            for item in feedback_records
        ],
        "completed_tasks": completed,
        "total_tasks": total_tasks,
        "latest_assessment": serialize(latest),
        "updated_at": now,
    }
    database.session_history.update_one(
        {"user_id": request_user_id(), "session_number": session_number},
        {"$set": record, "$setOnInsert": {"created_at": now}},
        upsert=True,
    )
    record = database.session_history.find_one({
        "user_id": request_user_id(), "session_number": session_number,
    })
    return jsonify({"session": serialize(record)})


@app.route("/api/demo/sessions")
@auth_required
def demo_sessions():
    records = list(database.session_history.find({"user_id": request_user_id()})
                   .sort("session_number", 1))
    return jsonify({"sessions": serialize(records)})


@app.route("/api/demo/comparison")
@auth_required
def demo_comparison():
    first = database.session_history.find_one({
        "user_id": request_user_id(), "session_number": 1,
    })
    last = database.session_history.find_one({
        "user_id": request_user_id(), "session_number": 5,
    })
    if not first or not last:
        return jsonify({
            "comparison": None,
            "message": "Capture both Session 1 and Session 5 to compare learning progress.",
        })

    first_memories = {
        item["key"]: item["value"] for item in first.get("memories", [])
    }
    last_memories = {
        item["key"]: item["value"] for item in last.get("memories", [])
    }
    labels = {
        "feedback_preference": "Assistant response preferences",
        "response_style": "Explanation style",
        "practice_preference": "Practice activities",
        "difficulty_preference": "Task difficulty",
        "weak_areas": "Assessment focus",
    }
    changes_applied = [
        f"{labels[key]}: {last_memories[key]}"
        for key in labels
        if last_memories.get(key) and first_memories.get(key) != last_memories[key]
    ]
    first_feedback = {
        item.get("content") for item in first.get("feedback", [])
    }
    new_feedback = [
        item for item in last.get("feedback", [])
        if item.get("content") not in first_feedback
    ]
    if not changes_applied:
        changes_applied.append(
            "No new feedback preference was recorded between these snapshots."
        )

    def summary(record):
        assessment = record.get("latest_assessment") or {}
        return {
            "memory_count": record.get("memory_count", 0),
            "completed_tasks": record.get("completed_tasks", 0),
            "total_tasks": record.get("total_tasks", 0),
            "feedback_count": record.get("feedback_count", 0),
            "feedback": record.get("feedback", []),
            "assessment": assessment,
            "assessment_score": assessment.get("score"),
            "memories": record.get("memories", []),
        }

    change_phrases = [
        "Session 5 includes "
        f"{last.get('memory_count', 0)} saved memories and "
        f"{last.get('completed_tasks', 0)} completed tasks."
    ]
    if new_feedback:
        change_phrases.append(
            f"{len(new_feedback)} new feedback item(s) informed later guidance."
        )
    if last.get("latest_assessment"):
        change_phrases.append(
            f"The latest assessment score is {last['latest_assessment'].get('score', 0)}%."
        )
    comparison = {
        "session_1": summary(first),
        "session_5": summary(last),
        "changes_applied": changes_applied,
        "what_changed": " ".join(change_phrases),
    }
    return jsonify({"comparison": comparison})


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False, use_reloader=False)
