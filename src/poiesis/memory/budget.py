"""
Prompt Token Budgeting and Estimation (TASK-021 & PRD Section 18).
Guarantees prompt size stays within strict limits to protect < 800 ms TTFA.
Limits:
- System + Skin Prompt: max 400 tokens
- Tool Schemas: max 700 tokens
- Retrieved Memory Context: max 300 tokens
- Recent Conversation Turns: max 800 tokens
- Current User Utterance: max 150 tokens
- Total Prompt Budget: ~2,500 tokens
"""
from typing import List, Tuple
from poiesis.core.message import Message, Role

# Strict limits defined in PRD Section 18 and TASK-021
MAX_SYSTEM_SKIN_TOKENS = 400
MAX_TOOL_SCHEMA_TOKENS = 700
MAX_MEMORY_CONTEXT_TOKENS = 300
MAX_RECENT_TURNS_TOKENS = 800
MAX_USER_UTTERANCE_TOKENS = 150
MAX_TOTAL_PROMPT_TOKENS = 2500


def estimate_tokens(text: str) -> int:
    """
    Fast and deterministic token estimation for prompt budgeting.
    Standard rule-of-thumb: ~3.8 characters per token for English text.
    """
    if not text:
        return 0
    # Combine character length and word count for accurate lower bound estimation
    chars = len(text)
    words = len(text.split())
    # 1 token is approx 0.75 words or ~4 characters
    return max(int(chars / 3.8), words)


def truncate_to_tokens(text: str, max_tokens: int) -> str:
    """
    Truncate text on clean word boundaries to strictly not exceed max_tokens.
    Uses binary search over word boundaries for optimal fit in O(log N).
    """
    if not text or estimate_tokens(text) <= max_tokens:
        return text

    words = text.split()
    low = 0
    high = len(words)
    best = ""

    while low <= high:
        mid = (low + high) // 2
        candidate = " ".join(words[:mid])
        if estimate_tokens(candidate) <= max_tokens:
            best = candidate
            low = mid + 1
        else:
            high = mid - 1

    return best


def fit_conversation_turns_to_budget(
    messages: List[Message],
    max_tokens: int = MAX_RECENT_TURNS_TOKENS,
) -> List[Message]:
    """
    Apply a sliding window backwards from the most recent turn so total
    conversation history does not exceed the allotted token budget.
    """
    if not messages:
        return []

    selected: List[Message] = []
    accumulated_tokens = 0

    # Traverse backwards (newest to oldest)
    for msg in reversed(messages):
        tokens = estimate_tokens(msg.content or "")
        if accumulated_tokens + tokens > max_tokens:
            # If even the single newest turn exceeds budget, truncate it
            if not selected:
                truncated_content = truncate_to_tokens(msg.content or "", max_tokens)
                selected.append(
                    Message(
                        role=msg.role,
                        content=truncated_content,
                        tool_calls=msg.tool_calls,
                        tool_call_id=msg.tool_call_id,
                        metadata=msg.metadata,
                    )
                )
            break
        selected.append(msg)
        accumulated_tokens += tokens

    # Restore chronological order
    selected.reverse()
    return selected
