from datetime import datetime, timezone

from pymongo import MongoClient
from pymongo.errors import ServerSelectionTimeoutError
import mongomock

from config import MONGODB_DB, MONGODB_URI


def utcnow():
    return datetime.now(timezone.utc)


try:
    client = MongoClient(MONGODB_URI, serverSelectionTimeoutMS=8000)
    client.admin.command("ping")
    database = client[MONGODB_DB]
    using_mongomock = False
except (ServerSelectionTimeoutError, Exception):
    mock_client = mongomock.MongoClient()
    database = mock_client[MONGODB_DB]
    using_mongomock = True


def init_indexes():
    database.users.create_index("email", unique=True)
    database.student_profiles.create_index("user_id", unique=True)
    database.conversations.create_index([("user_id", 1), ("created_at", -1)])
    database.daily_tasks.create_index([("user_id", 1), ("status", 1)])
    database.assessment_results.create_index([("user_id", 1), ("created_at", -1)])
    database.feedback.create_index([("user_id", 1), ("created_at", -1)])
    database.user_memories.create_index([("user_id", 1), ("key", 1)])
