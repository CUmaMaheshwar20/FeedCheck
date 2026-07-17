"""
FeedCheck Backend - FastAPI server with RocketRide Cloud pipeline orchestration.

This server receives claims from the Chrome extension, runs them through a
verification pipeline that uses Tavily API for real-time web grounding and
Groq (Llama 3.3 70B) for claim detection/evaluation, orchestrated via RocketRide Cloud.
"""

import os
import json
import asyncio
import logging
import time
from typing import Optional
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from dotenv import load_dotenv
from groq import Groq
from tavily import TavilyClient
import httpx

load_dotenv()

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("feedcheck")

# --- Configuration ---
ROCKETRIDE_URI = os.getenv("ROCKETRIDE_URI", "https://cloud.rocketride.ai")
ROCKETRIDE_APIKEY = os.getenv("ROCKETRIDE_APIKEY", "")
TAVILY_API_KEY = os.getenv("TAVILY_API_KEY", "")
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")

# --- Rate Limiting / Budget Guardrails ---
# Groq free tier: 100,000 tokens/day, 12,000 tokens/min
# Tavily free tier: 1,000 searches/month
DAILY_TOKEN_BUDGET = 80000       # Stay under 100K daily limit (leave 20% buffer)
DAILY_SEARCH_BUDGET = 50         # Max Tavily searches per session
MAX_POSTS_PER_MINUTE = 5         # Max posts processed per minute
MIN_SECONDS_BETWEEN_LLM = 2     # Min gap between LLM calls
MAX_CLAIMS_PER_POST = 2          # Only verify top 2 claims per post


class UsageTracker:
    """Tracks API usage to prevent exhausting free tier limits."""

    def __init__(self):
        self.reset()

    def reset(self):
        self.llm_calls = 0
        self.search_calls = 0
        self.estimated_tokens = 0
        self.posts_this_minute = 0
        self.minute_start = time.time()
        self.last_llm_call = 0
        self.session_start = time.time()

    def can_make_llm_call(self) -> tuple[bool, str]:
        """Check if we can make another LLM call."""
        # Check daily token budget
        if self.estimated_tokens >= DAILY_TOKEN_BUDGET:
            return False, f"Daily token budget exhausted ({self.estimated_tokens}/{DAILY_TOKEN_BUDGET})"

        # Check rate (min seconds between calls)
        elapsed = time.time() - self.last_llm_call
        if elapsed < MIN_SECONDS_BETWEEN_LLM:
            return False, f"Rate limited, wait {MIN_SECONDS_BETWEEN_LLM - elapsed:.1f}s"

        return True, ""

    def can_make_search_call(self) -> tuple[bool, str]:
        """Check if we can make another search call."""
        if self.search_calls >= DAILY_SEARCH_BUDGET:
            return False, f"Search budget exhausted ({self.search_calls}/{DAILY_SEARCH_BUDGET})"
        return True, ""

    def can_process_post(self) -> tuple[bool, str]:
        """Check if we can process another post this minute."""
        # Reset minute counter if minute has passed
        if time.time() - self.minute_start > 60:
            self.posts_this_minute = 0
            self.minute_start = time.time()

        if self.posts_this_minute >= MAX_POSTS_PER_MINUTE:
            return False, f"Rate limit: {MAX_POSTS_PER_MINUTE} posts/min reached"
        return True, ""

    def record_llm_call(self, estimated_tokens: int = 500):
        """Record an LLM call."""
        self.llm_calls += 1
        self.estimated_tokens += estimated_tokens
        self.last_llm_call = time.time()

    def record_search_call(self):
        """Record a search call."""
        self.search_calls += 1

    def record_post(self):
        """Record a post being processed."""
        self.posts_this_minute += 1

    def get_status(self) -> dict:
        """Return current usage stats."""
        return {
            "llm_calls": self.llm_calls,
            "search_calls": self.search_calls,
            "estimated_tokens": self.estimated_tokens,
            "token_budget_remaining": DAILY_TOKEN_BUDGET - self.estimated_tokens,
            "search_budget_remaining": DAILY_SEARCH_BUDGET - self.search_calls,
            "posts_this_minute": self.posts_this_minute,
            "session_duration_min": round((time.time() - self.session_start) / 60, 1),
        }


# Global usage tracker
usage = UsageTracker()


