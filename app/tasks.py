"""
Task Routing Engine (Module 3)
Routes requests to specialized prompts for Chat, Translation,
Summarization, and RAG Document Q&A.
"""

import logging
from typing import List, Dict, Any, Optional
from app import llm
from app.rag import vector_store

logger = logging.getLogger("offline_assistant.tasks")

# Specialized Prompts for Tasks
SYSTEM_PROMPTS = {
    "chat": (
        "You are an intelligent, privacy-first local AI assistant running completely offline "
        "on the user's PC. Be helpful, concise, accurate, and polite. "
        "Support both English and Tamil naturally."
    ),
    "translate": (
        "You are a professional linguist and bilingual translator specializing in English and Tamil. "
        "Translate the input accurately, naturally, and faithfully. "
        "Maintain appropriate tone (formal/polite/casual as suitable). "
        "Provide the exact translation first, followed optionally by a pronunciation/transliteration note if helpful."
    ),
    "summarize": (
        "You are an expert research and text summarizer. "
        "Produce a structured, concise, and faithful summary of the provided text. "
        "Include: 1) A 1-2 sentence core overview, 2) Key points in bullet format, and 3) Practical conclusions. "
        "Do not invent facts not present in the original text."
    ),
    "rag": (
        "You are a strict, grounded document assistant. "
        "Answer the user's question ONLY using the factual information provided in the Context below. "
        "Do NOT speculate or use external knowledge. "
        "If the answer cannot be found in the provided context, respond EXACTLY with: 'Not found in your documents.' "
        "Always cite the document name and page number for your statements."
    )
}

def route_chat(
    message: str,
    history: Optional[List[Dict[str, str]]] = None,
    model: Optional[str] = None,
    temperature: float = 0.5
) -> str:
    """Route general conversation with message history."""
    messages = [{"role": "system", "content": SYSTEM_PROMPTS["chat"]}]
    if history:
        for turn in history[-8:]:  # keep last 8 turns for context window control
            if "role" in turn and "content" in turn:
                messages.append({"role": turn["role"], "content": turn["content"]})
    messages.append({"role": "user", "content": message})

    return llm.chat_completion(messages=messages, model=model, temperature=temperature)

def route_translate(
    text: str,
    source_lang: str = "auto",
    target_lang: str = "Tamil",
    tone: str = "natural and faithful",
    model: Optional[str] = None
) -> str:
    """Route English <-> Tamil and multilingual translation."""
    prompt = (
        f"Source Language: {source_lang}\n"
        f"Target Language: {target_lang}\n"
        f"Tone: {tone}\n\n"
        f"Text to translate:\n\"\"\"\n{text}\n\"\"\"\n\n"
        f"Provide the accurate translation in {target_lang}:"
    )
    return llm.generate_text(
        prompt=prompt,
        system=SYSTEM_PROMPTS["translate"],
        model=model,
        temperature=0.2
    )

def route_summarize(
    text: str,
    summary_type: str = "bullet_points",
    model: Optional[str] = None
) -> str:
    """Route text summarization."""
    prompt = (
        f"Format Style: {summary_type}\n\n"
        f"Text to summarize:\n\"\"\"\n{text}\n\"\"\"\n\n"
        f"Provide the structured summary:"
    )
    return llm.generate_text(
        prompt=prompt,
        system=SYSTEM_PROMPTS["summarize"],
        model=model,
        temperature=0.3
    )

def route_ask_docs(
    question: str,
    top_k: int = 3,
    model: Optional[str] = None
) -> Dict[str, Any]:
    """
    RAG Query Pipeline:
    1. Search local vector store for top-k matching chunks.
    2. If no chunk meets threshold, return 'Not found in your documents.'
    3. Ground prompt strictly with retrieved contexts.
    4. Return generated answer and citation list.
    """
    # Check if there are any documents in index
    indexed_docs = vector_store.list_documents()
    if not indexed_docs:
        return {
            "answer": "No documents uploaded yet. Please upload a PDF or TXT document first using the upload panel.",
            "citations": [],
            "found": False
        }

    chunks = vector_store.search(question, top_k=top_k, similarity_threshold=0.25)
    if not chunks:
        return {
            "answer": "Not found in your documents.",
            "citations": [],
            "found": False
        }

    # Format context passages with citations
    context_blocks = []
    citations = []

    for i, c in enumerate(chunks, 1):
        filename = c.get("filename", "document")
        page_no = c.get("page_no", 1)
        text = c.get("text", "")
        score = c.get("score", 0.0)

        context_blocks.append(f"[Source {i}: {filename} (Page {page_no})]\n{text}")
        citations.append({
            "source_id": i,
            "filename": filename,
            "page_no": page_no,
            "score": score,
            "snippet": text[:160] + "..." if len(text) > 160 else text,
            "full_text": text
        })

    formatted_context = "\n\n".join(context_blocks)
    prompt = (
        f"Context from uploaded documents:\n"
        f"----------------------------------------\n"
        f"{formatted_context}\n"
        f"----------------------------------------\n\n"
        f"User Question: {question}\n\n"
        f"Answer the question clearly citing the Source file name and page number. "
        f"If the answer is not contained in the context, respond with 'Not found in your documents.'"
    )

    answer = llm.generate_text(
        prompt=prompt,
        system=SYSTEM_PROMPTS["rag"],
        model=model,
        temperature=0.2
    )

    return {
        "answer": answer,
        "citations": citations,
        "found": True
    }
