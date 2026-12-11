from bson import ObjectId
from db import database, utcnow


class MemoryStore:
    def __init__(self):
        self.collection = database.user_memories

    def list(self, user_id):
        return list(self.collection.find({"user_id": user_id}).sort("updated_at", -1))

    def create(self, user_id, key, value, category="preference", source="explicit"):
        existing = self.collection.find_one({"user_id": user_id, "key": key})
        now = utcnow()
        if existing:
            self.collection.update_one(
                {"_id": existing["_id"]},
                {"$set": {"value": value, "category": category, "source": source,
                          "updated_at": now}},
            )
            existing.update({"value": value, "category": category, "source": source,
                             "updated_at": now})
            return existing
        doc = {"user_id": user_id, "key": key, "value": value,
               "category": category, "source": source,
               "created_at": now, "updated_at": now}
        doc["_id"] = self.collection.insert_one(doc).inserted_id
        return doc

    def update(self, user_id, memory_id, value):
        result = self.collection.find_one_and_update(
            {"_id": ObjectId(memory_id), "user_id": user_id},
            {"$set": {"value": value, "updated_at": utcnow()}},
            return_document=True,
        )
        return result

    def delete(self, user_id, memory_id):
        return self.collection.delete_one(
            {"_id": ObjectId(memory_id), "user_id": user_id}
        ).deleted_count

    def relevant(self, user_id, query):
        words = {word.lower() for word in query.split() if len(word) > 2}
        memories = self.list(user_id)
        persistent = []
        matches = []
        for memory in memories:
            text = f"{memory['key']} {memory['value']}".lower()
            if memory.get("category") in {
                "goal", "preference", "feedback", "skill", "progress"
            }:
                persistent.append(memory)
            elif not words or any(word in text for word in words):
                matches.append(memory)
        included = {memory["_id"] for memory in persistent}
        return (persistent + [
            memory for memory in matches if memory["_id"] not in included
        ])[:12]
