const state = {
  defaultModel: "mistral:latest",
  selectedModel: localStorage.getItem("ollamaModel") || "",
  availableModels: []
};

const elements = {
  tabs: document.querySelectorAll(".tab"),
  views: document.querySelectorAll(".view"),
  modelBadges: document.querySelectorAll("[data-active-model]"),
  modelSelect: document.querySelector("#modelSelect"),
  defaultModelText: document.querySelector("#defaultModelText"),
  ollamaHostText: document.querySelector("#ollamaHostText"),
  healthStatus: document.querySelector("#healthStatus"),
  toast: document.querySelector("#toast"),
  translateButton: document.querySelector("#translateButton"),
  summarizeButton: document.querySelector("#summarizeButton"),
  translateInput: document.querySelector("#translateInput"),
  summarizeInput: document.querySelector("#summarizeInput"),
  translateOutput: document.querySelector("#translateOutput"),
  summarizeOutput: document.querySelector("#summarizeOutput")
};

function showToast(message) {
  elements.toast.textContent = message;
  elements.toast.classList.add("show");
  window.clearTimeout(showToast.timer);
  showToast.timer = window.setTimeout(() => elements.toast.classList.remove("show"), 2600);
}

function setActiveView(viewName) {
  elements.tabs.forEach((tab) => {
    tab.classList.toggle("active", tab.dataset.view === viewName);
  });
  elements.views.forEach((view) => {
    view.classList.toggle("active", view.id === viewName);
  });
}

function getModel() {
  return state.selectedModel || state.defaultModel;
}

function syncModelDisplay() {
  const model = getModel();
  elements.modelBadges.forEach((badge) => {
    badge.textContent = model;
  });
  if (elements.modelSelect.value !== model) {
    elements.modelSelect.value = model;
  }
}

async function requestJson(url, options = {}) {
  const response = await fetch(url, {
    headers: { "Content-Type": "application/json" },
    ...options
  });
  const payload = await response.json();
  if (!response.ok) {
    throw new Error(payload.error || payload.message || "Request failed.");
  }
  return payload;
}

async function loadConfig() {
  const config = await requestJson("/api/config");
  state.defaultModel = config.defaultModel;
  state.availableModels = config.availableModels;

  if (!state.selectedModel || !state.availableModels.includes(state.selectedModel)) {
    state.selectedModel = state.defaultModel;
    localStorage.setItem("ollamaModel", state.selectedModel);
  }

  elements.modelSelect.innerHTML = "";
  state.availableModels.forEach((model) => {
    const option = document.createElement("option");
    option.value = model;
    option.textContent = model;
    elements.modelSelect.append(option);
  });

  elements.defaultModelText.textContent = state.defaultModel;
  elements.ollamaHostText.textContent = config.ollamaHost;
  syncModelDisplay();
}

async function checkHealth() {
  try {
    const health = await requestJson("/api/health");
    elements.healthStatus.textContent = health.ok ? "Ollama online" : "Ollama unavailable";
    elements.healthStatus.classList.toggle("offline", !health.ok);
  } catch {
    elements.healthStatus.textContent = "Ollama offline";
    elements.healthStatus.classList.add("offline");
  }
}

async function runTask(kind) {
  const isTranslate = kind === "translate";
  const button = isTranslate ? elements.translateButton : elements.summarizeButton;
  const output = isTranslate ? elements.translateOutput : elements.summarizeOutput;
  const text = (isTranslate ? elements.translateInput.value : elements.summarizeInput.value).trim();

  if (!text) {
    showToast("Add text first.");
    return;
  }

  const body = isTranslate
    ? {
        text,
        model: getModel(),
        sourceLanguage: document.querySelector("#sourceLanguage").value,
        targetLanguage: document.querySelector("#targetLanguage").value,
        tone: document.querySelector("#tone").value
      }
    : {
        text,
        model: getModel(),
        summaryStyle: document.querySelector("#summaryStyle").value,
        maxLength: document.querySelector("#maxLength").value
      };

  button.disabled = true;
  output.textContent = "Working locally with Ollama...";

  try {
    const result = await requestJson(`/api/${kind}`, {
      method: "POST",
      body: JSON.stringify(body)
    });
    output.textContent = result.text || "No text returned.";
    showToast(`Completed with ${result.model}`);
  } catch (error) {
    output.textContent = "";
    showToast(error.message);
  } finally {
    button.disabled = false;
  }
}

elements.tabs.forEach((tab) => {
  tab.addEventListener("click", () => setActiveView(tab.dataset.view));
});

elements.modelSelect.addEventListener("change", () => {
  state.selectedModel = elements.modelSelect.value;
  localStorage.setItem("ollamaModel", state.selectedModel);
  syncModelDisplay();
  showToast(`Model set to ${state.selectedModel}`);
});

elements.translateButton.addEventListener("click", () => runTask("translate"));
elements.summarizeButton.addEventListener("click", () => runTask("summarize"));

document.querySelectorAll("[data-clear]").forEach((button) => {
  button.addEventListener("click", () => {
    const kind = button.dataset.clear;
    document.querySelector(`#${kind}Input`).value = "";
    document.querySelector(`#${kind}Output`).textContent = "";
  });
});

document.querySelectorAll("[data-copy]").forEach((button) => {
  button.addEventListener("click", async () => {
    const text = document.querySelector(`#${button.dataset.copy}`).textContent;
    if (!text) {
      showToast("Nothing to copy yet.");
      return;
    }
    await navigator.clipboard.writeText(text);
    showToast("Copied.");
  });
});

await loadConfig();
await checkHealth();
