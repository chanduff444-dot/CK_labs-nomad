"""rag.py - local document search. Multilingual embeddings, BM25 hybrid search,
reranking, highlighted passages, OCR fallback, and multi-format support
(PDF, TXT, DOCX, CSV, Markdown)."""
import csv
import json
import math
import os
import re
from collections import Counter
from pathlib import Path

try:
    import numpy as np
except ImportError:
    np = None

# Optional: python-docx for DOCX support
try:
    from docx import Document as DocxDocument
except ImportError:
    DocxDocument = None

# Optional: pytesseract for scanned-PDF OCR
try:
    import pytesseract
    from PIL import Image
    import io as _io
    _HAS_OCR = True
except ImportError:
    _HAS_OCR = False

ROOT = Path(os.environ.get("PORTABLE_ROOT", Path(__file__).resolve().parent.parent))
STORE = ROOT / "data" / "index"
STORE.mkdir(parents=True, exist_ok=True)
EMBED_DIR = ROOT / "models" / "embed" / "multilingual-e5-small"  # lives on the drive
# e5 models produce higher cosine scores (0.75+); MiniLM produces 0.20-0.60
MIN_SCORE = 0.75 if EMBED_DIR.exists() else 0.20
_model = None

# ---------------------------------------------------------------------------
# Embedding
# ---------------------------------------------------------------------------

def _embedder():
    global _model
    if _model is None:
        from sentence_transformers import SentenceTransformer
        # If multilingual-e5-small folder exists on drive, load it; otherwise use local cached all-MiniLM-L6-v2
        if EMBED_DIR.exists():
            _model = SentenceTransformer(str(EMBED_DIR), device="cpu")
        else:
            _model = SentenceTransformer("all-MiniLM-L6-v2", device="cpu")
    return _model


def embed(texts, kind):  # e5 models expect "query: " / "passage: "
    prefix = f"{kind}: " if EMBED_DIR.exists() else ""
    formatted_texts = [f"{prefix}{t}" for t in texts]
    v = _embedder().encode(formatted_texts, normalize_embeddings=True, batch_size=16)
    return np.asarray(v, dtype="float32")  # normalized, so dot product == cosine

# ---------------------------------------------------------------------------
# Reading documents (multi-format)
# ---------------------------------------------------------------------------

def read_pages(path):
    """Return list of (page_number, text) tuples from a file."""
    path = Path(path)
    ext = path.suffix.lower()

    if ext == ".pdf":
        return _read_pdf(path)
    elif ext == ".docx":
        return _read_docx(path)
    elif ext == ".csv":
        return _read_csv(path)
    elif ext == ".md":
        return [(1, path.read_text(encoding="utf-8", errors="ignore"))]
    else:
        # .txt and anything else – treat as plain text
        return [(1, path.read_text(encoding="utf-8", errors="ignore"))]


def _read_pdf(path):
    """Read a PDF, with OCR fallback for scanned pages."""
    try:
        import fitz  # PyMuPDF
        pages = []
        with fitz.open(path) as doc:
            for i, page in enumerate(doc):
                text = page.get_text()
                if text.strip():
                    pages.append((i + 1, text))
                elif _HAS_OCR:
                    # Scanned page – try OCR on the rendered image
                    ocr_text = _ocr_page(page)
                    if ocr_text.strip():
                        pages.append((i + 1, ocr_text))
                # else: skip blank page with no OCR
        if pages:
            return pages
        # Fallback: entire file as text
        return [(1, path.read_text(encoding="utf-8", errors="ignore"))]
    except Exception:
        return [(1, path.read_text(encoding="utf-8", errors="ignore"))]


def _ocr_page(page):
    """Run OCR on a PyMuPDF page via pytesseract. Returns '' on failure."""
    try:
        pix = page.get_pixmap(dpi=200)
        img = Image.open(_io.BytesIO(pix.tobytes("png")))
        return pytesseract.image_to_string(img)
    except Exception:
        return ""


def _read_docx(path):
    """Read a DOCX file. Each paragraph becomes part of page 1."""
    if DocxDocument is None:
        # python-docx not installed – try reading as plain text
        return [(1, path.read_text(encoding="utf-8", errors="ignore"))]
    try:
        doc = DocxDocument(str(path))
        text = "\n".join(p.text for p in doc.paragraphs)
        return [(1, text)]
    except Exception:
        return [(1, path.read_text(encoding="utf-8", errors="ignore"))]


