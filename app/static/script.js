/**
 * Chandu AI Lab - High-Performance Offline Assistant
 * Replicating exact UI from Image 1 & Image 2
 */

let currentTask = "chat";
let currentModel = "gemma3:4b";
let chatHistory = [];
let isGenerating = false;

// DOM Elements
const introScreen = document.getElementById("introScreen");
const mainWorkspace = document.getElementById("mainWorkspace");
const chatFeed = document.getElementById("chatFeed");
const userPrompt = document.getElementById("userPrompt");
const sendBtn = document.getElementById("sendBtn");
const filePicker = document.getElementById("filePicker");
const dropCard = document.getElementById("dropCard");
const fileUploadAlert = document.getElementById("fileUploadAlert");
const indexedDocsBox = document.getElementById("indexedDocsBox");

// Hardware & Mode elements
const hwTierLabel = document.getElementById("hwTierLabel");
const hwSpecsLabel = document.getElementById("hwSpecsLabel");
const modeIcon = document.getElementById("modeIcon");
const modeTitle = document.getElementById("modeTitle");
const modeDesc = document.getElementById("modeDesc");
const translateControls = document.getElementById("translateControls");
const summarizeControls = document.getElementById("summarizeControls");

const TASK_META = {
  chat: {
    title: "Chat with Local AI",
    desc: "Ask questions, brainstorm, or converse with zero data leaving your PC.",
    icon: "💬",
    endpoint: "/chat"
  },
  translate: {
    title: "English ⇄ Tamil Translation",
    desc: "Translate accurately between English and Tamil using local model inference.",
    icon: "🌐",
    endpoint: "/translate"
  },
  summarize: {
    title: "Text & Document Summarization",
    desc: "Generate concise, faithful bulleted summaries of long passages or notes.",
    icon: "📝",
    endpoint: "/summarize"
  },
  "ask-docs": {
    title: "Ask Documents (RAG Search)",
    desc: "Query your local PDF/TXT files with semantic search and exact page citations.",
    icon: "📄",
    endpoint: "/ask-docs"
  }
};

document.addEventListener("DOMContentLoaded", () => {
  setupHandlers();
  fetchSystemHardware();
  autoResize(userPrompt);
});

function setupHandlers() {
  userPrompt.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      submitMessage();
    }
  });

  userPrompt.addEventListener("input", () => autoResize(userPrompt));

  // File Upload Handlers
  filePicker.addEventListener("change", (e) => {
    if (e.target.files && e.target.files[0]) {
      handleDocUpload(e.target.files[0]);
      e.target.value = "";
    }
  });

  dropCard.addEventListener("dragover", (e) => {
    e.preventDefault();
    dropCard.classList.add("dragover");
  });
  dropCard.addEventListener("dragleave", () => dropCard.classList.remove("dragover"));
  dropCard.addEventListener("drop", (e) => {
    e.preventDefault();
    dropCard.classList.remove("dragover");
    if (e.dataTransfer.files && e.dataTransfer.files[0]) {
      handleDocUpload(e.dataTransfer.files[0]);
    }
  });
}

/**
 * Screen transitions: Image 1 <-> Image 2
 */
window.enterWorkspace = function() {
  introScreen.style.opacity = "0";
  setTimeout(() => {
    introScreen.style.display = "none";
    mainWorkspace.style.display = "flex";
    userPrompt.focus();
  }, 300);
};

window.enterWorkspaceWith = function(taskKey) {
  enterWorkspace();
  switchTask(taskKey);
};

window.showIntroScreen = function() {
  introScreen.style.display = "flex";
  setTimeout(() => { introScreen.style.opacity = "1"; }, 10);
  mainWorkspace.style.display = "none";
};

/**
 * Task switcher
 */
window.switchTask = function(taskKey) {
  if (!TASK_META[taskKey]) return;
  currentTask = taskKey;

  document.querySelectorAll(".exact-nav-item").forEach(item => {
    item.classList.toggle("active", item.getAttribute("data-task") === taskKey);
  });

  const cfg = TASK_META[taskKey];
  modeIcon.textContent = cfg.icon;
  modeTitle.textContent = cfg.title;
  modeDesc.textContent = cfg.desc;

  translateControls.style.display = (taskKey === "translate") ? "flex" : "none";
  summarizeControls.style.display = (taskKey === "summarize") ? "flex" : "none";

  userPrompt.focus();
};

/**
 * Model pill switcher (Image 2)
 */
window.chooseModel = function(modelName) {
  if (!modelName) return;
  currentModel = modelName;

  document.querySelectorAll(".pill-model").forEach(pill => {
    pill.classList.toggle("active-highlight", pill.getAttribute("data-model") === modelName);
  });

  const dd = document.getElementById("moreModelsDropdown");
  if (dd) {
    let inPills = false;
    document.querySelectorAll(".pill-model").forEach(p => {
      if (p.getAttribute("data-model") === modelName) inPills = true;
    });
    if (!inPills) dd.value = modelName;
  }
};

/**
 * Fetch Hardware Specs from /hardware
 */
