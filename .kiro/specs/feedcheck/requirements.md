# Requirements Document

## Introduction

FeedCheck is a Chrome browser extension that passively monitors a user's LinkedIn or X (Twitter) feed, detects bold factual claims in posts, and automatically verifies them using a RocketRide Cloud-hosted AI pipeline with Linkup API integration for real-time web grounding. Verified or debunked results are injected as clickable badges directly onto the original posts, complete with source citation URLs. This project is built for the HackwithSeattle 2.0 hackathon under the "Live Fact-Checking" track.

## Glossary

- **Extension**: The Chrome/Chromium browser extension that runs as a content script on LinkedIn and X feeds
- **Feed**: The scrollable timeline of posts on LinkedIn or X (Twitter)
- **Post**: A single content item in the Feed containing text authored by a user
- **Claim**: A bold factual assertion within a Post that can be objectively verified (e.g., statistics, numerical growth claims, attributed quotes, controversial political stats)
- **Pipeline**: The AI agent workflow deployed on RocketRide Cloud that orchestrates claim detection, verification, and citation
- **RocketRide_Cloud**: The cloud platform (cloud.rocketride.ai) used to deploy and run the AI pipeline with observability
- **Linkup_API**: The real-time web search and research API used to fetch live sources for claim verification
- **Badge**: A small, clickable UI element injected adjacent to a Post indicating verification status
- **Verification_Result**: The output of the Pipeline containing a verdict (verified or debunked), a confidence score, and one or more source URLs
- **Source_URL**: A web address pointing to a credible source that supports or refutes a Claim

## Requirements

### Requirement 1: Feed Monitoring

**User Story:** As a user, I want the Extension to passively read my LinkedIn or X feed, so that factual claims are automatically detected without manual action.

#### Acceptance Criteria

1. WHILE the user is browsing LinkedIn (linkedin.com/feed), THE Extension SHALL monitor all Post elements currently rendered in the DOM for text containing potential Claims
2. WHILE the user is browsing X (twitter.com or x.com), THE Extension SHALL monitor all Post elements currently rendered in the DOM for text containing potential Claims
3. WHEN the user scrolls and new Post elements are added to the DOM, THE Extension SHALL detect and process them within 2 seconds of their insertion without requiring page reload or manual trigger
4. THE Extension SHALL maintain a persistent set of processed Post identifiers (scoped to the current browser tab and page session) and SHALL NOT submit any Post for verification more than once per page session
5. WHEN a Post element enters the visible viewport, THE Extension SHALL extract its text content and forward it to the Pipeline for Claim analysis

### Requirement 2: Claim Detection

**User Story:** As a user, I want the system to identify bold factual claims in posts, so that only verifiable assertions are sent for fact-checking.

#### Acceptance Criteria

1. WHEN a Post is detected, THE Pipeline SHALL analyze the Post text to identify Claims containing quantitative statistics, numerical growth percentages, attributed factual assertions, or political statistics that reference specific numbers or named sources
2. WHEN a Post contains no identifiable Claim, THE Pipeline SHALL skip that Post without injecting any Badge
3. WHEN a Post contains multiple Claims, THE Pipeline SHALL verify each Claim independently up to a maximum of 5 Claims per Post, prioritizing Claims with the most specific quantitative assertions
4. THE Pipeline SHALL classify a statement as a factual Claim only if it contains an assertion that can be objectively confirmed or refuted through external sources, and SHALL discard subjective opinions, predictions, and personal anecdotes without further processing
5. IF the Pipeline cannot extract or parse the text content of a Post, THEN THE Pipeline SHALL skip that Post without injecting any Badge and without sending a request to the Linkup_API

### Requirement 3: RocketRide Cloud Deployment

**User Story:** As a hackathon judge, I want the AI pipeline deployed on RocketRide Cloud, so that the mandatory platform integration requirement is satisfied.

#### Acceptance Criteria

1. THE Pipeline SHALL be deployed to and executed on RocketRide_Cloud at cloud.rocketride.ai
2. THE Pipeline SHALL expose an HTTPS API endpoint that the Extension calls to submit Claims for verification, accepting POST requests with a JSON body containing the Claim text and Post identifier
3. THE RocketRide_Cloud deployment SHALL provide observability into pipeline execution including step-level tracing with timestamps for each pipeline stage
4. THE Pipeline SHALL NOT execute locally or in Docker-only mode for the production demonstration
5. WHEN the Pipeline is deployed, THE RocketRide_Cloud deployment SHALL respond to a health-check GET request at the API root with a 200 status code confirming operational readiness

