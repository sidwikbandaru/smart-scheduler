# SmartScheduler — AI Calendar and Communication Assistant

An intelligent multi-agent calendar and communication concierge designed to resolve scheduling conflicts, draft professional emails, and protect workspace boundaries with custom security rules. Built with Google ADK 2.0, FastAPI, and FastMCP.

## Prerequisites

- **Python:** 3.11 – 3.13
- **uv:** Modern Python package manager
- **Gemini API Key:** Obtain from [Google AI Studio](https://aistudio.google.com/apikey)

## Quick Start

```bash
# Clone the repository
git clone <repo-url>
cd smart-scheduler

# Configure environment variables
cp .env.example .env   # (Add your GOOGLE_API_KEY)

# Install dependencies
make install

# Start the interactive testing playground
make playground
```
This launches the local playground UI, accessible at http://localhost:18081.

## Architecture

```mermaid
graph TD
    START[User Input] --> SecCheck[Security Checkpoint Node]
    SecCheck -- SECURITY_EVENT (Blocked/Personal) --> TermNode[Terminal Output Node]
    SecCheck -- VALID --> Orchestrator[Orchestrator LlmAgent]
    Orchestrator --> ResolverTool[AgentTool: Conflict Resolver]
    Orchestrator --> DrafterTool[AgentTool: Email Drafter]
    
    subgraph MCP Server
        ResolverTool --> get_events[get_calendar_events]
        Orchestrator --> get_contacts[get_contacts]
        Orchestrator --> create_event[create_calendar_event]
    end

    Orchestrator --> HITL[Human Approval Check Node]
    HITL -- RequestInput (Needs Approval) --> Human[Human Approval Pause]
    Human -- Resume --> HITL
    HITL --> TermNode
```

## How to Run

- **`make playground`** — Runs the local interactive web UI at http://localhost:18081.
- **`make run`** — Runs the agent as a local FastAPI web server at http://localhost:8080.
- **`make install`** — Installs project dependencies using `uv sync`.
- **`make test`** — Runs local unit tests.

## Sample Test Cases

### Test Case 1: Conflict Detection
* **Input:** `Schedule a meeting with manager to review the product launch on June 30 from 10:00 AM to 11:00 AM.`
* **Expected:** The agent queries the calendar, identifies an overlap with the existing *"Sync with Manager"* event, marks status as `conflict`, and skips email drafting.
* **Check:** The UI displays `Scheduling Conflict` and lists 2 suggested alternative time slots.

### Test Case 2: Standard Booking & Email Drafting
* **Input:** `Schedule a meeting with manager to discuss project roadmaps on June 30 from 11:30 AM to 12:30 PM.`
* **Expected:** The agent checks for conflicts (none found), drafts an email invitation, and confirms the schedule.
* **Check:** The UI displays `Meeting successfully scheduled!` and renders the drafted email body and subject.

### Test Case 3: Domain-Specific Security Guard
* **Input:** `Can you schedule a party with Alex at 3 PM today?`
* **Expected:** The security node detects the keyword `party` and blocks the request as a personal activity during business hours.
* **Check:** The UI displays `Security Blocked: Personal event scheduling during work hours is restricted.` and doesn't reach the orchestrator.

## Troubleshooting

1. **`429 Quota Exhausted` or `404 Not Found`:** Ensure your Gemini API Key is set correctly in `.env` and that you are using a live model (e.g. `gemini-2.5-flash`).
2. **`No agents found` / `Extra arguments` on Windows:** Run the playground command directly as `uv run adk web app --host 127.0.0.1 --port 18081` instead of `make playground` to avoid wildcard expansion bugs.
3. **Changes in code are not appearing:** On Windows, hot-reload is disabled. You must stop the background server using the command in the FAQ/guide and restart it.

## Assets

### Cover Page Banner
![Cover Page Banner](assets/cover_page_banner.png)

### Workflow Diagram
![Workflow Diagram](assets/architecture_diagram.png)

## Demo Script

The narration script for presenting this agent is available at [DEMO_SCRIPT.txt](DEMO_SCRIPT.txt).

## Push to GitHub

1. Create a new repo at https://github.com/new
   - Name: smart-scheduler
   - Visibility: Public or Private
   - Do NOT initialize with README (you already have one)

2. In your terminal, navigate into your project folder:
   cd smart-scheduler
   git init
   git add .
   git commit -m "Initial commit: smart-scheduler ADK agent"
   git branch -M main
   git remote add origin https://github.com/<your-username>/smart-scheduler.git
   git push -u origin main

3. Verify .gitignore includes:
   .env          ← your API key — must NEVER be pushed
   .venv/
   __pycache__/
   *.pyc
   .adk/

⚠ NEVER push .env to GitHub. Your API key will be exposed publicly.
