"""research.py - Dual-Mode Research Workspace for Chandu AI Lab.
Explicitly separates 100% Offline Research (saved pages, manuals, vault)
from Optional Online Live Browsing (when internet connectivity is present).
"""
import json
import os
import re
import socket
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = Path(os.environ.get("PORTABLE_ROOT", str(HERE.parent)))
PAGES_DIR = ROOT / "data" / "saved_pages"
PAGES_DIR.mkdir(parents=True, exist_ok=True)

def is_online(timeout=1.5) -> bool:
    """Test if genuine internet connection is currently active."""
    try:
        socket.setdefaulttimeout(timeout)
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.connect(("1.1.1.1", 53))
        s.close()
        return True
    except Exception:
        return False

def save_page(title: str, content: str, url: str = "", tags: list = None) -> dict:
    """Save an article or webpage for 100% offline research."""
    import time, uuid
    pid = uuid.uuid4().hex[:8]
    entry = {
        "id": pid,
        "title": title.strip() or "Untitled Research",
        "url": url.strip(),
        "content": content.strip(),
        "tags": tags or ["research"],
        "saved_at": time.strftime("%Y-%m-%d %H:%M:%S")
    }
    file_path = PAGES_DIR / f"{pid}.json"
    file_path.write_text(json.dumps(entry, indent=2, ensure_ascii=False), encoding="utf-8")
    return entry

def list_saved_pages() -> list:
    """List all saved offline research pages."""
    pages = []
    for p in sorted(PAGES_DIR.glob("*.json"), key=lambda f: f.stat().st_mtime, reverse=True):
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            pages.append({
                "id": data.get("id", p.stem),
                "title": data.get("title", ""),
                "url": data.get("url", ""),
                "saved_at": data.get("saved_at", ""),
                "tags": data.get("tags", []),
                "snippet": data.get("content", "")[:200]
            })
        except Exception:
            pass
    return pages

def search_offline_research(query: str) -> list:
    """Search exclusively within offline resources (saved pages, manuals, vault)."""
    q_terms = set(query.lower().split())
    if not q_terms:
        return []
    results = []
    for p in PAGES_DIR.glob("*.json"):
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            text = (data.get("title", "") + " " + data.get("content", "")).lower()
            hits = sum(1 for t in q_terms if t in text)
            if hits > 0:
                results.append({
                    "id": data.get("id"),
                    "title": data.get("title"),
                    "url": data.get("url"),
                    "score": round(hits / len(q_terms), 2),
                    "snippet": data.get("content", "")[:250] + "..."
                })
        except Exception:
            pass
    results.sort(key=lambda x: x["score"], reverse=True)
    return results

def live_online_search(query: str, max_results: int = 5) -> dict:
    """Live search executed ONLY when user explicitly triggers online browsing."""
    if not is_online():
        return {
            "online": False,
            "error": "No internet connection detected. Switch to Offline Research mode.",
            "results": []
        }

    import urllib.parse
    encoded = urllib.parse.quote_plus(query)
    results = []

    # 1. DuckDuckGo Instant Answer JSON API (fast, no tracking)
    try:
        req = urllib.request.Request(
            f"https://api.duckduckgo.com/?q={encoded}&format=json&no_html=1&skip_disambig=1",
            headers={"User-Agent": "ChanduAILab/1.0"}
        )
        with urllib.request.urlopen(req, timeout=5) as r:
            ddg = json.loads(r.read().decode("utf-8", errors="ignore"))
        if ddg.get("AbstractText"):
            results.append({
                "title": ddg.get("Heading") or query,
                "url": ddg.get("AbstractURL") or "",
                "snippet": ddg.get("AbstractText")[:320],
            })
        for topic in ddg.get("RelatedTopics", [])[:max_results]:
            if isinstance(topic, dict) and topic.get("Text"):
                results.append({
                    "title": (topic.get("Text", "").split(" - ")[0])[:90],
                    "url": topic.get("FirstURL") or "",
                    "snippet": topic.get("Text", "")[:260],
                })
    except Exception:
        pass

    # 2. Wikipedia Search JSON API (reliable fallback & rich summaries)
    if len(results) < max_results:
        try:
            wiki_url = (
                f"https://en.wikipedia.org/w/api.php?action=query&list=search&srsearch={encoded}"
                f"&utf8=&format=json&srlimit={max_results}"
            )
            req = urllib.request.Request(wiki_url, headers={"User-Agent": "ChanduAILab/1.0"})
            with urllib.request.urlopen(req, timeout=6) as r:
                wdata = json.loads(r.read().decode("utf-8", errors="ignore"))
            for item in wdata.get("query", {}).get("search", []):
                clean_snip = re.sub(r"<[^>]+>", "", item.get("snippet", ""))
                title = item.get("title", "")
                results.append({
                    "title": title,
                    "url": f"https://en.wikipedia.org/wiki/{urllib.parse.quote(title.replace(' ', '_'))}",
                    "snippet": clean_snip[:280],
                })
        except Exception:
            pass

    results = results[:max_results]
    return {
        "online": True,
        "query": query,
        "count": len(results),
        "results": results,
    }
