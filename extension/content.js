/**
 * FeedCheck - Content Script
 * 
 * Uses a brute-force approach to find post text on LinkedIn/X.
 * Finds ANY element with substantial text content in the feed area.
 */

(() => {
  "use strict";

  console.log("[FeedCheck] Content script loaded on:", window.location.hostname);

  let isActive = false;
  const processedTexts = new Set(); // Track by text hash to avoid duplicates
  let observer = null;

  const platform = (() => {
    const host = window.location.hostname;
    if (host.includes("linkedin.com")) return "linkedin";
    if (host.includes("twitter.com") || host.includes("x.com")) return "twitter";
    return null;
  })();

  console.log("[FeedCheck] Platform:", platform);

  function init() {
    if (!platform) return;

    chrome.runtime.sendMessage({ type: "GET_STATE" }, (response) => {
      if (chrome.runtime.lastError) return;
      if (response) {
        isActive = response.active;
        console.log("[FeedCheck] State:", isActive ? "ACTIVE" : "INACTIVE");
        if (isActive) startMonitoring();
      }
    });

    chrome.runtime.onMessage.addListener((message) => {
      if (message.type === "STATE_CHANGED") {
        isActive = message.active;
        console.log("[FeedCheck] State changed:", isActive ? "ACTIVE" : "INACTIVE");
        if (isActive) startMonitoring();
        else stopMonitoring();
      }
    });
  }

  function startMonitoring() {
    if (observer) return;
    console.log("[FeedCheck] Starting monitoring...");

    // Wait for page to fully load
    setTimeout(doScan, 5000);

    observer = new MutationObserver(() => {
      if (!isActive) return;
      clearTimeout(observer._t);
      observer._t = setTimeout(doScan, 3000);
    });
    observer.observe(document.body, { childList: true, subtree: true });
    window.addEventListener("scroll", () => {
      if (!isActive) return;
      clearTimeout(observer._s);
      observer._s = setTimeout(doScan, 2000);
    }, { passive: true });
  }

  function stopMonitoring() {
    if (observer) { observer.disconnect(); observer = null; }
  }

  function doScan() {
    if (!isActive) return;

    // BRUTE FORCE: Walk the entire document and find elements with substantial text
    // that look like social media post content
    const found = [];

    // Strategy: find all elements whose DIRECT text (not children) is substantial
    const walker = document.createTreeWalker(
      document.body,
      NodeFilter.SHOW_ELEMENT,
      {
        acceptNode: (node) => {
          // Skip scripts, styles, inputs
          const tag = node.tagName.toLowerCase();
          if (['script', 'style', 'input', 'button', 'nav', 'header', 'noscript', 'svg', 'img'].includes(tag)) {
            return NodeFilter.FILTER_REJECT;
          }
          // Skip sidebar/news/ads sections
          const cl = node.className || '';
          const id = node.id || '';
          if (cl.includes('news') || cl.includes('sidebar') || cl.includes('aside') || 
              cl.includes('ad-') || cl.includes('premium') || cl.includes('right-rail') ||
              id.includes('aside') || id.includes('sidebar')) {
            return NodeFilter.FILTER_REJECT;
          }
          // Skip elements inside aside tags
          if (node.closest && node.closest('aside')) {
            return NodeFilter.FILTER_REJECT;
          }
          return NodeFilter.FILTER_ACCEPT;
        }
      }
    );

    const candidates = [];
    let node;
    while (node = walker.nextNode()) {
      // Get this element's text content
      const text = node.innerText;
      if (!text || text.length < 120 || text.length > 5000) continue;

      // Check if it's in viewport-ish area
      const rect = node.getBoundingClientRect();
      if (rect.height < 50 || rect.height > 800) continue;
      if (rect.width < 200) continue;
      if (rect.top > window.innerHeight + 500) continue;
      if (rect.bottom < -500) continue;

      // Check it has limited child elements (it's a "leaf-ish" container)
      const childElements = node.querySelectorAll('*');
      if (childElements.length > 200) continue; // Too complex, probably a container

      // Score: prefer elements that are not too deep and have good text density
      const textDensity = text.length / (childElements.length + 1);
      if (textDensity < 5) continue;

      candidates.push({ el: node, text: text.trim(), density: textDensity, height: rect.height });
    }

    // Sort by text density (higher = more likely a post)
    candidates.sort((a, b) => b.density - a.density);

    // Deduplicate overlapping elements (keep the most specific one)
    const selected = [];
    for (const cand of candidates) {
      let isChild = false;
      for (const sel of selected) {
        if (sel.el.contains(cand.el) || cand.el.contains(sel.el)) {
          isChild = true;
          break;
        }
      }
      if (!isChild && cand.text.length >= 80) {
        selected.push(cand);
      }
      if (selected.length >= 1) break; // Max 1 post per scan to avoid rate limits
    }

    console.log(`[FeedCheck] Scan: ${candidates.length} candidates, ${selected.length} selected`);

    for (const item of selected) {
      const hash = simpleHash(item.text.substring(0, 200));
      if (processedTexts.has(hash)) continue;
      processedTexts.add(hash);

      // Also mark shorter/longer variants as processed to prevent duplicates
      processedTexts.add(simpleHash(item.text.substring(0, 100)));
      processedTexts.add(simpleHash(item.text.substring(0, 300)));

      const postText = item.text.substring(0, 1000);
      const postId = "fc_" + hash;

      // Skip if this element already has a feedcheck badge
      if (item.el.querySelector('.feedcheck-badge')) continue;

      console.log(`[FeedCheck] Processing: "${postText.substring(0, 100)}..."`);

      // Inject ONE loading badge
      const badge = createBadge(postId, "loading", "⏳", "Checking facts...");
      item.el.appendChild(badge);

      // Send to backend
      chrome.runtime.sendMessage(
        { type: "VERIFY_POST", payload: { postId, postText, platform } },
        (response) => {
          if (chrome.runtime.lastError) {
            console.error("[FeedCheck] Error:", chrome.runtime.lastError.message);
            badge.remove();
            return;
          }

          badge.remove();

          if (response && response.success && response.data && response.data.claims) {
            const claims = response.data.claims;
            console.log(`[FeedCheck] Got ${claims.length} claims for post`);
            claims.forEach((claim, i) => {
              const vBadge = createVerdictBadge(claim, `${postId}_${i}`);
              item.el.appendChild(vBadge);
            });
          } else if (response && !response.success) {
            console.error("[FeedCheck] API error:", response.error);
          }
        }
      );
    }
  }

  // --- Badge creation ---
  function createBadge(id, type, icon, text) {
    const el = document.createElement("div");
    el.className = `feedcheck-badge feedcheck-${type}`;
    el.id = `feedcheck-${id}`;
    el.innerHTML = type === "loading"
      ? `<span class="feedcheck-spinner"></span><span class="feedcheck-badge-text">${text}</span>`
      : `<span class="feedcheck-badge-icon">${icon}</span><span class="feedcheck-badge-text">${text}</span>`;
    return el;
  }

  function createVerdictBadge(claim, id) {
    const icons = { verified: "✅", debunked: "❌", inconclusive: "⚠️" };
    const labels = { verified: "Verified", debunked: "Debunked", inconclusive: "Inconclusive" };
    const v = claim.verdict || "inconclusive";

    // Truncate claim text for badge display
    const shortClaim = (claim.claim_text || "").length > 60 
      ? claim.claim_text.substring(0, 57) + "..." 
      : claim.claim_text;

    const el = document.createElement("div");
    el.className = `feedcheck-badge feedcheck-${v}`;
    el.id = `feedcheck-v-${id}`;
    el.innerHTML = `
      <span class="feedcheck-badge-icon">${icons[v] || "❓"}</span>
      <span class="feedcheck-badge-text">${labels[v] || "Unknown"}</span>
      <span class="feedcheck-confidence">${Math.round((claim.confidence || 0) * 100)}%</span>
      <span class="feedcheck-claim-preview">"${esc(shortClaim)}"</span>
      <span class="feedcheck-tap-hint">tap for sources</span>
    `;

    el.addEventListener("click", (e) => {
      e.stopPropagation();
      e.preventDefault();
      showPopup(el, claim);
    });

    return el;
  }

  function showPopup(badgeEl, claim) {
    document.querySelectorAll(".feedcheck-popup").forEach(p => p.remove());

    const icons = { verified: "✅", debunked: "❌", inconclusive: "⚠️" };
    const labels = { verified: "Verified", debunked: "Debunked", inconclusive: "Inconclusive" };

    const sourcesHtml = (claim.sources && claim.sources.length > 0)
      ? claim.sources.map(src => `
          <div class="feedcheck-source">
            <a href="${esc(src.url)}" target="_blank" class="feedcheck-source-link">
              <span class="feedcheck-source-domain">${getDomain(src.url)}</span>
              <span class="feedcheck-source-title">${esc(src.title)}</span>
            </a>
            <p class="feedcheck-source-snippet">${esc(src.snippet)}</p>
          </div>`).join("")
      : '<p class="feedcheck-no-sources">No sources available</p>';

    const popup = document.createElement("div");
    popup.className = "feedcheck-popup";
    popup.innerHTML = `
      <div class="feedcheck-popup-header">
        <span>${icons[claim.verdict] || "❓"}</span>
        <span class="feedcheck-popup-verdict">${labels[claim.verdict] || "Unknown"}</span>
        <button class="feedcheck-popup-close">&times;</button>
      </div>
      <div class="feedcheck-popup-claim"><strong>Claim:</strong> ${esc(claim.claim_text)}</div>
      <div class="feedcheck-popup-explanation">${esc(claim.explanation)}</div>
      <div class="feedcheck-popup-sources"><strong>Sources:</strong>${sourcesHtml}</div>
    `;

    // Position popup fixed near the badge
    const rect = badgeEl.getBoundingClientRect();
    popup.style.position = "fixed";
    popup.style.top = (rect.bottom + 5) + "px";
    popup.style.left = Math.max(10, rect.left) + "px";
    popup.style.zIndex = "999999";
    
    document.body.appendChild(popup);

    popup.querySelector(".feedcheck-popup-close").onclick = (e) => { e.stopPropagation(); popup.remove(); };
    setTimeout(() => {
      document.addEventListener("click", function handler(e) {
        if (!popup.contains(e.target) && !badgeEl.contains(e.target)) { 
          popup.remove(); 
          document.removeEventListener("click", handler); 
        }
      });
    }, 300);
  }

  function esc(t) { const d = document.createElement("div"); d.textContent = t || ""; return d.innerHTML; }
  function getDomain(u) { try { return new URL(u).hostname.replace("www.", ""); } catch { return u; } }
  function simpleHash(str) {
    let h = 0;
    for (let i = 0; i < str.length; i++) h = ((h << 5) - h + str.charCodeAt(i)) | 0;
    return Math.abs(h).toString(36);
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})();
