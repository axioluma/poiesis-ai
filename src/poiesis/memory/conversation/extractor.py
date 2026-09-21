"""
Memory Extraction & Filtering (TASK-023 & PRD Section 19).
Analyzes recent conversation turns using the LLM to extract durable, high-confidence facts,
user preferences, project details, and persistent decisions while rejecting ephemeral chatter.
"""
import json
import re
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field

from poiesis.core.message import Message, Role
from poiesis.llm.client import BaseLLMClient
from poiesis.memory.conversation.store import ConversationStore
from poiesis.memory.models import Memory, MemoryCategory
from poiesis.memory.service import MemoryService
from poiesis.observability.logging import get_logger

logger = get_logger("memory.conversation.extractor")


class ExtractedMemoryItem(BaseModel):
    """A single durable memory extracted from conversation history."""
    category: str = Field(
        default="fact",
        description="Category: preference, fact, project, person, event, or knowledge",
    )
    content: str = Field(
        ...,
        description="Durable, long-term personal fact, user preference, or decision. Must NOT contain ephemeral chatter or temporary states.",
    )


class MemoryExtractionResult(BaseModel):
    """Container for memories extracted from conversation turns."""
    memories: List[ExtractedMemoryItem] = Field(
        default_factory=list,
        description="List of durable memories extracted from the conversation turns. Empty if no durable facts were mentioned.",
    )


EXTRACTION_SYSTEM_PROMPT = """You are a long-term memory extraction assistant for Poiesis.
Your job is to analyze recent conversation turns and extract ONLY durable, high-confidence facts, preferences, projects, people, or persistent decisions.

Rules for Extraction:
1. ONLY EXTRACT DURABLE INFORMATION:
   - User preferences: e.g. "User prefers green tea over coffee", "User prefers morning meetings after 10 AM", "User uses dark mode"
   - Personal facts: e.g. "User works 9 to 6", "User lives in Seattle", "User has a golden retriever"
   - Projects: e.g. "User is developing project Poiesis", "Project Apollo deadline is Dec 15th"
   - People / Relationships: e.g. "Alice is user's manager", "Bob is the frontend engineer"
   - Decisions: e.g. "Team decided to use SQLite for persistence"

2. STRICTLY IGNORE EPHEMERAL CHATTER & TRANSIENT STATES:
   - Temporary physical or mental states (e.g. "I'm tired", "I am exhausted", "I feel sick", "I'm hungry") -> DO NOT EXTRACT
   - Greetings, thanks, or politeness (e.g. "Hello", "Hi there", "Thanks for your help", "Good morning") -> DO NOT EXTRACT
   - Transient immediate queries (e.g. "What time is it?", "What is the weather?", "Can you write a poem?") -> DO NOT EXTRACT
   - Fleeting opinions or conversational filler -> DO NOT EXTRACT

3. CATEGORIES:
   - Must be one of: preference, fact, project, person, event, knowledge

If there are no durable facts, return an empty list of memories.
"""

# Regex patterns for fast rule-based ephemeral filtering
EPHEMERAL_PATTERNS = [
    re.compile(r"\b(tired|exhausted|sleepy|hungry|thirsty|sick|bored)\b", re.IGNORECASE),
    re.compile(r"\b(hello|hi\b|hey\b|good morning|good evening|good afternoon)\b", re.IGNORECASE),
    re.compile(r"\b(thanks|thank you|appreciate it|you're welcome)\b", re.IGNORECASE),
    re.compile(r"\b(what time is it|what is the time|current weather|weather today)\b", re.IGNORECASE),
]

VALID_CATEGORIES = {cat.value for cat in MemoryCategory}


