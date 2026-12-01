import os

# 1. Patch templates/index.html
html_path = "templates/index.html"
if os.path.exists(html_path):
    with open(html_path, "r", encoding="utf-8") as f:
        html = f.read()
    html = html.replace('const OLLAMA  = "http://localhost:11434";', 'const OLLAMA  = window.location.origin;')
    html = html.replace('const BACKEND = "http://127.0.0.1:8501";', 'const BACKEND = window.location.origin;')
    with open(html_path, "w", encoding="utf-8") as f:
        f.write(html)
    print("  [✓] templates/index.html updated to use local backend proxy")

# 2. Patch app/main.py
main_path = "app/main.py"
if os.path.exists(main_path):
    with open(main_path, "r", encoding="utf-8") as f:
        py = f.read()
    if "/api/chat" not in py:
        py = py.replace(
            "from fastapi import FastAPI, File, UploadFile, Response",
            "from fastapi import FastAPI, File, UploadFile, Response, Request"
        )
        proxy_code = '''
@app.get("/api/tags")
def api_tags():
    return {"models": [{"name": "Llama-3.2-1B-Instruct"}, {"name": "qwen2.5-1.5b-instruct"}]}

@app.post("/api/chat")
async def api_chat_proxy(req: Request):
    try:
        data = await req.json()
    except Exception:
        data = {}
    model = data.get("model")
    messages = data.get("messages", [])
    user_msg = messages[-1]["content"] if messages else ""
    history = messages[:-1] if len(messages) > 1 else []

    def event_stream():
        for chunk in generate_response(user_msg, history, task="chat", model=model):
            yield json.dumps({"message": {"role": "assistant", "content": chunk}}) + "\\n"

    return StreamingResponse(event_stream(), media_type="application/x-ndjson")
'''
        py = py.replace(
            '@app.get("/health")\ndef health(): return {"ok": True}',
            '@app.get("/health")\ndef health(): return {"ok": True}\n' + proxy_code
        )
        with open(main_path, "w", encoding="utf-8") as f:
            f.write(py)
        print("  [✓] app/main.py updated with chat proxy")

print("READY TO RESTART!")
