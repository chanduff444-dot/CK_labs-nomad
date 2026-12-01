import http from "node:http";
import { readFile } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const publicDir = path.join(__dirname, "..", "public");

const PORT = Number(process.env.PORT || 3000);
const OLLAMA_HOST = process.env.OLLAMA_HOST || "http://127.0.0.1:11434";
const DEFAULT_MODEL = process.env.OLLAMA_MODEL || "mistral:latest";

const AVAILABLE_MODELS = [
  "mistral:latest",
  "llama3:latest",
  "gemma3:4b",
  "gemma3:latest",
  "qwen3:14b",
  "gemma4:26b",
  "deepseek-coder:6.7b",
  "codellama:latest",
  "qwen3-coder:480b-cloud"
];

const RECOMMENDED_TEXT_MODELS = [
  "mistral:latest",
  "llama3:latest",
  "gemma3:4b",
  "gemma3:latest",
  "qwen3:14b",
  "gemma4:26b"
];

const MIME_TYPES = {
  ".html": "text/html; charset=utf-8",
  ".css": "text/css; charset=utf-8",
  ".js": "text/javascript; charset=utf-8",
  ".json": "application/json; charset=utf-8",
  ".svg": "image/svg+xml; charset=utf-8"
};

function sendJson(response, statusCode, payload) {
  response.writeHead(statusCode, { "Content-Type": "application/json; charset=utf-8" });
  response.end(JSON.stringify(payload));
}

function parseJsonBody(request) {
  return new Promise((resolve, reject) => {
    let body = "";
    request.on("data", (chunk) => {
      body += chunk;
      if (body.length > 1_000_000) {
        reject(new Error("Request body is too large."));
        request.destroy();
      }
    });
    request.on("end", () => {
      try {
        resolve(body ? JSON.parse(body) : {});
      } catch {
        reject(new Error("Invalid JSON request body."));
      }
    });
    request.on("error", reject);
  });
}

function normalizeModel(model) {
  return typeof model === "string" && model.trim() ? model.trim() : DEFAULT_MODEL;
}

function validateModel(model) {
  if (!AVAILABLE_MODELS.includes(model)) {
    throw new Error(`Model "${model}" is not in this project's configured installed-model list.`);
  }
  return model;
}

function cleanText(value) {
  return typeof value === "string" ? value.trim() : "";
}

function buildTranslatePrompt({ text, sourceLanguage, targetLanguage, tone }) {
  const source = cleanText(sourceLanguage) || "auto-detect";
  const target = cleanText(targetLanguage) || "English";
  const style = cleanText(tone) || "natural and faithful";

  return [
    "You are an offline translation assistant running locally in Ollama.",
    "Translate the user's text accurately. Preserve meaning, names, numbers, formatting, and paragraph breaks.",
    "Return only the translated text.",
    "Do not add notes, labels, alternatives, transliteration, markdown, or explanations.",
    "If the input is short or simple, still return only the direct translation.",
    "",
    `Source language: ${source}`,
    `Target language: ${target}`,
    `Style: ${style}`,
    "",
    "Text:",
    text
  ].join("\n");
}

function buildSummaryPrompt({ text, summaryStyle, maxLength }) {
  const style = cleanText(summaryStyle) || "concise paragraph";
  const length = cleanText(maxLength) || "about 120 words";

  return [
    "You are an offline text summarization assistant running locally in Ollama.",
    "Summarize the user's text clearly and faithfully. Keep key facts, decisions, names, dates, and action items.",
    "Do not invent details. Return only the summary.",
    "",
    `Summary style: ${style}`,
    `Target length: ${length}`,
    "",
    "Text:",
    text
  ].join("\n");
}

async function callOllama({ model, prompt }) {
  const response = await fetch(`${OLLAMA_HOST}/api/generate`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      model,
      prompt,
      stream: false,
      options: {
        temperature: 0.2,
        top_p: 0.9,
        stop: [
          "\n\nNote:",
          "\nNote:",
          "\n\n(Note:",
          "\n(Note:",
          "\n\nExplanation:",
          "\nExplanation:"
        ]
      }
    })
  });

  if (!response.ok) {
    const detail = await response.text();
    throw new Error(`Ollama returned HTTP ${response.status}: ${detail}`);
  }

  const payload = await response.json();
  return {
    text: (payload.response || "").trim(),
    model,
    done: payload.done,
    totalDuration: payload.total_duration || null
  };
}

async function handleApi(request, response, url) {
  if (request.method === "GET" && url.pathname === "/api/config") {
    sendJson(response, 200, {
      defaultModel: DEFAULT_MODEL,
      ollamaHost: OLLAMA_HOST,
      availableModels: AVAILABLE_MODELS,
      recommendedTextModels: RECOMMENDED_TEXT_MODELS
    });
    return;
  }

  if (request.method === "GET" && url.pathname === "/api/health") {
    try {
      const ollamaResponse = await fetch(`${OLLAMA_HOST}/api/tags`);
      sendJson(response, 200, {
        ok: ollamaResponse.ok,
        ollamaHost: OLLAMA_HOST,
        defaultModel: DEFAULT_MODEL
      });
    } catch (error) {
      sendJson(response, 503, {
        ok: false,
        message: "Ollama is not reachable. Start Ollama and try again.",
        detail: error.message
      });
    }
    return;
  }

  if (request.method !== "POST" || !["/api/translate", "/api/summarize"].includes(url.pathname)) {
    sendJson(response, 404, { error: "API endpoint not found." });
    return;
  }

  try {
    const body = await parseJsonBody(request);
    const text = cleanText(body.text);
    if (!text) {
      sendJson(response, 400, { error: "Text is required." });
      return;
    }

    const model = validateModel(normalizeModel(body.model));
    const prompt =
      url.pathname === "/api/translate"
        ? buildTranslatePrompt({ ...body, text })
        : buildSummaryPrompt({ ...body, text });

    const result = await callOllama({ model, prompt });
    sendJson(response, 200, result);
  } catch (error) {
    sendJson(response, 500, { error: error.message });
  }
}

async function serveStatic(request, response, url) {
  const requestedPath = url.pathname === "/" ? "/index.html" : url.pathname;
  const safePath = path.normalize(decodeURIComponent(requestedPath)).replace(/^(\.\.[/\\])+/, "");
  const filePath = path.join(publicDir, safePath);

  if (!filePath.startsWith(publicDir)) {
    response.writeHead(403);
    response.end("Forbidden");
    return;
  }

  try {
    const file = await readFile(filePath);
    const contentType = MIME_TYPES[path.extname(filePath)] || "application/octet-stream";
    response.writeHead(200, { "Content-Type": contentType });
    response.end(file);
  } catch {
    response.writeHead(404, { "Content-Type": "text/plain; charset=utf-8" });
    response.end("Not found");
  }
}

const server = http.createServer(async (request, response) => {
  const url = new URL(request.url, `http://${request.headers.host}`);

  if (url.pathname.startsWith("/api/")) {
    await handleApi(request, response, url);
    return;
  }

  await serveStatic(request, response, url);
});

server.listen(PORT, () => {
  console.log(`Offline Translator & Summarizer running at http://localhost:${PORT}`);
  console.log(`Default Ollama model: ${DEFAULT_MODEL}`);
});