### Requirement 4: Linkup API Integration for Real-Time Verification

**User Story:** As a hackathon judge, I want agents to actively query the Linkup API for live web grounding, so that verification results are based on real-time sources rather than hardcoded data.

#### Acceptance Criteria

1. WHEN a Claim is submitted for verification, THE Pipeline SHALL call the Linkup_API to perform a real-time web search using a query derived from the Claim text
2. THE Pipeline SHALL use the Linkup_API search results to determine whether the Claim is supported or refuted by at least one source whose content directly addresses the specific assertion in the Claim
3. THE Pipeline SHALL NOT use hardcoded, cached, or pre-determined verification results; every Claim SHALL trigger a fresh Linkup_API request at the time of verification
4. WHEN the Linkup_API returns search results, THE Pipeline SHALL extract at least one Source_URL whose page content contains information directly relevant to confirming or denying the Claim
5. IF the Linkup_API returns an error response or is unreachable, THEN THE Pipeline SHALL return an "inconclusive" verdict with an explanation indicating that verification could not be completed due to a source retrieval failure
6. IF the Linkup_API returns zero results for a Claim query, THEN THE Pipeline SHALL return an "inconclusive" verdict with an explanation indicating that no relevant sources were found

### Requirement 5: Verification Scoring and Verdict

**User Story:** As a user, I want each claim to receive a clear verified or debunked verdict, so that I can quickly assess the trustworthiness of posts in my feed.

#### Acceptance Criteria

1. WHEN the Pipeline completes verification of a Claim, THE Pipeline SHALL produce a Verification_Result containing a verdict of "verified", "debunked", or "inconclusive"
2. WHEN the Pipeline completes verification of a Claim, THE Pipeline SHALL include a confidence score as a decimal number between 0.00 and 1.00 inclusive (2 decimal places); a score of 0.70 or above with supporting evidence SHALL map to "verified", a score of 0.70 or above with refuting evidence SHALL map to "debunked", and a score below 0.70 SHALL map to "inconclusive"
3. WHEN the Pipeline completes verification of a Claim with a verdict of "verified" or "debunked", THE Pipeline SHALL include at least one Source_URL in the Verification_Result
4. IF the Linkup_API returns fewer than 2 relevant results or no result content directly addresses the Claim's specific assertion, THEN THE Pipeline SHALL return an "inconclusive" verdict with an explanation of at least 50 characters describing why evidence was insufficient
5. IF the verdict is "inconclusive" and no Source_URL is available, THEN THE Pipeline SHALL omit the Source_URL field rather than returning an empty or placeholder URL

### Requirement 6: Badge Injection

**User Story:** As a user, I want a visible badge injected onto posts with verified or debunked claims, so that I can see fact-check results directly in my feed.

#### Acceptance Criteria

1. WHEN a Verification_Result with verdict "verified" is received, THE Extension SHALL inject a "Verified ✅" Badge immediately below or adjacent to the corresponding Post's text content area
2. WHEN a Verification_Result with verdict "debunked" is received, THE Extension SHALL inject a "Debunked ❌" Badge immediately below or adjacent to the corresponding Post's text content area
3. WHEN a Verification_Result with status "inconclusive" is received, THE Extension SHALL inject an "Inconclusive ⚠️" Badge immediately below or adjacent to the corresponding Post's text content area
4. THE Badge SHALL have a minimum font size of 12px, a minimum tap target of 24x24 pixels, and SHALL NOT overlap or obscure any part of the original Post content or interactive elements
5. WHILE a Claim is being verified, THE Extension SHALL display a loading indicator adjacent to the Post until a Verification_Result is received or a timeout occurs
6. WHEN a Post contains multiple Claims, THE Extension SHALL inject one Badge per Claim, each displaying its own verdict and associated Verification_Result
7. IF the Extension fails to inject a Badge due to a DOM change or Post removal, THEN THE Extension SHALL retry injection once within 2 seconds, and if still unsuccessful, SHALL discard the Badge without displaying an error to the user
8. WHEN the Feed re-renders or the Post DOM updates, THE Extension SHALL verify injected Badges remain visible and re-inject any Badges that were removed

