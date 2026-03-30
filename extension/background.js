const EXPORT_ALARM = "export";
const RETRY_ALARM = "retry";
const DEBOUNCE_DELAY_MINUTES = 0.5;
const RETRY_DELAY_MINUTES = 5;
const MAX_RETRIES = 3;
const NATIVE_HOST = "bookmarkhub_host";

function scheduleExport() {
  chrome.alarms.create(EXPORT_ALARM, { delayInMinutes: DEBOUNCE_DELAY_MINUTES });
}

function setBadgeError(text) {
  chrome.action.setBadgeText({ text });
  chrome.action.setBadgeBackgroundColor({ color: "#ef4444" });
}

function clearBadge() {
  chrome.action.setBadgeText({ text: "" });
}

async function loadProfileConfig() {
  const result = await chrome.storage.local.get(["profileId", "profileName", "profileColor"]);
  if (!result.profileId || !result.profileName) {
    return null;
  }
  return result;
}

async function getBookmarkTree() {
  return chrome.bookmarks.getTree();
}

function buildExportPayload(profileConfig, bookmarkTree) {
  const payload = {
    version: 1,
    profileId: profileConfig.profileId,
    profileName: profileConfig.profileName,
    profileColor: profileConfig.profileColor || "#6b7280",
    exportedAt: new Date().toISOString(),
    tree: bookmarkTree,
  };
  return payload;
}

function sendToNativeHost(payload) {
  return new Promise((resolve, reject) => {
    chrome.runtime.sendNativeMessage(NATIVE_HOST, payload, (response) => {
      if (chrome.runtime.lastError) {
        reject(new Error(chrome.runtime.lastError.message));
        return;
      }
      resolve(response);
    });
  });
}

async function storeLastExportTime() {
  await chrome.storage.local.set({ lastExportAt: new Date().toISOString() });
}

async function clearRetryCount() {
  await chrome.storage.local.set({ retryCount: 0 });
}

async function storeError(errorMessage) {
  await chrome.storage.local.set({ lastError: errorMessage, lastErrorAt: new Date().toISOString() });
}

async function clearError() {
  await chrome.storage.local.set({ lastError: null, lastErrorAt: null });
}

async function getRetryCount() {
  const result = await chrome.storage.local.get(["retryCount"]);
  return result.retryCount || 0;
}

async function incrementRetryCount() {
  const current = await getRetryCount();
  const next = current + 1;
  await chrome.storage.local.set({ retryCount: next });
  return next;
}

async function scheduleRetryIfAllowed() {
  const retryCount = await incrementRetryCount();
  if (retryCount <= MAX_RETRIES) {
    chrome.alarms.create(RETRY_ALARM, { delayInMinutes: RETRY_DELAY_MINUTES });
  }
}

async function handleExportAlarm() {
  const profileConfig = await loadProfileConfig();
  if (!profileConfig) {
    setBadgeError("!");
    return;
  }

  const bookmarkTree = await getBookmarkTree();
  const payload = buildExportPayload(profileConfig, bookmarkTree);

  try {
    await sendToNativeHost(payload);
    clearBadge();
    await clearError();
    await storeLastExportTime();
    await clearRetryCount();
  } catch (error) {
    setBadgeError("ERR");
    await storeError(error.message);
    await scheduleRetryIfAllowed();
  }
}

function handleRetryAlarm() {
  scheduleExport();
}

function handleAlarm(alarm) {
  if (alarm.name === EXPORT_ALARM) {
    handleExportAlarm();
  }
  if (alarm.name === RETRY_ALARM) {
    handleRetryAlarm();
  }
}

function handleBookmarkEvent() {
  scheduleExport();
}

chrome.bookmarks.onCreated.addListener(handleBookmarkEvent);
chrome.bookmarks.onRemoved.addListener(handleBookmarkEvent);
chrome.bookmarks.onChanged.addListener(handleBookmarkEvent);
chrome.bookmarks.onMoved.addListener(handleBookmarkEvent);

chrome.alarms.onAlarm.addListener(handleAlarm);

chrome.runtime.onMessage.addListener((message) => {
  if (message.action === "exportNow") {
    handleExportAlarm();
  }
});

scheduleExport();