class MemoryExtractor:
    """
    Extracts durable memories from conversation turns and stores them in MemoryService.
    Applies both LLM-guided extraction prompts and deterministic filtering policies.
    """

    def __init__(
        self,
        llm: BaseLLMClient,
        memory_service: MemoryService,
    ) -> None:
        self.llm = llm
        self.memory_service = memory_service

    def is_ephemeral_content(self, text: str) -> bool:
        """
        Check if a candidate memory text represents ephemeral chatter or temporary states.
        """
        stripped = text.strip()
        if len(stripped) < 6:
            return True

        # Check for matching ephemeral patterns
        for pattern in EPHEMERAL_PATTERNS:
            if pattern.search(stripped):
                # Ensure it's not a negated durable preference (e.g., "User dislikes morning meetings")
                if "prefer" not in stripped.lower() and "work" not in stripped.lower() and "project" not in stripped.lower():
                    return True

        return False

    def sanitize_category(self, category: str) -> str:
        """Normalize and validate extracted category against allowed categories."""
        cat_lower = (category or "").strip().lower()
        if cat_lower in VALID_CATEGORIES:
            return cat_lower
        return "fact"

    async def extract_and_store(self, turns: List[Message]) -> List[Memory]:
        """
        Analyze the given conversation turns, extract durable memories via the LLM,
        filter out ephemeral noise, and persist them via MemoryService.store().
        """
        if not turns:
            return []

        # Filter out system messages and pure conversational whitespace
        valid_turns = [t for t in turns if t.role != Role.SYSTEM and t.content and t.content.strip()]
        if not valid_turns:
            return []

        # Format turns into dialogue text
        formatted_dialogue: List[str] = []
        for t in valid_turns:
            role_label = "User" if t.role == Role.USER else "Assistant"
            formatted_dialogue.append(f"{role_label}: {t.content.strip()}")

        dialogue_text = "\n".join(formatted_dialogue)

        messages = [
            Message(role=Role.SYSTEM, content=EXTRACTION_SYSTEM_PROMPT),
            Message(
                role=Role.USER,
                content=f"Extract durable memories from this conversation:\n\n{dialogue_text}",
            ),
        ]

        extracted_items: List[ExtractedMemoryItem] = []

        try:
            # First try structured extraction
            result = await self.llm.generate_structured(messages, MemoryExtractionResult)
            extracted_items = result.memories
        except Exception as struct_err:
            logger.debug(
                "generate_structured failed or not supported, falling back to JSON parsing",
                error=str(struct_err),
            )
            # Fallback to standard generate with manual JSON parse
            try:
                response = await self.llm.generate(messages)
                content = (response.content or "").strip()
                # Remove markdown codeblock wrapper if present
                if content.startswith("```"):
                    lines = content.splitlines()
                    if len(lines) >= 2 and lines[-1].startswith("```"):
                        content = "\n".join(lines[1:-1]).strip()
                data = json.loads(content)
                if isinstance(data, dict) and "memories" in data:
                    extracted_items = [ExtractedMemoryItem(**item) for item in data["memories"]]
                elif isinstance(data, list):
                    extracted_items = [ExtractedMemoryItem(**item) for item in data]
            except Exception as parse_err:
                logger.warning("Failed to extract memories from conversation", error=str(parse_err))
                return []

        if not extracted_items:
            return []

        stored_memories: List[Memory] = []
        for item in extracted_items:
            # Policy check: discard ephemeral chatter
            if self.is_ephemeral_content(item.content):
                logger.debug("Filtered out ephemeral memory candidate", candidate=item.content)
                continue

            category = self.sanitize_category(item.category)
            stored = await self.memory_service.store(
                content=item.content.strip(),
                category=category,
                metadata={"extracted_from": "conversation"},
            )
            stored_memories.append(stored)
            logger.info("Extracted and stored durable memory", memory_id=stored.id, category=category)

        return stored_memories

    async def extract_from_session(
        self,
        store: ConversationStore,
        session_id: Optional[str] = None,
        last_n_turns: int = 6,
    ) -> List[Memory]:
        """
        Extract durable memories from the latest N turns of a conversation session.
        """
        recent_turns = await store.get_recent_turns(
            session_id=session_id,
            limit=last_n_turns,
        )
        return await self.extract_and_store(recent_turns)
