"""Event bus for the Brain UI. Drop into app/events.py.

emit() is safe to call from sync code, threads and async code, and is a cheap
no-op when nobody is listening. Events are also kept in a small history so a
page opened later can still show hardware and model info.
"""
import asyncio, json, time, uuid, contextvars
from collections import deque
from contextlib import contextmanager

_subs = set()
_loop = None
_history = deque(maxlen=300)
_task = contextvars.ContextVar("brain_task", default=None)


def _push(ev):
    for q in list(_subs):
        try:
            q.put_nowait(ev)
        except asyncio.QueueFull:
            pass


def emit(node, status="start", **data):
    """status: start | done | error. Extra keyword args become inspector data."""
    ev = {"task_id": _task.get(), "ts": time.time(), "node": node,
          "status": status, "data": data}
    _history.append(ev)
    if _subs and _loop:
        _loop.call_soon_threadsafe(_push, ev)


def new_task(mode):
    """Call once at the start of every request. mode: chat | translate | summarize | rag | survival."""
    _task.set(uuid.uuid4().hex[:8])
    emit("router", "start", mode=mode)
    return _task.get()


@contextmanager
def step(node, **data):
    """with events.step("embedder", model="MiniLM"): ...  -> start, then done with ms (or error)."""
    emit(node, "start", **data)
    t = time.time()
    try:
        yield
    except Exception as e:
        emit(node, "error", error=str(e))
        raise
    emit(node, "done", ms=round((time.time() - t) * 1000), **data)


async def _stream():
    global _loop
    _loop = asyncio.get_running_loop()
    q = asyncio.Queue(maxsize=500)
    _subs.add(q)
    try:
        yield "retry: 2000\n\n"
        while True:
            try:
                ev = await asyncio.wait_for(q.get(), 15)
                yield f"data: {json.dumps(ev, default=str)}\n\n"
            except asyncio.TimeoutError:
                yield ": ping\n\n"
    finally:
        _subs.discard(q)


def register(app):
    """Adds GET /api/events (Server-Sent Events) and GET /api/events/history."""
    from fastapi.responses import StreamingResponse

    @app.get("/api/events")
    async def events_stream():
        return StreamingResponse(
            _stream(), media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

    @app.get("/api/events/history")
    def events_history():
        return list(_history)
