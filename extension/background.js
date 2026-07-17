/**
 * FeedCheck - Background Service Worker
 * 
 * Handles communication between content script and the backend API.
 */

const API_BASE_URL = "http://localhost:8000";

let isActive = false;

// Initialize state
chrome.storage.local.get(["feedcheck_active"], (result) => {
  isActive = result.feedcheck_active || false;
});

// Listen for messages
chrome.runtime.onMessage.addListener((message, sender, sendResponse) => {
  if (message.type === "GET_STATE") {
    sendResponse({ active: isActive });
    return false;
  }

  if (message.type === "TOGGLE_STATE") {
    isActive = !isActive;
    chrome.storage.local.set({ feedcheck_active: isActive });
    chrome.tabs.query({}, (tabs) => {
      tabs.forEach((tab) => {
        chrome.tabs.sendMessage(tab.id, {
          type: "STATE_CHANGED",
          active: isActive,
        }).catch(() => {});
      });
    });
    sendResponse({ active: isActive });
    return false;
  }

  if (message.type === "VERIFY_POST") {
    // Use async handling properly
    handleVerify(message.payload).then(sendResponse);
    return true; // MUST return true to keep channel open for async
  }

  return false;
});

async function handleVerify(payload) {
  try {
    const { postId, postText, platform } = payload;

    const controller = new AbortController();
    const timeoutId = setTimeout(() => controller.abort(), 60000); // 60s timeout

    const response = await fetch(`${API_BASE_URL}/verify`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        post_id: postId,
        post_text: postText,
        platform: platform,
      }),
      signal: controller.signal,
    });

    clearTimeout(timeoutId);

    if (!response.ok) {
      const error = await response.text();
      return { success: false, error: `API error (${response.status}): ${error}` };
    }

    const data = await response.json();
    return { success: true, data: data };
  } catch (error) {
    return { success: false, error: error.message || "Request failed" };
  }
}