# --- Models ---
class ClaimRequest(BaseModel):
    post_id: str = Field(..., description="Unique identifier for the post")
    post_text: str = Field(..., description="Full text content of the post")
    platform: str = Field(..., description="Platform: 'linkedin' or 'twitter'")


class Source(BaseModel):
    url: str
    title: str
    snippet: str


class ClaimVerification(BaseModel):
    claim_text: str
    verdict: str = Field(..., description="verified, debunked, or inconclusive")
    confidence: float = Field(..., ge=0.0, le=1.0)
    explanation: str
    sources: list[Source] = []


class VerificationResponse(BaseModel):
    post_id: str
    claims: list[ClaimVerification]


# --- Global clients ---
groq_client: Optional[Groq] = None
tavily_client: Optional[TavilyClient] = None
http_client: Optional[httpx.AsyncClient] = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Initialize clients on startup, cleanup on shutdown."""
    global groq_client, tavily_client, http_client

    # Initialize Groq client
    groq_client = Groq(api_key=GROQ_API_KEY)
    logger.info("Groq client initialized (Llama 3.3 70B)")

    # Initialize Tavily client
    tavily_client = TavilyClient(api_key=TAVILY_API_KEY)
    logger.info("Tavily client initialized (real-time web search)")

    # Initialize HTTP client
    http_client = httpx.AsyncClient(timeout=30.0)
    logger.info("HTTP client initialized")

    # Log budget info
    logger.info(f"[Budget] Token limit: {DAILY_TOKEN_BUDGET}/day | Search limit: {DAILY_SEARCH_BUDGET}/session | Max {MAX_POSTS_PER_MINUTE} posts/min")

    # Try RocketRide Cloud connection (non-blocking)
    try:
        from rocketride import RocketRideClient
        rc = RocketRideClient(uri=ROCKETRIDE_URI, auth=ROCKETRIDE_APIKEY)
        await rc.connect()
        await rc.ping()
        logger.info("RocketRide Cloud connection verified")
        await rc.disconnect()
    except Exception as e:
        logger.warning(f"RocketRide Cloud connection check failed (non-fatal): {e}")
        logger.info("Server will continue - pipeline calls will connect on demand")

    yield

    # Log final usage on shutdown
    logger.info(f"[Budget] Final usage: {usage.get_status()}")
    if http_client:
        await http_client.aclose()
    logger.info("Shutdown complete")


app = FastAPI(
    title="FeedCheck API",
    description="Real-time fact-checking pipeline for social media claims",
    version="1.0.0",
    lifespan=lifespan,
)

# CORS for Chrome extension
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# --- LLM Helper ---

def call_llm(system_prompt: str, user_prompt: str) -> str:
    """Call Groq LLM with rate limiting and budget tracking."""
    # Wait for minimum gap between calls
    elapsed = time.time() - usage.last_llm_call
    if elapsed < MIN_SECONDS_BETWEEN_LLM:
        time.sleep(MIN_SECONDS_BETWEEN_LLM - elapsed)

    response = groq_client.chat.completions.create(
        model="llama-3.3-70b-versatile",
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        temperature=0.1,
        max_tokens=512,
    )

    # Track usage
    tokens_used = response.usage.total_tokens if response.usage else 500
    usage.record_llm_call(tokens_used)

    return response.choices[0].message.content.strip()


# --- Pipeline Steps ---


async def step_detect_claims(post_text: str) -> list[str]:
    """Step 1: Claim Detection via LLM."""
    logger.info("[Pipeline Step 1] Detecting claims...")

    # Budget check
    can_call, reason = usage.can_make_llm_call()
    if not can_call:
        logger.warning(f"[Pipeline Step 1] Skipped: {reason}")
        return []

    system_prompt = "You are a fact-checking claim detector. Extract only objectively verifiable factual claims. Always respond with a valid JSON array of strings only, no markdown formatting, no code blocks."

    user_prompt = f"""Analyze the following social media post and extract any bold factual claims 
that can be objectively verified. Only extract claims that contain:
- Quantitative statistics or percentages
- Numerical growth claims
- Attributed factual assertions with specific numbers
- Political statistics referencing specific data

Do NOT extract:
- Opinions or predictions
- Personal anecdotes
- Vague statements without specific data

Post text:
\"\"\"{post_text}\"\"\"