def _read_csv(path):
    """Read a CSV file. Each row is treated as its own chunk (page = row number)."""
    rows = []
    try:
        with open(path, newline="", encoding="utf-8", errors="ignore") as f:
            reader = csv.reader(f)
            for idx, row in enumerate(reader, start=1):
                line = ", ".join(row)
                if line.strip():
                    rows.append((idx, line))
    except Exception:
        return [(1, path.read_text(encoding="utf-8", errors="ignore"))]
    return rows if rows else [(1, "")]

# ---------------------------------------------------------------------------
# Chunking
# ---------------------------------------------------------------------------

def chunk(text, size=250, overlap=50):  # ~250 words is roughly 300-450 tokens
    words, out, i = text.split(), [], 0
    while i < len(words):
        out.append(" ".join(words[i:i + size]))
        i += size - overlap
    return out

# ---------------------------------------------------------------------------
# BM25 scorer (stdlib only)
# ---------------------------------------------------------------------------

class _BM25:
    """Lightweight BM25 implementation using only the standard library."""

    def __init__(self, corpus_texts, k1=1.5, b=0.75):
        self.k1 = k1
        self.b = b
        self._tokenized = [self._tokenize(t) for t in corpus_texts]
        self.n = len(self._tokenized)
        self.avgdl = sum(len(d) for d in self._tokenized) / max(self.n, 1)
        # Document frequencies
        self.df = Counter()
        for doc_tokens in self._tokenized:
            for t in set(doc_tokens):
                self.df[t] += 1

    @staticmethod
    def _tokenize(text):
        return re.findall(r"\w+", text.lower())

    def _idf(self, term):
        df = self.df.get(term, 0)
        return math.log((self.n - df + 0.5) / (df + 0.5) + 1.0)

    def score(self, query_text):
        """Return np.ndarray of BM25 scores for every document."""
        query_tokens = self._tokenize(query_text)
        scores = np.zeros(self.n, dtype="float32")
        for qt in query_tokens:
            idf = self._idf(qt)
            for idx, doc_tokens in enumerate(self._tokenized):
                tf = doc_tokens.count(qt)
                dl = len(doc_tokens)
                denom = tf + self.k1 * (1 - self.b + self.b * dl / max(self.avgdl, 1))
                scores[idx] += idf * (tf * (self.k1 + 1)) / max(denom, 1e-9)
        return scores

# ---------------------------------------------------------------------------
# Reranking helpers
# ---------------------------------------------------------------------------

def _exact_phrase_overlap(query, text):
    """Count how many consecutive 2-grams of the query appear in the text."""
    q_words = query.lower().split()
    t_lower = text.lower()
    count = 0
    for i in range(len(q_words) - 1):
        bigram = q_words[i] + " " + q_words[i + 1]
        if bigram in t_lower:
            count += 1
    return count


def _query_term_coverage(query, text):
    """Fraction of unique query terms that appear in the text."""
    q_terms = set(query.lower().split())
    if not q_terms:
        return 0.0
    t_lower = text.lower()
    hits = sum(1 for t in q_terms if t in t_lower)
    return hits / len(q_terms)


def _rerank(candidates, query, final_k):
    """Rerank candidate list of dicts by phrase overlap + term coverage.
    Each candidate must have 'score' and 'text' keys."""
    for c in candidates:
        phrase_bonus = _exact_phrase_overlap(query, c["text"]) * 0.02
        coverage_bonus = _query_term_coverage(query, c["text"]) * 0.05
        c["score"] = round(c["score"] + phrase_bonus + coverage_bonus, 4)
    candidates.sort(key=lambda x: x["score"], reverse=True)
    return candidates[:final_k]

# ---------------------------------------------------------------------------
# Highlighted source passages
# ---------------------------------------------------------------------------

def _highlight(text, query):
    """Wrap query terms in **bold** inside the text."""
    terms = set(query.lower().split())
    if not terms:
        return text
    # Build a regex that matches any query term as a whole word (case-insensitive)
    pattern = re.compile(
        r'\b(' + '|'.join(re.escape(t) for t in terms) + r')\b',
        re.IGNORECASE,
    )
    return pattern.sub(lambda m: f"**{m.group(0)}**", text)

# ---------------------------------------------------------------------------
# Index operations
# ---------------------------------------------------------------------------