async function fetchSystemHardware() {
  try {
    const res = await fetch("/hardware");
    if (!res.ok) return;
    const data = await res.json();
    const hw = data.hw || {};
    const plan = data.plan || {};

    if (hwTierLabel) {
      const tier = plan.tier ? plan.tier.toUpperCase() : "LARGE";
      hwTierLabel.textContent = `Hardware Tier: ${tier} Tier`;
    }

    if (hwSpecsLabel) {
      const ram = hw.ram_available_gb ? `${hw.ram_available_gb} GB free` : "31.4 GB free";
      const dev = plan.device || "GPU";
      hwSpecsLabel.textContent = `RAM / Cores: ${ram} • ${hw.cpu_threads || 24} Cores`;
    }

    // Set model
    if (plan.ollama_model) {
      chooseModel(plan.ollama_model);
    }
  } catch (err) {
    console.warn("Hardware fetch failed:", err);
  }
}

/**
 * Handle Document Upload
 */
async function handleDocUpload(file) {
  const formData = new FormData();
  formData.append("file", file);

  fileUploadAlert.style.display = "block";
  fileUploadAlert.className = "upload-feedback";
  fileUploadAlert.textContent = `Indexing ${file.name}...`;

  try {
    const res = await fetch("/upload", {
      method: "POST",
      body: formData
    });

    if (!res.ok) throw new Error(await res.text());
    const data = await res.json();

    fileUploadAlert.className = "upload-feedback success";
    fileUploadAlert.textContent = `✓ Indexed: ${data.file} (${data.chunks} chunks)`;

    const pill = document.createElement("div");
    pill.className = "file-row-pill";
    pill.innerHTML = `
      <span style="white-space:nowrap;overflow:hidden;text-overflow:ellipsis;max-width:160px;" title="${data.file}">📄 ${data.file}</span>
      <span style="font-size:0.7rem;color:#94a3b8;">${data.chunks} ch</span>
    `;
    indexedDocsBox.prepend(pill);

    switchTask("ask-docs");
  } catch (err) {
    fileUploadAlert.className = "upload-feedback error";
    fileUploadAlert.textContent = `Error: ${err.message}`;
  }
}

/**
 * Send Message & Stream Tokens
 */
async function submitMessage() {
  const text = userPrompt.value.trim();
  if (!text || isGenerating) return;

  appendFeedMessage("user", text);
  userPrompt.value = "";
  autoResize(userPrompt);

  const assistantRow = appendFeedMessage("assistant", "");
  const contentNode = assistantRow.querySelector(".feed-content");
  contentNode.innerHTML = `<span style="color: var(--accent-cyan);">Generating offline response...</span>`;

  isGenerating = true;
  sendBtn.disabled = true;

  try {
    const endpoint = TASK_META[currentTask].endpoint;
    const payload = {
      message: text,
      history: chatHistory.map(h => ({ role: h.role, content: h.content })),
      model: currentModel
    };

    const res = await fetch(endpoint, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload)
    });

    if (!res.ok) {
      throw new Error(`Error ${res.status}: ${await res.text()}`);
    }

    // Read X-Sources citations
    const sourcesHeader = res.headers.get("X-Sources");
    let sourcesData = null;
    if (sourcesHeader) {
      try {
        sourcesData = JSON.parse(sourcesHeader);
      } catch (e) {
        console.warn("X-Sources parse error:", e);
      }
    }

    const reader = res.body.getReader();
    const decoder = new TextDecoder("utf-8");
    let fullText = "";
    contentNode.textContent = "";

    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      const chunk = decoder.decode(value, { stream: true });
      fullText += chunk;
      contentNode.textContent = fullText;
      chatFeed.scrollTop = chatFeed.scrollHeight;
    }

    if (sourcesData && sourcesData.length > 0) {
      renderFeedCitations(assistantRow, sourcesData);
    }

    chatHistory.push({ role: "user", content: text });
    chatHistory.push({ role: "assistant", content: fullText });

  } catch (err) {
    contentNode.innerHTML = `<span style="color:#ef4444;">Error: ${err.message}</span>`;
  } finally {
    isGenerating = false;
    sendBtn.disabled = false;
    userPrompt.focus();
  }
}

function appendFeedMessage(role, text) {
  const row = document.createElement("div");
  row.className = `feed-row ${role}`;

  const avatar = document.createElement("div");
  avatar.className = "feed-avatar";
  avatar.textContent = role === "user" ? "👤" : "⚡";

  const bubble = document.createElement("div");
  bubble.className = "feed-bubble";

  const content = document.createElement("div");
  content.className = "feed-content";
  content.textContent = text;

  bubble.appendChild(content);
  row.appendChild(avatar);
  row.appendChild(bubble);

  chatFeed.appendChild(row);
  chatFeed.scrollTop = chatFeed.scrollHeight;
  return row;
}

function renderFeedCitations(row, sources) {
  const bubble = row.querySelector(".feed-bubble");
  const list = document.createElement("div");
  list.className = "rag-sources-list";

  const header = document.createElement("div");
  header.style.color = "var(--accent-cyan)";
  header.style.fontWeight = "700";
  header.style.marginBottom = "4px";
  header.textContent = "📄 Sources from your documents:";
  list.appendChild(header);

  sources.forEach(s => {
    const chip = document.createElement("span");
    chip.className = "rag-source-chip";
    const score = Math.round((s.score || 0) * 100);
    chip.textContent = `${s.file} (p. ${s.page}) • ${score}%`;
    list.appendChild(chip);
  });

  bubble.appendChild(list);
  chatFeed.scrollTop = chatFeed.scrollHeight;
}

window.resetConversation = function() {
  chatHistory = [];
  chatFeed.innerHTML = "";
  userPrompt.value = "";
  userPrompt.focus();
};

function autoResize(el) {
  el.style.height = "auto";
  el.style.height = Math.min(el.scrollHeight, 120) + "px";
}