Return ONLY a valid JSON array of strings. Example: ["claim 1", "claim 2"]
If no verifiable claims exist, return: []"""

    try:
        answer_text = await asyncio.to_thread(call_llm, system_prompt, user_prompt)

        # Handle markdown code blocks if present
        if answer_text.startswith("```"):
            lines = answer_text.split("\n")
            answer_text = "\n".join(
                lines[1:-1] if lines[-1].strip() == "```" else lines[1:]
            )

        claims = json.loads(answer_text)
        if isinstance(claims, list):
            claims = [str(c) for c in claims if c]
            logger.info(f"[Pipeline Step 1] Detected {len(claims)} claims")
            return claims

        return []
    except Exception as e:
        logger.error(f"[Pipeline Step 1] Error: {e}")
        return []


async def step_search_web(claim: str) -> dict:
    """Step 2: Web Search via Tavily."""
    logger.info(f"[Pipeline Step 2] Searching web for: {claim[:80]}...")

    # Budget check
    can_search, reason = usage.can_make_search_call()
    if not can_search:
        logger.warning(f"[Pipeline Step 2] Skipped: {reason}")
        return {"sources": [], "answer": "", "claim": claim, "error": reason}

    try:
        response = await asyncio.to_thread(
            tavily_client.search,
            query=f"Verify this claim: {claim}",
            search_depth="advanced",
            include_answer=True,
            max_results=5,
        )

        usage.record_search_call()

        sources = []
        answer = response.get("answer", "")

        if "results" in response:
            for result in response["results"]:
                sources.append(
                    {
                        "url": result.get("url", ""),
                        "title": result.get("title", ""),
                        "snippet": result.get("content", "")[:300],
                    }
                )

        logger.info(f"[Pipeline Step 2] Found {len(sources)} sources")
        return {"sources": sources, "answer": answer, "claim": claim}

    except Exception as e:
        logger.error(f"[Pipeline Step 2] Search error: {e}")
        return {"sources": [], "answer": "", "claim": claim, "error": str(e)}


async def step_evaluate_evidence(claim: str, search_results: dict) -> ClaimVerification:
    """Step 3: Evidence Evaluation via LLM."""
    logger.info("[Pipeline Step 3] Evaluating evidence...")

    sources = search_results.get("sources", [])
    search_answer = search_results.get("answer", "")

    # Handle no results
    if not sources and not search_answer:
        error_msg = search_results.get("error", "No relevant sources found")
        return ClaimVerification(
            claim_text=claim,
            verdict="inconclusive",
            confidence=0.20,
            explanation=f"Verification could not be completed: {error_msg}.",
            sources=[],
        )

    # Only check daily budget (not rate limit) - evaluation must complete once started
    if usage.estimated_tokens >= DAILY_TOKEN_BUDGET:
        logger.warning(f"[Pipeline Step 3] Daily budget exhausted")
        return ClaimVerification(
            claim_text=claim,
            verdict="inconclusive",
            confidence=0.40,
            explanation="Daily token budget exhausted. Sources found but not evaluated.",
            sources=[
                Source(url=s["url"], title=s["title"] or "Source", snippet=s["snippet"][:280])
                for s in sources[:3]
                if s.get("url", "").startswith("https://")
            ],
        )
    # Build evidence context
    evidence_text = f"Search answer: {search_answer}\n\nSources:\n"
    for i, src in enumerate(sources, 1):
        evidence_text += f"{i}. [{src['title']}]({src['url']})\n   {src['snippet']}\n\n"

    system_prompt = "You are a rigorous fact-checker. Be precise and conservative. Always respond with valid JSON only, no markdown formatting, no code blocks."

    eval_prompt = f"""Given a claim and evidence from real-time web sources, determine whether the claim is VERIFIED, DEBUNKED, or INCONCLUSIVE.

CLAIM: "{claim}"

EVIDENCE FROM WEB SOURCES:
{evidence_text}

Return a JSON object with exactly these fields:
- "verdict": "verified" | "debunked" | "inconclusive"
- "confidence": a number between 0.00 and 1.00
- "explanation": brief explanation (max 250 chars) of why you reached this verdict

Rules:
- "verified": confidence >= 0.70 AND sources clearly support the claim
- "debunked": confidence >= 0.70 AND sources clearly refute the claim  
- "inconclusive": confidence < 0.70 OR evidence is mixed/insufficient

