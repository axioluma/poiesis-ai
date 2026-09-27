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

def format_memory_confirmation(fact: str) -> str:
    """Format memory confirmation naturally by converting first-person pronouns to second-person."""
    words = fact.strip().split()
    converted_words = []
    pronoun_map = {
        "my": "your",
        "i": "you",
        "me": "you",
        "mine": "yours",
        "myself": "yourself",
        "am": "are",
    }
    for w in words:
        lower_w = w.lower().rstrip(".,!?")
        punct = w[len(lower_w):]
        if lower_w in pronoun_map:
            rep = pronoun_map[lower_w]
            converted_words.append(rep + punct)
        else:
            converted_words.append(w)
    natural_fact = " ".join(converted_words)
    return f"I'll remember that {natural_fact}."

RE_REMEMBER_MEMORY = re.compile(
    r"(?i)^(?:please\s+)?(?:remember\s+(?:that|about)?|keep\s+in\s+mind\s+that|save\s+(?:the\s+)?memory\s+that)\s+(.+)$"
)

RE_FORGET_MEMORY = re.compile(
    r"(?i)^(?:please\s+)?(?:forget\s+(?:that|about)?|delete\s+(?:the\s+)?memory\s+(?:about|that)?|"
    r"remove\s+(?:the\s+)?memory\s+(?:about|that)?|erase\s+(?:the\s+)?memory\s+(?:about|that)?)\s+(.+)$"
)

RE_UPDATE_MEMORY = re.compile(
    r"(?i)^(?:please\s+)?(?:update|change)\s+(?:my\s+)?(.+?)\s+to\s+(.+)$"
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
    """Strip common conversational prefixes like 'ok now tell me', 'can you please', etc."""
    cleaned = text.strip()
    prefix_pattern = r"(?i)^(?:ok\s+|okay\s+|hey\s+|so\s+|well\s+)?(?:please\s+)?(?:can\s+you\s+|could\s+you\s+)?(?:now\s+)?(?:tell\s+me\s+)?"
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

        if RE_REMEMBER_MEMORY.match(normalized):
            return True

        if RE_FORGET_MEMORY.match(normalized):
            return True

        if RE_LIST_MEMORIES.match(normalized):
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
                return f"I've forgotten that: {deleted.content}"
            else:
                return f"I couldn't find a memory matching '{target_desc}'."

        # 2. List / Query Memories Command
        m_list = RE_LIST_MEMORIES.match(normalized)
        if m_list:
            # Extract category if present in any of the regex capture groups
            groups = [g.strip().lower() for g in m_list.groups() if g]
            requested_cat: Optional[str] = None
            if groups:
                raw_cat = groups[0]
                requested_cat = CATEGORY_SYNONYMS.get(raw_cat, raw_cat)

            memories = await self.memory_service.list_by_category(category=requested_cat)
            if not memories and requested_cat:
                # If exact category didn't match, attempt semantic search for the requested topic
                memories = await self.memory_service.search(requested_cat, limit=5)

            if not memories:
                if requested_cat:
                    return f"I don't have any {requested_cat} memories stored yet."
                return "I don't have any memories stored about you yet."

            if requested_cat:
                lines = [f"Here are your {requested_cat} memories:"]
                for mem in memories:
                    lines.append(f"- {mem.content}")
            else:
                lines = ["Here is what I remember about you:"]
                for mem in memories:
                    lines.append(f"- [{mem.category.capitalize()}] {mem.content}")

            return "\n".join(lines)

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

        return None
