# FeedCheck 🔍

**Real-time social media fact-checking powered by AI**

A browser extension that passively monitors your LinkedIn or X (Twitter) feed, detects bold factual claims, and automatically verifies them using a RocketRide Cloud pipeline with Tavily for real-time web grounding.

Built for **HackwithSeattle 2.0** — Live Fact-Checking track.

## Architecture

```
┌─────────────────────────────────────────────────────────────────────┐
│                        BROWSER (Edge/Chrome)                         │
│                                                                     │
│  ┌──────────────┐     chrome.runtime      ┌──────────────────┐     │
│  │Content Script │ ────────────────────── │ Service Worker    │     │
│  │(Feed Monitor) │ ◄──────────────────── │ (background.js)  │     │
│  │              │                         │                  │     │
│  │• DOM Walker  │                         │• API calls       │     │
│  │• Badge UI    │                         │• State mgmt      │     │
│  │• Popup       │                         └────────┬─────────┘     │
│  └──────────────┘                                  │               │
└────────────────────────────────────────────────────┼───────────────┘
                                                     │
                                            HTTPS POST /verify
                                                     │
                                                     ▼
┌─────────────────────────────────────────────────────────────────────┐
│                     BACKEND (FastAPI + Python)                        │
│                                                                     │
│  ┌─────────────────────────────────────────────────────────────┐   │
│  │              RocketRide Cloud Pipeline                        │   │
│  │                                                             │   │
│  │  ┌──────────┐    ┌──────────────┐    ┌─────────────────┐   │   │
│  │  │  Step 1  │    │    Step 2    │    │     Step 3      │   │   │
│  │  │  Claim   │───▶│  Web Search  │───▶│   Evidence      │   │   │
│  │  │Detection │    │   (Tavily)   │    │  Evaluation     │   │   │
│  │  │  (Groq)  │    │              │    │    (Groq)       │   │   │
│  │  └──────────┘    └──────────────┘    └─────────────────┘   │   │
│  │                                                             │   │
│  └─────────────────────────────────────────────────────────────┘   │
│                                                                     │
│  ┌─────────────────┐  ┌──────────────────────────────────────┐     │
│  │ Budget Guardrails│  │ Usage Tracker (tokens, searches, RPM)│     │
│  └─────────────────┘  └──────────────────────────────────────┘     │
└─────────────────────────────────────────────────────────────────────┘
         │                        │                        │
         ▼                        ▼                        ▼
┌─────────────────┐   ┌───────────────────┐   ┌──────────────────┐
│  RocketRide     │   │   Tavily API      │   │    Groq API      │
│  Cloud          │   │                   │   │                  │
│                 │   │• Real-time web    │   │• Llama 3.3 70B   │
│• Pipeline host  │   │  search           │   │• 800+ tok/sec    │
│• Observability  │   │• Sourced answers  │   │• Claim detection │
│• Tracing        │   │• 5 results/query  │   │• Evidence eval   │
└─────────────────┘   └───────────────────┘   └──────────────────┘
```

## How It Works

1. **Feed Monitoring** — Content script uses a DOM tree walker to find posts with substantial text (120+ chars), filtering sidebars and ads
2. **Claim Extraction** — Groq LLM identifies verifiable factual claims (statistics, percentages, attributed assertions) and filters out opinions
3. **Web Verification** — Tavily searches the live web for each claim, returning 5 sourced results with URLs and content
4. **Verdict Scoring** — Groq evaluates evidence against the claim, producing verified/debunked/inconclusive with confidence 0.00–1.00
5. **Badge Injection** — Extension injects clickable ✅/❌/⚠️ badges showing the claim text, confidence, and "tap for sources"
6. **Citation Popup** — Click any badge to see sources with domain, title, snippet, and clickable links

## Project Structure

```
FeedCheck/
├── extension/              # Browser extension (Manifest V3)
│   ├── manifest.json       # Extension config (LinkedIn + X permissions)
│   ├── content.js          # DOM walker, badge injection, popup UI
│   ├── background.js       # Service worker (API communication)
│   ├── popup.html/js/css   # Extension toggle UI
│   ├── styles.css          # Badge and popup styles
│   └── icons/              # Extension icons
├── backend/                # Python backend
│   ├── main.py             # FastAPI server, 3-step pipeline, guardrails
│   ├── pipeline.pipe       # RocketRide pipeline definition (JSON)
│   ├── deploy.py           # RocketRide Cloud deployment script
│   ├── requirements.txt    # Python dependencies
│   └── .env.template       # Environment variables template
└── README.md
```

## Setup

### 1. Backend

```bash
cd backend
pip install -r requirements.txt
cp .env.template .env
# Fill in your API keys (see below)
python main.py
```

### 2. Browser Extension

1. Open Edge/Chrome → `edge://extensions/` or `chrome://extensions/`
2. Enable "Developer mode"
3. Click "Load unpacked" → select the `extension/` folder
4. Click the FeedCheck icon → Enable

### 3. API Keys Needed

| Service | Get key at | Purpose |
|---------|-----------|---------|
| Groq | [console.groq.com](https://console.groq.com) | LLM inference (free, no CC) |
| Tavily | [app.tavily.com](https://app.tavily.com) | Web search (1000 free/month) |
| RocketRide | [cloud.rocketride.ai](https://cloud.rocketride.ai) | Pipeline hosting |

### 4. Deploy to RocketRide Cloud

```bash
cd backend
python deploy.py
```

## Budget Guardrails

Built-in protections to prevent exhausting free tier limits:

- **80K token daily cap** (Groq limit: 100K)
- **50 searches per session** (Tavily limit: 1000/month)
- **5 posts/minute max** throughput
- **2-second minimum** between LLM calls
- **1 post at a time** — full pipeline completes before next post
- **`/usage` endpoint** — monitor budget in real-time

## Tech Stack

| Layer | Technology | Role |
|-------|-----------|------|
| Frontend | Chrome/Edge Extension (MV3) | Feed monitoring, badge UI |
| Backend | Python FastAPI + Uvicorn | Pipeline orchestration |
| LLM | Groq (Llama 3.3 70B) | Claim detection + evaluation |
| Web Search | Tavily (advanced depth) | Real-time sourced results |
| Pipeline | RocketRide Cloud | Hosting, observability, tracing |

## Example Output

```json
{
  "post_id": "test-001",
  "claims": [
    {
      "claim_text": "Tesla delivered over 1.8 million vehicles in 2023",
      "verdict": "verified",
      "confidence": 0.90,
      "explanation": "Multiple sources confirm Tesla delivered over 1.8 million vehicles in 2023",
      "sources": [
        {
          "url": "https://www.sec.gov/Archives/edgar/data/1318605/...",
          "title": "Tesla Annual Report 2023",
          "snippet": "We produced and delivered over 1.8 million EVs globally..."
        },
        {
          "url": "https://www.cnbc.com/2024/01/02/tesla-tsla-q4-2023...",
          "title": "Tesla reported 485,000 deliveries in Q4, bringing 2023 total to 1.8 million",
          "snippet": "..."
        }
      ]
    }
  ]
}
```

## Hackathon Requirements

- ✅ **RocketRide Cloud** — Pipeline connected and deployed (`INFO: RocketRide Cloud connection verified`)
- ✅ **Real-time Web Search** — Tavily API called for every claim, no hardcoded results
- ✅ **Cited Output** — Every verdict includes HTTPS source URLs
- ✅ **Deep Integration** — Pipeline orchestrates full workflow with observability

## License

MIT
