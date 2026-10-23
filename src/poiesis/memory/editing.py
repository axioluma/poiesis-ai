"""
Natural Language Memory Management & Editing (TASK-025 & PRD Section 23).
Allows users to manage memories directly through voice or text commands:
- "What do you remember about me?" -> list memories by category
- "Forget that I prefer dark mode" -> delete memory from SQLite and ChromaDB
- "Update my work schedule to 9 to 6" -> update memory in SQLite and ChromaDB
"""
import re
from typing import List, Optional, Tuple

from poiesis.memory.models import Memory, MemoryCategory
from poiesis.memory.service import MemoryService
from poiesis.observability.logging import get_logger

logger = get_logger("memory.editing")

# --- Intent Matching Patterns ---
RE_LIST_MEMORIES = re.compile(
    r"(?i)^(?:what\s+do\s+you\s+(?:remember|know)\s+about\s+(?:me|my\s+(\w+)|(.+?))|"
    r"(?:(?:tell\s+me|what\s+do\s+you\s+(?:know|remember))\s+)?about\s+my\s*self|"
    r"list\s+(?:my\s+)?(?:all\s+)?(\w+\s+)?memories|"
    r"show\s+(?:my\s+)?(?:all\s+)?(\w+\s+)?memories|"
    r"what\s+(?:are|is)\s+(?:my\s+)?(preferences?|facts?|projects?|people|persons?|events?|knowledge|memories))\??$"
)

def convert_to_second_person(text: str) -> str:
    """Normalize stored facts/preferences to second person for fluent conversational speech."""
    cleaned = text.strip().rstrip(".,!?")

    words = cleaned.split()
    converted_words = []
    pronoun_map = {
        "i": "you",
        "i'm": "you're",
        "im": "you're",
        "i've": "you've",
        "ive": "you've",
        "i'll": "you'll",
        "ill": "you'll",
        "my": "your",
        "mine": "yours",
        "me": "you",
        "myself": "yourself",
        "am": "are",
        "dont": "don't",
    }
    for w in words:
        lower_w = w.lower().rstrip(".,!?")
        punct = w[len(lower_w):]
        if lower_w in pronoun_map:
            rep = pronoun_map[lower_w]
            converted_words.append(rep + punct)
        else:
            converted_words.append(w)
    return " ".join(converted_words)


def format_memories_conversationally(memories: List[str], header: str) -> str:
    """Format memory items as a natural, human conversational sentence instead of a robotic bullet list."""
    if not memories:
        return ""
    converted = [convert_to_second_person(m) for m in memories]
    if len(converted) == 1:
        return f"{header} {converted[0]}."
    if len(converted) == 2:
        return f"{header} {converted[0]}, and {converted[1]}."
    return f"{header} {', '.join(converted[:-1])}, and {converted[-1]}."


def format_memory_confirmation(fact: str) -> str:
    """Format memory confirmation naturally by converting first-person pronouns to second-person."""
    natural_fact = convert_to_second_person(fact)
    return f"I'll remember that {natural_fact}."

RE_REMEMBER_MEMORY = re.compile(
    r"(?i)^(?:please\s+)?(?:"
    r"remember\s+(?:that|about)?|"
    r"add\s+that|"
    r"add\s+(?:a\s+|the\s+)?(?:preference|fact|memory)\s+that|"
    r"keep\s+in\s+mind\s+that|"
    r"save\s+(?:(?:a\s+|the\s+)?(?:memory|preference|fact)\s+)?that|"
    r"note\s+that|"
    r"make\s+a\s+note\s+that"
    r")\s+(.+)$"
)

RE_FORGET_MEMORY = re.compile(
    r"(?i)^(?:please\s+)?(?:"
    r"forget\s+(?:that|about)?|"
    r"delete\s+(?:(?:a\s+|the\s+)?(?:memory|preference|fact)\s+)?(?:about|that)?|"
    r"remove\s+(?:(?:a\s+|the\s+)?(?:memory|preference|fact)\s+)?(?:about|that)?|"
    r"erase\s+(?:(?:a\s+|the\s+)?(?:memory|preference|fact)\s+)?(?:about|that)?"
    r")\s+(.+)$"
)

RE_UPDATE_MEMORY = re.compile(
    r"(?i)^(?:please\s+)?(?:update|change)\s+(?:my\s+)?(.+?)\s+to\s+(.+)$"
)