### Requirement 7: Cited Output with Source URL

**User Story:** As a user, I want to click the badge to see the source that supports the verdict, so that I can trace any factual claim back to a credible reference.

#### Acceptance Criteria

1. WHEN the user clicks a Badge, THE Extension SHALL display a popup overlay adjacent to the Badge showing all Source_URLs associated with the Verification_Result along with the evidence summary
2. WHEN the user clicks a Source_URL within the popup overlay, THE Extension SHALL open the source in a new browser tab
3. WHEN the user clicks a Badge, THE Extension SHALL display each Source_URL as a clickable hyperlink showing the domain name and page title, alongside an evidence summary of no more than 280 characters describing how the source supports or refutes the Claim
4. THE Verification_Result SHALL always contain at least one Source_URL that uses HTTPS protocol and resolves to a valid web address at the time of verification
5. WHEN the user clicks outside the popup overlay or clicks a close button, THE Extension SHALL dismiss the popup overlay and return the Feed to its normal state
6. IF a Source_URL fails to load when the user clicks it, THEN THE Extension SHALL display the URL as plain text so the user can copy it manually

### Requirement 8: Deep Integration of RocketRide Cloud and Linkup

**User Story:** As a hackathon judge, I want both RocketRide Cloud and Linkup to be meaningfully woven into the core product experience, so that the integration is substantive rather than superficial.

#### Acceptance Criteria

1. THE Pipeline on RocketRide_Cloud SHALL orchestrate the full workflow: receiving Claims from the Extension, calling Linkup_API for research, scoring the Claim, and returning cited Verification_Results
2. THE Linkup_API SHALL be the sole external search source used for Claim verification, with no alternative search engines or hardcoded evidence substituting for Linkup_API results
3. THE RocketRide_Cloud observability features SHALL capture each Pipeline execution with individually labeled steps for at minimum: Claim receipt, Linkup_API query, evidence evaluation, verdict generation, and result delivery
4. IF a Claim contains multiple factual assertions or requires corroboration from the original source page, THEN THE Pipeline SHALL invoke Linkup_API deep research or page-fetch capabilities rather than relying on a single basic search query
5. WHEN a Pipeline execution is viewed in RocketRide_Cloud observability, THE trace SHALL display the Linkup_API request parameters and response summary for each verification step

### Requirement 9: Performance and User Experience

**User Story:** As a user, I want fact-checking to happen quickly in the background without disrupting my browsing experience, so that the extension feels seamless.

#### Acceptance Criteria

1. WHEN a Claim is submitted for verification, THE Pipeline SHALL return a Verification_Result within 15 seconds under normal network conditions
2. THE Extension SHALL process Claims asynchronously such that user scrolling and interaction with the Feed experiences no additional input latency greater than 100 milliseconds
3. IF the Pipeline fails to respond within 30 seconds, THEN THE Extension SHALL display a timeout indicator on the corresponding Post and provide a retry control that the user may activate up to 2 additional times before displaying a permanent failure indicator
4. WHILE monitoring the Feed, THE Extension SHALL consume no more than 50 MB of additional browser memory and no more than 5% of CPU usage averaged over any 10-second window
5. WHEN multiple Claims are detected within a short time, THE Extension SHALL queue and process up to 5 Claims concurrently without exceeding the resource limits defined in criterion 4

### Requirement 10: Extension Lifecycle

**User Story:** As a user, I want to enable or disable fact-checking easily, so that I have control over when the extension is active.

#### Acceptance Criteria

1. WHEN the user clicks the Extension icon in the browser toolbar, THE Extension SHALL toggle between active and inactive states and update the icon appearance to reflect the current state
2. WHILE the Extension is inactive, THE Extension SHALL NOT monitor the Feed, SHALL NOT send Claims to the Pipeline, and SHALL NOT inject any new Badges
3. WHEN the Extension transitions from inactive to active, THE Extension SHALL begin monitoring all Post elements currently rendered in the visible viewport within 1 second of activation
4. WHEN the Extension is installed for the first time, THE Extension SHALL default to the inactive state until the user explicitly activates it
5. THE Extension SHALL persist its active/inactive state across browser sessions using local storage so that the state is restored on browser restart
