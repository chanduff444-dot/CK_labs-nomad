"""memory.py - Local memory management engine for Chandu AI Lab.

Provides conversation history, long-term facts, project-specific memory,
unified search, export/import, and optional encrypted storage.
All data stored as JSON files under PORTABLE_ROOT/data/memory/.
"""

import hashlib
import json
import math
import os
import re
import shutil
import tempfile
import threading
import time
import uuid
from collections import Counter
from pathlib import Path

# ---------------------------------------------------------------------------
# Optional encryption via cryptography.fernet; falls back to XOR cipher
# ---------------------------------------------------------------------------
try:
    from cryptography.fernet import Fernet as _Fernet  # type: ignore

    _HAS_FERNET = True
except ImportError:
    _HAS_FERNET = False

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
_HERE = Path(__file__).resolve().parent
_ROOT = Path(os.environ.get("PORTABLE_ROOT", str(_HERE.parent)))
MEMORY_DIR = _ROOT / "data" / "memory"
CONVERSATIONS_DIR = MEMORY_DIR / "conversations"
PROJECTS_DIR = MEMORY_DIR / "projects"
LONG_TERM_FILE = MEMORY_DIR / "long_term.json"

# Ensure directories exist on import
for _d in (MEMORY_DIR, CONVERSATIONS_DIR, PROJECTS_DIR):
    _d.mkdir(parents=True, exist_ok=True)

# ---------------------------------------------------------------------------
# Thread-safe atomic write helpers
# ---------------------------------------------------------------------------
_file_lock = threading.Lock()