RE_QUERY_PREFERENCE = re.compile(
    r"(?i)^(?:what\s+(?:is|are)\s+my\s+(.+?)|when\s+do\s+my\s+(.+?)\s+end)\??$"
)

CATEGORY_SYNONYMS = {
    "preferences": "preference",
    "preference": "preference",
    "facts": "fact",
    "fact": "fact",
    "projects": "project",
    "project": "project",
    "people": "person",
    "person": "person",
    "events": "event",
    "event": "event",
    "knowledge": "knowledge",
}


def strip_conversational_prefixes(text: str) -> str:
    """Strip common conversational prefixes like 'ok now tell me', 'can you please', 'i need you to', etc."""
    cleaned = text.strip()
    prefix_pattern = (
        r"(?i)^(?:ok\s+|okay\s+|hey\s+|so\s+|well\s+)?"
        r"(?:please\s+)?"
        r"(?:i\s+(?:need|want)\s+(?:you\s+)?to\s+|i\s+(?:need|want)\s+to\s+)?"
        r"(?:can\s+you\s+|could\s+you\s+|would\s+you\s+)?"
        r"(?:please\s+)?"
        r"(?:now\s+)?"
        r"(?:tell\s+me\s+)?"
    )
    subbed = re.sub(prefix_pattern, "", cleaned).strip()
    return subbed if subbed else cleaned


