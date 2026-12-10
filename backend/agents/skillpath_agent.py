from config import OPENAI_API_KEY, OPENAI_MODEL
from memory.memory_store import MemoryStore


class SkillPathAgent:
    def __init__(self):
        self.memories = MemoryStore()

    def chat(self, user_id, message, profile=None):
        relevant = self.memories.relevant(user_id, message)
        if OPENAI_API_KEY:
            try:
                from openai import OpenAI
                memory_text = "\n".join(
                    f"- {m['key']}: {m['value']}" for m in relevant
                )
                prompt = (
                    "You are SkillPath AI, a supportive learning sidekick. "
                    "Ask a clarifying question before making assumptions. "
                    "Break goals into small stages and recommend one next activity. "
                    "Never invent completed progress. "
                    f"Persistent memory:\n{memory_text or 'None'}"
                )
                response = OpenAI(api_key=OPENAI_API_KEY).chat.completions.create(
                    model=OPENAI_MODEL,
                    messages=[
                        {"role": "system", "content": prompt},
                        {"role": "user", "content": message},
                    ],
                )
                return response.choices[0].message.content
            except Exception as exc:
                return self._fallback(message, profile, relevant) + (
                    "\n\n[Live LLM unavailable: using built-in guidance]"
                )
        return self._fallback(message, profile, relevant)

    def _fallback(self, message, profile, memories):
        text = message.lower()
        goal = profile.get("career_goal") if profile else None
        style = profile.get("preferred_learning_style") if profile else None
        saved = ", ".join(f"{m['key']}={m['value']}" for m in memories[:4])

        if any(word in text for word in ("roadmap", "plan", "learn", "become")):
            target = goal or "your chosen career"
            missing = []
            if not profile:
                missing = ["your current skill level", "available study time",
                           "career goal", "preferred learning style"]
            if missing:
                return (
                    f"I can build a focused roadmap for {target}. "
                    "Before we generate it, please tell me: "
                    + "; ".join(missing)
                    + "."
                )
            return (
                f"For {target}, start with Stage 1 fundamentals, then practice "
                "with a small project. First, I recommend a 20-minute fundamentals "
                f"review using your preferred {style or 'balanced'} learning style."
            )

        if any(word in text for word in ("difficult", "confused", "stuck", "help")):
            return (
                "Let’s narrow this down. Which specific concept or error are you stuck on, "
                "and what has already worked for you? I’ll break it into one small example "
                "and one practice exercise."
            )

        if any(word in text for word in ("quiz", "assessment", "test")):
            return (
                "A short assessment will reveal strengths and weak areas. "
                "Tell me the topic you want to test, or open Assessments for a guided quiz."
            )

        context = f" I’ll keep in mind: {saved}." if saved else ""
        return (
            "I’m ready to guide you one step at a time. "
            "Tell me what you want to accomplish, what you already know, and how much time "
            f"you can study today.{context}"
        )


def generate_roadmap(profile, assessment=None, feedback=None):
    goal = profile.get("career_goal", "Software Development")
    domain = profile.get("preferred_domain", "Software Development")
    level = profile.get("current_skill_level", "beginner")
    hours = profile.get("daily_study_time", "1")
    weak = assessment.get("weak_areas", []) if assessment else []

    stages = [
        ("Fundamentals", ["Core concepts", "Syntax and data types",
                          "Variables and control flow"], "2-3 days"),
        ("Problem Solving", ["Functions", "Debugging", "Practice problems"], "1 week"),
        ("Core Tools", [f"{domain} tools", "Git and documentation",
                        "Testing fundamentals"], "1 week"),
        ("Applied Development", [f"{goal} project", "Database integration",
                                 "Deployment basics"], "2 weeks"),
        ("Placement Preparation", ["Interview concepts", "Coding practice",
                                   "Mock interview"], "2 weeks"),
    ]
    if weak:
        stages.insert(1, ("Weak-Area Reinforcement", weak[:3],
                          "Prioritized from your latest assessment"))
    return {
        "goal": goal,
        "domain": domain,
        "level": level,
        "daily_hours": hours,
        "stages": [
            {"title": title, "topics": topics, "duration": duration,
             "completed": False}
            for title, topics, duration in stages
        ],
        "adaptive_note": "Roadmap personalized from profile"
        + (f" and weak areas: {', '.join(weak)}" if weak else "")
        + f"; current level is {level}.",
    }