def _atomic_write(path: Path, data: str) -> None:
    """Write *data* to *path* atomically using a temp-file + rename."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(data)
        # On Windows, target must not exist for os.rename; use replace.
        shutil.move(tmp, str(path))
    except Exception:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def _read_json(path: Path, default=None):
    """Read JSON from *path*, returning *default* if missing / corrupt."""
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def _write_json(path: Path, obj) -> None:
    """Atomically write *obj* as pretty JSON to *path*."""
    with _file_lock:
        _atomic_write(path, json.dumps(obj, indent=2, ensure_ascii=False))


# ---------------------------------------------------------------------------
# Encryption helpers
# ---------------------------------------------------------------------------

def _derive_key(password: str) -> bytes:
    """Derive a 32-byte key from *password* using SHA-256."""
    return hashlib.sha256(password.encode("utf-8")).digest()


def _xor_bytes(data: bytes, key: bytes) -> bytes:
    """Simple repeating-XOR cipher."""
    kl = len(key)
    return bytes(b ^ key[i % kl] for i, b in enumerate(data))


def encrypt(plaintext: str, password: str) -> str:
    """Encrypt *plaintext* and return a base-64 encoded string."""
    if _HAS_FERNET:
        import base64
        fkey = base64.urlsafe_b64encode(_derive_key(password))
        return _Fernet(fkey).encrypt(plaintext.encode("utf-8")).decode("ascii")
    # Fallback: XOR + base64
    import base64
    ct = _xor_bytes(plaintext.encode("utf-8"), _derive_key(password))
    return base64.b64encode(ct).decode("ascii")


def decrypt(ciphertext: str, password: str) -> str:
    """Decrypt a string produced by :func:`encrypt`."""
    if _HAS_FERNET:
        import base64
        fkey = base64.urlsafe_b64encode(_derive_key(password))
        return _Fernet(fkey).decrypt(ciphertext.encode("ascii")).decode("utf-8")
    import base64
    ct = base64.b64decode(ciphertext.encode("ascii"))
    return _xor_bytes(ct, _derive_key(password)).decode("utf-8")


# ===================================================================
# 1. Conversation history storage
# ===================================================================

def _conversation_path(cid: str) -> Path:
    return CONVERSATIONS_DIR / f"{cid}.json"


def _auto_title(first_message: str, max_len: int = 60) -> str:
    """Generate a short title from the first user message."""
    title = first_message.strip().replace("\n", " ")
    if len(title) > max_len:
        title = title[:max_len].rsplit(" ", 1)[0] + "…"
    return title or "Untitled"


def save_conversation(messages: list, *, cid: str | None = None,
                       title: str | None = None,
                       password: str | None = None) -> dict:
    """Save (or update) a conversation session.

    Parameters
    ----------
    messages : list[dict]
        Each dict has keys *role*, *content*, and optionally *timestamp*.
    cid : str, optional
        Conversation ID.  Auto-generated if ``None``.
    title : str, optional
        Session title.  Auto-generated from first message if ``None``.
    password : str, optional
        If given, the session JSON is encrypted before writing.

    Returns the saved session dict (without decryption wrapper).
    """
    now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    cid = cid or str(uuid.uuid4())
    path = _conversation_path(cid)

    # Normalise messages: ensure each has a timestamp
    for msg in messages:
        msg.setdefault("timestamp", now)

    existing = _read_json(path)
    if existing and password:
        # Existing might be encrypted wrapper
        try:
            existing = json.loads(decrypt(existing["encrypted"], password))
        except Exception:
            existing = None

    created_at = (existing or {}).get("created_at", now)
    if title is None:
        first_user = next((m["content"] for m in messages if m.get("role") == "user"), "")
        title = (existing or {}).get("title") or _auto_title(first_user)

    session = {
        "id": cid,
        "title": title,
        "messages": messages,
        "created_at": created_at,
        "updated_at": now,
    }

    if password:
        payload = {"encrypted": encrypt(json.dumps(session, ensure_ascii=False), password)}
        _write_json(path, payload)
    else:
        _write_json(path, session)

    return session


def get_conversation(cid: str, *, password: str | None = None) -> dict | None:
    """Return the session dict for *cid*, or ``None``."""
    data = _read_json(_conversation_path(cid))
    if data is None:
        return None
    if "encrypted" in data:
        if password is None:
            return {"id": cid, "encrypted": True, "error": "password required"}
        try:
            data = json.loads(decrypt(data["encrypted"], password))
        except Exception:
            return {"id": cid, "encrypted": True, "error": "decryption failed"}
    return data


def list_conversations() -> list[dict]:
    """Return a list of ``{id, title, created_at, updated_at, message_count}``."""
    result = []
    for p in sorted(CONVERSATIONS_DIR.glob("*.json"), key=lambda x: x.stat().st_mtime, reverse=True):
        data = _read_json(p)
        if data is None:
            continue
        if "encrypted" in data:
            result.append({"id": p.stem, "title": "(encrypted)", "encrypted": True})
            continue
        result.append({
            "id": data.get("id", p.stem),
            "title": data.get("title", ""),
            "created_at": data.get("created_at", ""),
            "updated_at": data.get("updated_at", ""),
            "message_count": len(data.get("messages", [])),
        })
    return result


def delete_conversation(cid: str) -> bool:
    """Delete the conversation file.  Returns ``True`` if removed."""
    path = _conversation_path(cid)
    if path.exists():
        with _file_lock:
            path.unlink()
        return True
    return False


# ===================================================================
# 2. Long-term memory (facts)
# ===================================================================

def _load_facts() -> list[dict]:
    return _read_json(LONG_TERM_FILE, [])


def _save_facts(facts: list[dict]) -> None:
    _write_json(LONG_TERM_FILE, facts)


def add_fact(fact: str, *, source_conversation_id: str | None = None,
             tags: list[str] | None = None) -> dict:
    """Add a fact to long-term memory.  Returns the new entry."""
    facts = _load_facts()
    entry = {
        "id": str(uuid.uuid4()),
        "fact": fact,
        "source_conversation_id": source_conversation_id,
        "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "tags": tags or [],
    }
    facts.append(entry)
    _save_facts(facts)
    return entry


def list_facts() -> list[dict]:
    """Return all long-term facts."""
    return _load_facts()


def delete_fact(fact_id: str) -> bool:
    """Delete a fact by ID.  Returns ``True`` if removed."""
    facts = _load_facts()
    new = [f for f in facts if f["id"] != fact_id]
    if len(new) == len(facts):
        return False
    _save_facts(new)
    return True


def search_facts(query: str, top_k: int = 10) -> list[dict]:
    """Search facts using simple TF-IDF cosine similarity."""
    facts = _load_facts()
    if not facts or not query.strip():
        return []
    return _tfidf_rank(query, [(f["id"], f["fact"]) for f in facts], top_k, facts)


# ===================================================================
# 3. Project-specific memory
# ===================================================================

def _project_path(name: str) -> Path:
    safe = re.sub(r'[^\w\-]', '_', name.strip().lower())
    return PROJECTS_DIR / f"{safe}.json"


def _load_project(name: str) -> dict | None:
    return _read_json(_project_path(name))


def save_project(name: str, *, notes: list[str] | None = None,
                 decisions: list[str] | None = None,
                 context: str | None = None) -> dict:
    """Create or update a project memory."""
    now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    existing = _load_project(name) or {
        "name": name,
        "notes": [],
        "decisions": [],
        "context": "",
        "created_at": now,
    }
    if notes is not None:
        existing["notes"] = notes
    if decisions is not None:
        existing["decisions"] = decisions
    if context is not None:
        existing["context"] = context
    existing["updated_at"] = now
    _write_json(_project_path(name), existing)
    return existing


def get_project(name: str) -> dict | None:
    return _load_project(name)


def list_projects() -> list[dict]:
    """Return summary list of all projects."""
    result = []
    for p in sorted(PROJECTS_DIR.glob("*.json")):
        data = _read_json(p)
        if data:
            result.append({
                "name": data.get("name", p.stem),
                "notes_count": len(data.get("notes", [])),
                "decisions_count": len(data.get("decisions", [])),
                "updated_at": data.get("updated_at", ""),
            })
    return result


def delete_project(name: str) -> bool:
    path = _project_path(name)
    if path.exists():
        with _file_lock:
            path.unlink()
        return True
    return False


# ===================================================================
# 4. Unified search across all memory types
# ===================================================================

def _tokenize(text: str) -> list[str]:
    """Lowercase whitespace tokeniser with minimal normalisation."""
    return re.findall(r"[a-z0-9]+", text.lower())


def _tfidf_rank(query: str, docs: list[tuple], top_k: int,
                source_records: list[dict] | None = None) -> list[dict]:
    """Rank *docs* (list of (id, text)) by TF-IDF cosine similarity to *query*.

    Returns up to *top_k* results as dicts with *id*, *score*, and optionally
    merged source record fields.
    """
    q_tokens = _tokenize(query)
    if not q_tokens:
        return []

    # Build corpus token lists
    corpus_tokens = [_tokenize(text) for _, text in docs]
    n_docs = len(docs)

    # IDF
    df: Counter = Counter()
    for toks in corpus_tokens:
        df.update(set(toks))

    idf = {}
    for t in set(q_tokens):
        idf[t] = math.log((n_docs + 1) / (df.get(t, 0) + 1)) + 1

    # Score each doc
    scored = []
    for idx, toks in enumerate(corpus_tokens):
        if not toks:
            continue
        tf = Counter(toks)
        doc_len = len(toks)
        dot = 0.0
        d_norm = 0.0
        q_norm = 0.0
        for qt in set(q_tokens):
            q_w = idf.get(qt, 0)
            d_w = (tf.get(qt, 0) / doc_len) * idf.get(qt, 0)
            dot += q_w * d_w
            d_norm += d_w * d_w
            q_norm += q_w * q_w
        denom = math.sqrt(d_norm) * math.sqrt(q_norm) if d_norm and q_norm else 0
        score = dot / denom if denom else 0.0
        if score > 0:
            scored.append((idx, score))

    scored.sort(key=lambda x: x[1], reverse=True)
    results = []
    for idx, score in scored[:top_k]:
        entry = {"id": docs[idx][0], "text": docs[idx][1], "score": round(score, 4)}
        if source_records and idx < len(source_records):
            entry.update(source_records[idx])
            entry["score"] = round(score, 4)  # ensure score stays
        results.append(entry)
    return results


def search_all(query: str, top_k: int = 20) -> dict:
    """Search across conversations, facts, and projects.

    Returns ``{"conversations": [...], "facts": [...], "projects": [...]}``.
    """
    results: dict[str, list] = {"conversations": [], "facts": [], "projects": []}

    # --- Conversations ---
    conv_docs = []
    conv_records = []
    for p in CONVERSATIONS_DIR.glob("*.json"):
        data = _read_json(p)
        if data is None or "encrypted" in data:
            continue
        text = data.get("title", "") + " " + " ".join(
            m.get("content", "") for m in data.get("messages", [])
        )
        conv_docs.append((data.get("id", p.stem), text))
        conv_records.append({
            "id": data.get("id", p.stem),
            "title": data.get("title", ""),
            "type": "conversation",
        })
    if conv_docs:
        ranked = _tfidf_rank(query, conv_docs, top_k)
        for r in ranked:
            r["type"] = "conversation"
            # Remove long text from results
            r.pop("text", None)
        results["conversations"] = ranked

    # --- Facts ---
    facts = _load_facts()
    if facts:
        fact_docs = [(f["id"], f["fact"]) for f in facts]
        ranked = _tfidf_rank(query, fact_docs, top_k, facts)
        for r in ranked:
            r["type"] = "fact"
        results["facts"] = ranked

    # --- Projects ---
    proj_docs = []
    proj_records = []
    for p in PROJECTS_DIR.glob("*.json"):
        data = _read_json(p)
        if data is None:
            continue
        text = (data.get("name", "") + " " + data.get("context", "") + " " +
                " ".join(data.get("notes", [])) + " " +
                " ".join(data.get("decisions", [])))
        proj_docs.append((data.get("name", p.stem), text))
        proj_records.append({
            "name": data.get("name", p.stem),
            "type": "project",
        })
    if proj_docs:
        ranked = _tfidf_rank(query, proj_docs, top_k)
        for r in ranked:
            r["type"] = "project"
            r.pop("text", None)
        results["projects"] = ranked

    return results


# ===================================================================
# 5. Export / Import
# ===================================================================

def export_all(*, password: str | None = None) -> dict:
    """Export all memory as a single JSON-serialisable dict.

    If *password* is given, the returned dict has an ``"encrypted"`` key
    whose value is the encrypted JSON string.
    """
    archive = {
        "version": 1,
        "exported_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "conversations": [],
        "facts": _load_facts(),
        "projects": [],
    }

    for p in CONVERSATIONS_DIR.glob("*.json"):
        data = _read_json(p)
        if data is not None:
            archive["conversations"].append(data)

    for p in PROJECTS_DIR.glob("*.json"):
        data = _read_json(p)
        if data is not None:
            archive["projects"].append(data)

    if password:
        return {"encrypted": encrypt(json.dumps(archive, ensure_ascii=False), password)}
    return archive


def import_all(archive: dict, *, password: str | None = None,
               merge: bool = True) -> dict:
    """Import memory from an archive dict produced by :func:`export_all`.

    Parameters
    ----------
    archive : dict
        The archive payload.
    password : str, optional
        Required if the archive is encrypted.
    merge : bool
        If ``True`` (default), existing items are kept and new ones added.
        If ``False``, existing memory is wiped first.

    Returns a summary dict.
    """
    if "encrypted" in archive:
        if password is None:
            return {"ok": False, "error": "password required for encrypted archive"}
        try:
            archive = json.loads(decrypt(archive["encrypted"], password))
        except Exception as exc:
            return {"ok": False, "error": f"decryption failed: {exc}"}

    if not merge:
        # Wipe existing
        for p in CONVERSATIONS_DIR.glob("*.json"):
            p.unlink()
        for p in PROJECTS_DIR.glob("*.json"):
            p.unlink()
        if LONG_TERM_FILE.exists():
            LONG_TERM_FILE.unlink()

    counts = {"conversations": 0, "facts": 0, "projects": 0}

    for conv in archive.get("conversations", []):
        cid = conv.get("id", str(uuid.uuid4()))
        path = _conversation_path(cid)
        if merge and path.exists():
            continue  # skip duplicates
        _write_json(path, conv)
        counts["conversations"] += 1

    # Facts
    if archive.get("facts"):
        existing_facts = _load_facts() if merge else []
        existing_ids = {f["id"] for f in existing_facts}
        for fact in archive["facts"]:
            if fact.get("id") not in existing_ids:
                existing_facts.append(fact)
                counts["facts"] += 1
        _save_facts(existing_facts)

    for proj in archive.get("projects", []):
        name = proj.get("name", "unknown")
        path = _project_path(name)
        if merge and path.exists():
            continue
        _write_json(path, proj)
        counts["projects"] += 1

    return {"ok": True, "imported": counts}