class MemoryCommandHandler:
    """
    Handles natural language memory queries, deletions, and updates
    directly via MemoryService without requiring tool delegation.
    """

    def __init__(self, memory_service: MemoryService) -> None:
        self.memory_service = memory_service

    def is_memory_command(self, text: str) -> bool:
        """Check if an utterance is a memory management command."""
        normalized = strip_conversational_prefixes(text)
        if not normalized:
            return False

        # Guard: never intercept tasks, routines, meetings, reminders, or emails as memory commands
        if re.search(r"(?i)\b(?:task|tasks|todo|to-do|routine|routines|meeting|meetings|reminder|reminders|calendar|email|emails)\b", normalized):
            return False

        if RE_REMEMBER_MEMORY.match(normalized):
            return True

        if RE_FORGET_MEMORY.match(normalized):
            return True

        if RE_LIST_MEMORIES.match(normalized):
            return True

        if RE_QUERY_PREFERENCE.match(normalized):
            return True

        # For update, check if it contains explicit memory keywords or matches pattern
        if RE_UPDATE_MEMORY.match(normalized):
            lower = normalized.lower()
            if any(k in lower for k in ("schedule", "preference", "memory", "fact", "deadline", "hours", "routine", "email", "address", "phone", "birthday")):
                return True

        return False

    async def handle_command(self, text: str) -> Optional[str]:
        """
        Process a natural language memory command and return speech-ready response text.
        """
        normalized = strip_conversational_prefixes(text)

        # 0. Save / Remember Memory Command
        m_remember = RE_REMEMBER_MEMORY.match(normalized)
        if m_remember:
            fact = m_remember.group(1).strip().rstrip(".,!?")
            lower_fact = fact.lower()
            cat = (
                MemoryCategory.PREFERENCE
                if any(k in lower_fact for k in ("prefer", "preference", "like", "favorite", "mode", "theme", "love", "hate", "always"))
                else MemoryCategory.FACT
            )
            saved = await self.memory_service.store(
                content=fact,
                category=cat.value,
                metadata={"source": "user_explicit", "confidence": 1.0},
            )
            logger.info("Memory saved via command", content=fact, memory_id=saved.id, category=cat.value)
            return format_memory_confirmation(fact)

        # 1. Delete / Forget Memory Command
        m_forget = RE_FORGET_MEMORY.match(normalized)
        if m_forget:
            target_desc = m_forget.group(1).strip().rstrip(".,!?")
            deleted = await self.memory_service.delete_by_description(target_desc)
            if deleted:
                logger.info("Memory deleted via command", query=target_desc, memory_id=deleted.id)
                natural_content = convert_to_second_person(deleted.content)
                if deleted.content.startswith("User "):
                    return f"I've forgotten that: {deleted.content}"
                return f"I've forgotten that: {natural_content}."
            else:
                return f"I couldn't find a memory matching '{target_desc}'."

        # 2. List / Query Memories Command
        m_list = RE_LIST_MEMORIES.match(normalized)
        if m_list:
            # Extract category or specific topic if present in any of the regex capture groups
            groups = [g.strip().lower() for g in m_list.groups() if g]
            requested_cat: Optional[str] = None
            specific_topic: Optional[str] = None
            if groups:
                raw_cat = groups[0]
                requested_cat = CATEGORY_SYNONYMS.get(raw_cat, raw_cat)
                if requested_cat not in {"preference", "fact", "project", "person", "event", "knowledge", "memory", "all"}:
                    cleaned_topic = re.sub(r"^(?:my|your)\s+", "", raw_cat).strip()
                    specific_topic = cleaned_topic if cleaned_topic else raw_cat

            memories = []
            if requested_cat in {"preference", "fact", "project", "person", "event", "knowledge"}:
                memories = await self.memory_service.list_by_category(category=requested_cat)
            elif specific_topic:
                raw_memories = await self.memory_service.search(specific_topic, limit=5)
                # Filter to memories that specifically contain key topic words (e.g. 'coffee')
                topic_words = set(re.findall(r"\w+", specific_topic.lower()))
                stop_words = {"my", "your", "preference", "preferences", "fact", "facts", "about", "the"}
                meaningful_words = topic_words - stop_words
                filter_words = meaningful_words if meaningful_words else topic_words
                filtered = [
                    m for m in raw_memories
                    if any(w in m.content.lower() for w in filter_words)
                ]
                memories = filtered if filtered else (raw_memories[:1] if raw_memories else [])
            else:
                memories = await self.memory_service.list_by_category(category=None)

            if not memories:
                if specific_topic:
                    return f"I don't have any memories stored about your {specific_topic} yet."
                elif requested_cat:
                    return f"I don't have any {requested_cat} memories stored yet."
                return "I don't have any memories stored about you yet."

            if specific_topic:
                if len(memories) == 1:
                    content_clean = convert_to_second_person(memories[0].content)
                    return f"Regarding your {specific_topic}, {content_clean}."
                header = f"Regarding your {specific_topic}:"
                return format_memories_conversationally([m.content for m in memories], header)
            elif requested_cat:
                header = f"Here are your {requested_cat} memories:"
                return format_memories_conversationally([m.content for m in memories], header)
            else:
                header = "Here is what I remember about you:"
                return format_memories_conversationally([m.content for m in memories], header)

        # 3. Update Memory Command
        m_update = RE_UPDATE_MEMORY.match(normalized)
        if m_update:
            target_desc = m_update.group(1).strip()
            new_val = m_update.group(2).strip().rstrip(".,!?")

            # Infer category from target_desc if possible
            inferred_cat = "fact"
            for word in target_desc.lower().split():
                if word in CATEGORY_SYNONYMS:
                    inferred_cat = CATEGORY_SYNONYMS[word]
                    break

            # Format new content cleanly
            new_content = f"User {target_desc} is {new_val}." if not new_val.lower().startswith("user") else f"{new_val}."

            updated = await self.memory_service.update_by_description(target_desc, new_content)
            if updated:
                logger.info("Memory updated via command", target=target_desc, memory_id=updated.id)
                return f"I've updated that memory to: {updated.content}"
            else:
                # Store as new memory if not previously existing
                stored = await self.memory_service.store(content=new_content, category=inferred_cat)
                logger.info("Memory created via update command fallback", memory_id=stored.id, category=inferred_cat)
                return f"I've saved that as a new memory: {stored.content}"

        # 4. Direct Preference / Stored Fact Query (e.g. "What is my favorite coffee?", "What are my work hours?")
        m_pref = RE_QUERY_PREFERENCE.match(normalized)
        if m_pref:
            topic = (m_pref.group(1) or m_pref.group(2) or "").strip().rstrip(".,!?")
            if topic:
                raw_memories = await self.memory_service.search(topic, limit=3)
                if raw_memories:
                    mem = raw_memories[0]
                    content = mem.content.strip().rstrip(".,!?")
                    if content.lower().startswith("user "):
                        content = content[5:].strip()
                    natural_fact = convert_to_second_person(content)
                    if not natural_fact.lower().startswith("your ") and not natural_fact.lower().startswith("you "):
                        natural_fact = f"your {natural_fact}"
                    natural_fact = re.sub(r"\b(\d+)\s*(am|pm)\b", lambda m: f"{m.group(1)} {m.group(2).upper()}", natural_fact, flags=re.IGNORECASE)
                    spoken = natural_fact[0].upper() + natural_fact[1:] + "."
                    return spoken

        return None
