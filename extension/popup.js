/**
 * FeedCheck - Popup Script
 * Handles the extension popup toggle and state display.
 */

document.addEventListener("DOMContentLoaded", () => {
  const toggleBtn = document.getElementById("toggle-btn");
  const statusDot = document.getElementById("status-dot");
  const statusText = document.getElementById("status-text");

  // Get current state
  chrome.runtime.sendMessage({ type: "GET_STATE" }, (response) => {
    if (response) {
      updateUI(response.active);
    }
  });

  // Toggle button click
  toggleBtn.addEventListener("click", () => {
    chrome.runtime.sendMessage({ type: "TOGGLE_STATE" }, (response) => {
      if (response) {
        updateUI(response.active);
      }
    });
  });

  function updateUI(active) {
    if (active) {
      statusDot.classList.add("active");
      statusDot.classList.remove("inactive");
      statusText.textContent = "Active";
      toggleBtn.textContent = "Disable FeedCheck";
      toggleBtn.classList.add("active");
    } else {
      statusDot.classList.remove("active");
      statusDot.classList.add("inactive");
      statusText.textContent = "Inactive";
      toggleBtn.textContent = "Enable FeedCheck";
      toggleBtn.classList.remove("active");
    }
  }
});
