# FeedCheck 🔍

**Real-time social media fact-checking powered by AI**

A Chrome browser extension that passively monitors your LinkedIn or X (Twitter) feed, detects bold factual claims, and automatically verifies them using a RocketRide Cloud pipeline with Linkup API for real-time web grounding.

## Architecture

```
┌──────────────────┐     HTTPS POST      ┌──────────────────────────────┐
│  Chrome Extension│ ──────────────────► │  Backend API (FastAPI)        │
│  (Content Script)│ ◄────────────────── │  Deployed on RocketRide Cloud │
└──────────────────┘     JSON Response   └──────────┬───────────────────┘
                                                    │
                                                    │ Linkup API
                                                    ▼
                                          ┌─────────────────────┐
                                          │  Linkup Web Search   │
                                          │  (Real-time sources) │
                                          └─────────────────────┘
```

## Project Structure

```
feedcheck/
├── extension/              # Chrome browser extension
│   ├── manifest.json       # Extension manifest v3
│   ├── content.js          # Content script (feed monitoring + badge injection)
│   ├── background.js       # Service worker (API communication)
│   ├── popup.html          # Extension popup UI
│   ├── popup.js            # Popup logic (toggle on/off)
│   ├── popup.css           # Popup styles
│   └── styles.css          # Injected badge styles
├── backend/                # RocketRide Cloud pipeline backend
│   ├── main.py             # FastAPI server + RocketRide pipeline orchestration
│   ├── pipeline.pipe       # RocketRide pipeline definition (JSON)
│   ├── deploy.py           # Deployment script for RocketRide Cloud
│   ├── requirements.txt    # Python dependencies
│   └── .env.template       # Environment variables template
└── README.md
```

## Setup

### 1. Backend (RocketRide Cloud + Linkup)

```bash
cd backend
pip install -r requirements.txt
cp .env.template .env
# Fill in your ROCKETRIDE_APIKEY and LINKUP_API_KEY
python main.py
```

### 2. Chrome Extension

1. Open Chrome → `chrome://extensions/`
2. Enable "Developer mode"
3. Click "Load unpacked" → select the `extension/` folder
4. Click the FeedCheck icon to activate

### 3. Deploy to RocketRide Cloud

```bash
cd backend
python deploy.py
```

## Hackathon Requirements Checklist

- ✅ **RocketRide Cloud Deployment** — Pipeline deployed to cloud.rocketride.ai
- ✅ **Linkup Integration** — Active Linkup API calls for every claim verification
- ✅ **Cited, Grounded Output** — Every verdict includes source URLs
- ✅ **Deep Integration** — Full pipeline orchestration with observability

## Tech Stack

- **Frontend**: Chrome Extension (Manifest V3, content scripts)
- **Backend**: Python FastAPI + RocketRide Python SDK
- **AI Pipeline**: RocketRide Cloud (claim detection + verification agents)
- **Web Search**: Linkup API (standard + deep search)
- **LLM**: OpenAI GPT-4o (via RocketRide pipeline)

## How It Works

1. **Feed Monitoring** — Content script observes DOM mutations on LinkedIn/X
2. **Claim Extraction** — Posts with factual claims are detected via LLM analysis
3. **Verification Pipeline** — RocketRide Cloud pipeline orchestrates:
   - Claim parsing and query formulation
   - Linkup API search for real-time sources
   - Evidence evaluation and confidence scoring
   - Verdict generation with citations
4. **Badge Injection** — Results displayed as ✅/❌/⚠️ badges on posts
5. **Citation Display** — Click badge to see sources and evidence

## License

MIT