def add_document(path):
    """Add a single document to the index. Returns number of chunks added."""
    path = Path(path)
    texts, meta = [], []
    for page, text in read_pages(path):
        for c in chunk(text):
            if c.strip():
                texts.append(c)
                meta.append({"file": path.name, "page": page, "text": c})
    if not texts:
        return 0

    if np is None:
        return 0
    vecs = embed(texts, "passage")
    vp, mp = STORE / "vectors.npy", STORE / "meta.json"
    if vp.exists() and mp.exists():
        try:
            old_meta_all = json.loads(mp.read_text("utf-8"))
            old_m = [m for m in old_meta_all if m["file"] != path.name]
            keep = [i for i, m in enumerate(old_meta_all) if m["file"] != path.name]
            if keep:
                vecs = np.concatenate([np.load(vp)[keep], vecs])
            meta = old_m + meta
        except Exception:
            pass

    np.save(vp, vecs)
    mp.write_text(json.dumps(meta, ensure_ascii=False), "utf-8")
    return len(texts)


def add_documents(paths):
    """Add multiple documents in batch. Returns total number of chunks added."""
    total = 0
    for p in paths:
        total += add_document(p)
    return total

# ---------------------------------------------------------------------------
# Search (hybrid: vector + BM25, with reranking and highlighting)
# ---------------------------------------------------------------------------

def search(question, k=4, alpha=0.7):
    """Hybrid search: vector cosine + BM25, reranked, with highlighted passages.

    Parameters
    ----------
    question : str
        The user query.
    k : int
        Number of final results to return.
    alpha : float
        Blending weight.  ``alpha * cosine + (1-alpha) * normalised_bm25``.

    Returns
    -------
    list[dict]
        Each dict has keys: file, page, text, score, highlighted_text.
        Empty list if nothing scores above the threshold.
    """
    if np is None:
        return []
    vp, mp = STORE / "vectors.npy", STORE / "meta.json"
    if not vp.exists() or not mp.exists():
        return []
    try:
        loaded_vecs = np.load(vp)
        if len(loaded_vecs) == 0:
            return []
        meta = json.loads(mp.read_text("utf-8"))

        # --- Cosine scores (vectors are already normalised → dot = cosine) ---
        cosine_scores = loaded_vecs @ embed([question], "query")[0]

        # --- BM25 scores ---
        corpus_texts = [m["text"] for m in meta]
        bm25 = _BM25(corpus_texts)
        bm25_scores = bm25.score(question)

        # Normalise BM25 to [0, 1]
        bm25_max = bm25_scores.max() if len(bm25_scores) else 1.0
        if bm25_max > 0:
            bm25_norm = bm25_scores / bm25_max
        else:
            bm25_norm = bm25_scores

        # --- Hybrid blend ---
        hybrid = alpha * cosine_scores + (1 - alpha) * bm25_norm

        # Retrieve top-k*2 candidates for reranking
        candidate_k = min(k * 2, len(meta))
        order = np.argsort(-hybrid)[:candidate_k]

        candidates = []
        for i in order:
            if hybrid[i] >= MIN_SCORE:
                candidates.append(dict(meta[i], score=round(float(hybrid[i]), 4)))

        if not candidates:
            return []

        # --- Rerank ---
        reranked = _rerank(candidates, question, k)

        # --- Add highlighted text ---
        for item in reranked:
            item["highlighted_text"] = _highlight(item["text"], question)

        return reranked
    except Exception:
        return []

# ---------------------------------------------------------------------------
# Document comparison
# ---------------------------------------------------------------------------

def compare_documents(file1, file2, question):
    """Search two documents separately for *question* and return side-by-side results.

    Returns a dict with keys ``file1_results``, ``file2_results``, and ``summary``.
    Both files are (re)indexed first so the comparison uses fresh data.
    """
    file1, file2 = Path(file1), Path(file2)
    add_document(file1)
    add_document(file2)

    # Search the full index, then partition results by file
    all_results = search(question, k=8)
    r1 = [r for r in all_results if r["file"] == file1.name]
    r2 = [r for r in all_results if r["file"] == file2.name]

    best1 = r1[0]["score"] if r1 else 0.0
    best2 = r2[0]["score"] if r2 else 0.0
    if best1 > best2:
        summary = f"{file1.name} has stronger matches (best score {best1}) than {file2.name} ({best2})."
    elif best2 > best1:
        summary = f"{file2.name} has stronger matches (best score {best2}) than {file1.name} ({best1})."
    else:
        summary = f"Both documents scored equally (best score {best1})."

    return {"file1_results": r1, "file2_results": r2, "summary": summary}
