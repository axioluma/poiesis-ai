"""
Unit tests for ChromaVectorStore, Local EmbeddingProvider, and TextChunker (TASK-022 & PRD Section 18-19).
Verifies:
- 100% local embedding generation using ONNX without external API calls
- 200-token chunking with 30-token overlap for long notes
- Atomic facts/preferences preservation without chunking
- Category collections isolation and search
- Persistence across application restarts
- Scaling test: Storing 100 memories and searching for a target returns it in top 3
"""
from pathlib import Path
import pytest
from poiesis.memory.budget import estimate_tokens
from poiesis.memory.vector.chroma import ChromaVectorStore
from poiesis.memory.vector.embeddings import EmbeddingProvider, TextChunker


def test_local_embedding_provider():
    """Verify local ONNX embeddings generate 384-dimensional vectors without external APIs."""
    provider = EmbeddingProvider()

    emb = provider.embed_text("Poiesis voice assistant architecture")
    assert isinstance(emb, list)
    assert len(emb) == 384
    assert all(isinstance(x, float) for x in emb)

    # Batch embedding
    batch_embs = provider.embed_documents(["First query", "Second query"])
    assert len(batch_embs) == 2
    assert len(batch_embs[0]) == 384
    assert len(batch_embs[1]) == 384


def test_text_chunker_atomic_categories():
    """Verify atomic categories (preference, fact, person) <= 200 tokens are preserved whole."""
    chunker = TextChunker()

    pref_text = "The user prefers dark mode for all terminal applications and IDEs."
    chunks = chunker.chunk(pref_text, category="preference", parent_id="pref_001")

    assert len(chunks) == 1
    c_id, c_text, c_meta = chunks[0]
    assert c_id == "pref_001"
    assert c_text == pref_text
    assert c_meta["is_chunked"] is False
    assert c_meta["total_chunks"] == 1
    assert c_meta["category"] == "preference"


def test_text_chunker_overlapping_windows():
    """
    Acceptance criterion:
    - Text exceeding 200 tokens is cleanly split into overlapping chunks (200 tokens, 30 overlap) with consistent metadata.
    """
    chunker = TextChunker(chunk_size=200, chunk_overlap=30)

    # Generate a long text (~450 tokens)
    sentence = "Artificial intelligence agents operate autonomously using local tools and deterministic policies. "
    long_text = sentence * 25

    token_count = estimate_tokens(long_text)
    assert token_count > 200, f"Expected text > 200 tokens, got {token_count}"

    chunks = chunker.chunk(
        text=long_text,
        category="knowledge",
        metadata={"source": "whitepaper.pdf"},
        parent_id="doc_xyz",
    )

    assert len(chunks) >= 2
    for idx, (c_id, c_text, c_meta) in enumerate(chunks):
        c_tokens = estimate_tokens(c_text)
        assert c_tokens <= 200, f"Chunk {idx} exceeded 200 tokens: {c_tokens}"
        assert c_meta["parent_id"] == "doc_xyz"
        assert c_meta["chunk_index"] == idx
        assert c_meta["total_chunks"] == len(chunks)
        assert c_meta["is_chunked"] is True
        assert c_meta["source"] == "whitepaper.pdf"

    # Verify consecutive chunks have overlapping text
    c0_words = set(chunks[0][1].split())
    c1_words = set(chunks[1][1].split())
    overlap_words = c0_words.intersection(c1_words)
    assert len(overlap_words) > 5, "Expected significant word overlap between consecutive chunks"


@pytest.mark.asyncio
async def test_chromadb_category_collections(tmp_path: Path):
    """Verify distinct category collections isolate and retrieve appropriate memories."""
    store = ChromaVectorStore(persist_directory=tmp_path / "cat_chroma")

    # Store preference, project, and fact
    await store.add("pref_1", "User prefers hot black coffee in the morning.", metadata={"category": "preference"})
    await store.add("proj_1", "Project Orion launch date is scheduled for Q4.", metadata={"category": "project"})
    await store.add("fact_1", "User lives in Vancouver, British Columbia.", metadata={"category": "fact"})

    # Search specifically in preferences
    pref_results = await store.search("coffee beverage", category="preference", limit=2)
    assert len(pref_results) > 0
    assert "coffee" in pref_results[0][1].lower()
    assert pref_results[0][2]["category"] == "preference"

    # Search specifically in projects
    proj_results = await store.search("launch timeline Orion", category="project", limit=2)
    assert len(proj_results) > 0
    assert "orion" in proj_results[0][1].lower()

    # Cross-category search (category=None) returns best semantic match across all collections
    all_results = await store.search("Where is the user located?", category=None, limit=1)
    assert len(all_results) > 0
    assert "vancouver" in all_results[0][1].lower()


@pytest.mark.asyncio
async def test_chromadb_persistence_across_restarts(tmp_path: Path):
    """
    Acceptance criterion:
    - ChromaDB data persists between application restarts.
    """
    persist_dir = tmp_path / "restart_chroma"

    # 1. First run: initialize and store records
    store1 = ChromaVectorStore(persist_directory=persist_dir)
    await store1.add("id_persistent_1", "The secret encryption key passphrase is blue-dolphin-42.", metadata={"category": "fact"})
    count1 = await store1.count()
    assert count1 >= 1

    # 2. Simulate restart: instantiate new store pointing to identical persist directory
    store2 = ChromaVectorStore(persist_directory=persist_dir)
    count2 = await store2.count()
    assert count2 == count1

    results = await store2.search("What is the passphrase?", limit=1)
    assert len(results) > 0
    assert "blue-dolphin-42" in results[0][1]


@pytest.mark.asyncio
async def test_storing_100_memories_and_retrieval_top_3(tmp_path: Path):
    """
    Acceptance criterion:
    - Storing 100 memories and searching for one returns the correct result in the top 3.
    """
    store = ChromaVectorStore(persist_directory=tmp_path / "scale_chroma")

    # Generate 100 diverse memories
    topics = [
        "User likes Italian pasta with pomodoro sauce.",
        "User enjoys hiking in national parks during autumn.",
        "User works on distributed consensus algorithms in Rust.",
        "User travels to Japan every two years for vacation.",
        "User listens to classical piano music while writing code.",
    ]

    for i in range(100):
        topic = topics[i % len(topics)]
        text = f"Record {i}: {topic} Details include random identifier {i * 7}."
        cat = "preference" if i % 2 == 0 else "fact"
        await store.add(f"mem_{i}", text, metadata={"category": cat, "record_num": i})

    # Store a unique target memory
    target_id = "target_special_memory"
    target_text = "The user has a golden retriever dog named Barnaby who loves swimming."
    await store.add(target_id, target_text, metadata={"category": "fact"})

    total_count = await store.count()
    assert total_count >= 101

    # Search for the target memory using a natural language query
    search_query = "What is the name and breed of the user's dog?"
    results = await store.search(search_query, limit=3)

    assert len(results) > 0
    result_ids = [r[0] for r in results]
    result_texts = [r[1] for r in results]

    # Target must be in top 3
    assert target_id in result_ids, f"Target '{target_id}' not found in top 3: {result_ids}"
    assert any("Barnaby" in t for t in result_texts)