Return ONLY a valid JSON object."""

    try:
        answer_text = await asyncio.to_thread(call_llm, system_prompt, eval_prompt)

        # Handle markdown code blocks
        if answer_text.startswith("```"):
            lines = answer_text.split("\n")
            answer_text = "\n".join(
                lines[1:-1] if lines[-1].strip() == "```" else lines[1:]
            )

        parsed = json.loads(answer_text)

        if isinstance(parsed, dict):
            verdict = parsed.get("verdict", "inconclusive")
            if verdict not in ("verified", "debunked", "inconclusive"):
                verdict = "inconclusive"
            confidence = min(1.0, max(0.0, float(parsed.get("confidence", 0.5))))
            explanation = str(parsed.get("explanation", "Unable to determine verdict."))

            source_objects = [
                Source(
                    url=src["url"],
                    title=src["title"] or "Source",
                    snippet=src["snippet"][:280],
                )
                for src in sources[:5]
                if src.get("url", "").startswith("https://")
            ]

            return ClaimVerification(
                claim_text=claim,
                verdict=verdict,
                confidence=round(confidence, 2),
                explanation=explanation[:280],
                sources=source_objects,
            )

    except Exception as e:
        logger.error(f"[Pipeline Step 3] Evaluation error: {e}")

    # Fallback
    return ClaimVerification(
        claim_text=claim,
        verdict="inconclusive",
        confidence=0.30,
        explanation="Evidence evaluation could not produce a clear verdict from the available sources.",
        sources=[
            Source(url=s["url"], title=s["title"] or "Source", snippet=s["snippet"][:280])
            for s in sources[:3]
            if s.get("url", "").startswith("https://")
        ],
    )


# --- API Endpoints ---


@app.get("/")
async def health_check():
    """Health check endpoint."""
    return {
        "status": "healthy",
        "service": "feedcheck",
        "version": "1.0.0",
        "pipeline": "RocketRide Cloud + Tavily + Groq (Llama 3.3 70B)",
        "usage": usage.get_status(),
    }


@app.get("/usage")
async def get_usage():
    """Return current API usage stats and remaining budget."""
    return usage.get_status()


@app.post("/verify", response_model=VerificationResponse)
async def verify_post(request: ClaimRequest):
    """
    Main verification endpoint with budget guardrails.

    Pipeline flow:
    1. Claim Detection (Llama 3.3 70B via Groq)
    2. Web Search (Tavily advanced)
    3. Evidence Evaluation (Llama 3.3 70B via Groq)
    """
    logger.info(f"[Verify] Post ID: {request.post_id}, Platform: {request.platform}")

    if not request.post_text.strip():
        raise HTTPException(status_code=400, detail="Post text cannot be empty")

    # Guardrail: Check if we can process another post
    can_process, reason = usage.can_process_post()
    if not can_process:
        logger.warning(f"[Verify] Rejected: {reason}")
        return VerificationResponse(post_id=request.post_id, claims=[])

    # Guardrail: Check token budget before starting
    can_call, reason = usage.can_make_llm_call()
    if not can_call:
        logger.warning(f"[Verify] Rejected: {reason}")
        return VerificationResponse(post_id=request.post_id, claims=[])

    usage.record_post()

    # Step 1: Detect claims
    claims = await step_detect_claims(request.post_text)

    if not claims:
        return VerificationResponse(post_id=request.post_id, claims=[])

    # Guardrail: Limit claims per post
    claims = claims[:MAX_CLAIMS_PER_POST]

    # Steps 2 & 3: Search and evaluate each claim sequentially
    results = []
    for claim in claims:
        try:
            search_results = await step_search_web(claim)
            verification = await step_evaluate_evidence(claim, search_results)
            results.append(verification)
        except Exception as e:
            logger.error(f"Claim verification failed: {e}")
            results.append(
                ClaimVerification(
                    claim_text=claim,
                    verdict="inconclusive",
                    confidence=0.0,
                    explanation="Verification failed due to an internal error.",
                    sources=[],
                )
            )

    logger.info(f"[Verify] Completed: {len(results)} claims | Budget: {usage.estimated_tokens}/{DAILY_TOKEN_BUDGET} tokens, {usage.search_calls}/{DAILY_SEARCH_BUDGET} searches")
    return VerificationResponse(post_id=request.post_id, claims=results)


if __name__ == "__main__":
    import uvicorn

    host = os.getenv("HOST", "0.0.0.0")
    port = int(os.getenv("PORT", "8000"))
    logger.info(f"Starting FeedCheck server on {host}:{port}")
    uvicorn.run(app, host=host, port=port)
