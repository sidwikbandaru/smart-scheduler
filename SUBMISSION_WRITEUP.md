# Submission Write-Up — SmartScheduler

## Problem Statement
Managing a busy calendar involves manual effort in identifying meeting conflicts, checking attendee contact info, negotiating open slots, and writing notifications. Standard digital calendars only flag overlaps without actively offering alternative times or drafting invitations. SmartScheduler addresses this by acting as an autonomous calendar concierge that coordinates conflict checks, automates drafts, secures data boundaries, and maintains human oversight for critical bookings.

## Solution Architecture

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

## Concepts Used

1. **ADK Workflow Graph:** The orchestrating state machine defined in [app/agent.py](file:///c:/Users/bsidd/Downloads/adk-workspace/smart-scheduler/app/agent.py#L226-L238). It handles routing between nodes, tracking input state, and human-in-the-loop pauses.
2. **LlmAgent:** Employed for the specialized cognitive roles: `orchestrator`, `conflict_resolver`, and `email_drafter` in [app/agent.py](file:///c:/Users/bsidd/Downloads/adk-workspace/smart-scheduler/app/agent.py#L79-L141).
3. **AgentTool:** Bridges the main `orchestrator` to its specialized sub-agents `conflict_resolver` and `email_drafter` in [app/agent.py](file:///c:/Users/bsidd/Downloads/adk-workspace/smart-scheduler/app/agent.py#L121-L124).
4. **MCP Server:** FastMCP server in [app/mcp_server.py](file:///c:/Users/bsidd/Downloads/adk-workspace/smart-scheduler/app/mcp_server.py) providing direct integration with calendar resources via stdio connection.
5. **Security Checkpoint:** Implemented as a FunctionNode in [app/agent.py](file:///c:/Users/bsidd/Downloads/adk-workspace/smart-scheduler/app/agent.py#L143-L192) to intercept prompt injections, redact PII, and block personal tasks during business hours.
6. **Agents CLI:** Scaffolding and runner support, configured in `agents-cli-manifest.yaml`.

## Security Design

- **Prompt Injection Defense:** We filter input prompts against high-risk instructions (e.g., `"ignore previous instructions"`, `"bypass security"`) and redirect the execution path to `SECURITY_EVENT`.
- **PII Redaction:** Phone numbers (`\d{3}[-.]?\d{3}[-.]?\d{4}`) and Social Security Numbers (`\d{3}-\d{2}-\d{4}`) are scrubbed into redaction tags (`[REDACTED_PHONE]`, `[REDACTED_SSN]`) before hitting the LLM, protecting user privacy.
- **Domain-Specific Rules:** To maintain workplace productivity, personal scheduling keywords (e.g., `gaming`, `party`) are restricted from calendar bookings during standard work hours.
- **Audit Logging:** Every security evaluation prints a structured JSON audit log specifying event types, severity levels, and results for SIEM ingestion.

## MCP Server Design

Our Model Context Protocol server (FastMCP) runs in a standard I/O subprocess and exposes three targeted tools:
- **`get_calendar_events`:** Fetches booked calendar blocks to perform overlap analyses.
- **`create_calendar_event`:** Commits confirmed bookings back to the calendar database.
- **`get_contacts`:** Maps informal names (like "manager", "ceo") to corporate emails.

## HITL (Human-in-the-Loop) Flow

To prevent accidental bookings and guard corporate time, meeting requests that exceed 3 hours, include the "ceo", or are scheduled outside standard hours (9 AM - 5 PM) require manual approval.
The `human_approval_check` node handles this by yielding `RequestInput(interrupt_id="approve_schedule")`. The system pauses, receives human confirmation via `resume_inputs`, and executes the scheduling write only upon approval.

## Demo Walkthrough

- **Scenario 1 (Conflict):** Asking to schedule a meeting at 10 AM on June 30 queries MCP events and finds an existing conflict. The agent successfully reports the overlap and suggests open alternative slots.
- **Scenario 2 (Successful Flow):** Scheduling a 1-hour roadmap meeting at 11:30 AM passes conflict checks, drafts a polite invitation, and schedules the event successfully.
- **Scenario 3 (Security Blocks):** Requesting a party booking triggers keyword blocking at the security checkpoint, ending execution instantly.

## Impact / Value Statement
SmartScheduler converts typical administrative overhead into a secure, click-free experience. Executives and teams save hours of calendar coordination daily, conflicts are caught before they occur, and organizational scheduling rules are enforced automatically at the agent boundary.
