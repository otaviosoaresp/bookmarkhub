const STORAGE_KEYS = ["profileId", "profileName", "profileColor", "lastExportAt", "lastError", "lastErrorAt"];

function getElement(id) {
  return document.getElementById(id);
}

function showView(viewId) {
  getElement("setup-view").classList.add("hidden");
  getElement("status-view").classList.add("hidden");
  getElement(viewId).classList.remove("hidden");
}

function formatExportTime(isoString) {
  if (!isoString) {
    return "Never";
  }
  const date = new Date(isoString);
  return date.toLocaleString();
}

function renderSetupView() {
  showView("setup-view");
}

function renderStatusView(config) {
  getElement("status-color-dot").style.backgroundColor = config.profileColor || "#3b82f6";
  getElement("status-profile-name").textContent = config.profileName;
  getElement("status-last-export").textContent = formatExportTime(config.lastExportAt);
  renderErrorState(config.lastError);
  showView("status-view");
}

function renderErrorState(errorMessage) {
  const banner = getElement("error-banner");
  if (errorMessage) {
    banner.textContent = errorMessage;
    banner.classList.remove("hidden");
  } else {
    banner.classList.add("hidden");
  }
}

function isConfigured(config) {
  return Boolean(config.profileId && config.profileName);
}

async function loadConfig() {
  return chrome.storage.local.get(STORAGE_KEYS);
}

async function saveConfig() {
  const profileId = getElement("profile-id").value.trim();
  const profileName = getElement("profile-name").value.trim();
  const profileColor = getElement("profile-color").value;

  if (!profileId || !profileName) {
    return;
  }

  await chrome.storage.local.set({ profileId, profileName, profileColor });
  const config = await loadConfig();
  renderStatusView(config);
}

async function resetConfig() {
  await chrome.storage.local.clear();
  renderSetupView();
}

function triggerExport() {
  chrome.alarms.create("export", { delayInMinutes: 0.01 });
}

function bindEventListeners() {
  getElement("save-btn").addEventListener("click", saveConfig);
  getElement("export-btn").addEventListener("click", triggerExport);
  getElement("reset-btn").addEventListener("click", resetConfig);
}

async function initialize() {
  bindEventListeners();
  const config = await loadConfig();
  if (isConfigured(config)) {
    renderStatusView(config);
  } else {
    renderSetupView();
  }
}

document.addEventListener("DOMContentLoaded", initialize);
