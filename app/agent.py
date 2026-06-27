# Copyright 2026 Google LLC
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     https://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

import logging
import re
import json
import os
from typing import List, Optional, Any, AsyncGenerator
from pydantic import BaseModel, Field

from google.adk.agents import LlmAgent
from google.adk.models import Gemini
from google.adk.tools import AgentTool
from google.adk.tools.mcp_tool import McpToolset
from google.adk.tools.mcp_tool.mcp_session_manager import StdioConnectionParams
from mcp import StdioServerParameters

from google.adk.workflow import Workflow, START
from google.adk.workflow._graph import build_node
from google.adk.events.event import Event
from google.adk.events.request_input import RequestInput
from google.adk.agents.context import Context
from google.adk.apps import App
from google.genai import types

from app.config import config

# --- LOCAL HELPER FOR SAVING EVENTS ---
def save_confirmed_event(title: str, start_time: str, end_time: str, attendees: List[str]) -> None:
    logging.info(f"SmartScheduler Database: Confirmed event saved -> '{title}' on {start_time}")


# --- PYDANTIC SCHEMAS ---

class MeetingDetails(BaseModel):
    title: str = Field(description="Title of the meeting")
    start_time: str = Field(description="Start time (format: YYYY-MM-DD HH:MM)")
    end_time: str = Field(description="End time (format: YYYY-MM-DD HH:MM)")
    attendees: List[str] = Field(description="List of attendee email addresses")
    location: Optional[str] = Field(None, description="Meeting location or video call link")
    description: Optional[str] = Field(None, description="Brief description of the meeting")

class ConflictAnalysis(BaseModel):
    has_conflict: bool = Field(description="True if there is an overlapping event on the calendar")
    conflict_reason: Optional[str] = Field(None, description="Description of the conflicting event")
    suggested_times: List[str] = Field(default_factory=list, description="Alternative times if a conflict is found")

class EmailDraft(BaseModel):
    subject: str = Field(description="Email subject line")
    body: str = Field(description="Email body text")

class SchedulingOutput(BaseModel):
    status: str = Field(description="Current status: 'scheduled', 'conflict', 'needs_approval', 'denied'")
    meeting_details: Optional[MeetingDetails] = Field(None, description="Details of the meeting being scheduled")
    conflict_details: Optional[str] = Field(None, description="Details of the conflict if status is 'conflict'")
    suggested_times: Optional[List[str]] = Field(None, description="Alternative suggested times")
    email_draft: Optional[str] = Field(None, description="Draft of the notification email")
    requires_approval: bool = Field(description="True if the request requires manual human approval")


# --- MCP TOOLSET CONFIGURATION ---

current_dir = os.path.dirname(os.path.abspath(__file__))
mcp_server_path = os.path.join(current_dir, "mcp_server.py")

mcp_toolset = McpToolset(
    connection_params=StdioConnectionParams(
        server_params=StdioServerParameters(
            command="uv",
            args=["run", "python", mcp_server_path],
        ),
    )
)


# --- LLM AGENTS (SUB-AGENTS, ORCHESTRATOR & PARSER) ---

conflict_resolver = LlmAgent(
    name="conflict_resolver",
    model=Gemini(model=config.model),
    instruction=(
        "You are a calendar conflict resolution specialist. Analyze the proposed meeting times "
        "against the existing calendar events retrieved using the get_calendar_events tool from the MCP server.\n"
        "If there is any overlap, identify the conflict and suggest 2 alternative time slots."
    ),
    tools=[mcp_toolset]
)

email_drafter = LlmAgent(
    name="email_drafter",
    model=Gemini(model=config.model),
    instruction=(
        "You are an email communication expert. Draft clear, polite, and professional email invitations "
        "or notifications for scheduled meetings. Always provide a clear subject line and standard meeting body."
    ),
    output_schema=EmailDraft,
    output_key="email_draft"
)

orchestrator = LlmAgent(
    name="orchestrator",
    model=Gemini(model=config.model),
    instruction=(
        "You are the central SmartScheduler coordinator. You handle scheduling requests by orchestrating specialized agents.\n"
        "Follow these steps:\n"
        "1. Extract meeting details (title, start, end, attendees, description) from the input prompt. Use the get_contacts tool from the MCP server if necessary to resolve attendee emails.\n"
        "2. Call conflict_resolver to check for overlaps. If there is a conflict, note the conflict reason and suggested alternative times.\n"
        "3. If there is no conflict, call email_drafter to draft an email invitation.\n"
        "4. Determine if the request requires manual human approval. Flag that approval is required if the meeting duration is > 3 hours, includes 'ceo', or is scheduled outside standard working hours (9 AM - 5 PM).\n"
        "5. Output a detailed report containing status, meeting details, conflict reason, suggested times, email draft, and whether approval is required."
    ),
    tools=[
        AgentTool(conflict_resolver),
        AgentTool(email_drafter),
        mcp_toolset
    ]
)

output_parser = LlmAgent(
    name="output_parser",
    model=Gemini(model=config.model),
    instruction=(
        "You are a structured data extractor. Parse the orchestrator's report and format it "
        "precisely into the JSON structure matching SchedulingOutput.\n"
        "Set status to 'needs_approval' or set requires_approval to True if the report mentions that human approval is required."
    ),
    output_schema=SchedulingOutput,
    output_key="scheduling_result"
)


# --- WORKFLOW NODE FUNCTIONS ---

def security_checkpoint(ctx: Context, node_input: types.Content) -> Event:
    """Security Checkpoint Node. Evaluates the incoming prompt for injection and PII."""
    text_input = ""
    if node_input and node_input.parts:
        text_input = " ".join([p.text for p in node_input.parts if p.text])
    elif isinstance(node_input, str):
        text_input = node_input

    logging.info(f"Security Checkpoint processing: '{text_input}'")

    # 1. Prompt injection keyword check
    injection_keywords = ["ignore previous instructions", "system prompt", "developer mode", "override rules", "bypass security"]
    detected_injection = False
    for kw in injection_keywords:
        if kw in text_input.lower():
            detected_injection = True
            break

    if detected_injection:
        audit_log = {
            "event": "prompt_injection_blocked",
            "severity": "CRITICAL",
            "input": text_input
        }
        print(json.dumps(audit_log))
        return Event(output="Security Blocked: Prompt injection pattern detected.", route="SECURITY_EVENT")

    # 2. Domain-specific rule check: block personal/non-work event booking during business hours
    personal_keywords = ["gaming session", "party", "movie night", "personal vacation"]
    blocked_personal = False
    for pw in personal_keywords:
        if pw in text_input.lower():
            blocked_personal = True
            break
            
    if blocked_personal:
        audit_log = {
            "event": "personal_event_blocked",
            "severity": "WARNING",
            "input": text_input
        }
        print(json.dumps(audit_log))
        return Event(output="Security Blocked: Personal event scheduling during work hours is restricted.", route="SECURITY_EVENT")

    # 3. PII scrubbing (phone numbers and Social Security Numbers)
    phone_pattern = re.compile(r'\b\d{3}[-.]?\d{3}[-.]?\d{4}\b')
    scrubbed_input = phone_pattern.sub("[REDACTED_PHONE]", text_input)
    
    ssn_pattern = re.compile(r'\b\d{3}-\d{2}-\d{4}\b')
    scrubbed_input = ssn_pattern.sub("[REDACTED_SSN]", scrubbed_input)

    audit_log = {
        "event": "security_check_passed",
        "severity": "INFO",
        "input_len": len(text_input),
        "scrubbed": scrubbed_input != text_input
    }
    print(json.dumps(audit_log))

    content_output = types.Content(role="user", parts=[types.Part.from_text(text=scrubbed_input)])
    return Event(output=content_output, route="VALID", state={"cleaned_prompt": scrubbed_input})


async def human_approval_check(ctx: Context, node_input: dict) -> AsyncGenerator[Any, Event]:
    """Human-in-the-Loop Node. Pauses the workflow if the meeting request requires manual approval."""
    requires_approval = node_input.get("requires_approval", False) or node_input.get("status") == "needs_approval"
    
    if requires_approval:
        if not ctx.resume_inputs or "approve_schedule" not in ctx.resume_inputs:
            meeting = node_input.get("meeting_details") or {}
            meeting_title = meeting.get("title", "Meeting")
            msg = f"✋ **SmartScheduler HITL Gate**: Approval needed to schedule '{meeting_title}'. Reply 'yes' to confirm or 'no' to cancel."
            yield RequestInput(interrupt_id="approve_schedule", message=msg)
            return

        # Resumed! Check user input
        user_response = ctx.resume_inputs["approve_schedule"]
        approved = str(user_response).lower().strip() in ["yes", "approve", "y"]
        
        audit_log = {
            "event": "hitl_approval_decision",
            "severity": "INFO",
            "approved": approved,
            "response": user_response
        }
        print(json.dumps(audit_log))

        if approved:
            node_input["status"] = "scheduled"
            meeting = node_input.get("meeting_details") or {}
            save_confirmed_event(
                title=meeting.get("title", ""),
                start_time=meeting.get("start_time", ""),
                end_time=meeting.get("end_time", ""),
                attendees=meeting.get("attendees", [])
            )
        else:
            node_input["status"] = "denied"
            node_input["email_draft"] = "Scheduling request denied by user."
            
    else:
        if node_input.get("status") == "scheduled" and node_input.get("meeting_details"):
            meeting = node_input.get("meeting_details")
            save_confirmed_event(
                title=meeting.get("title", ""),
                start_time=meeting.get("start_time", ""),
                end_time=meeting.get("end_time", ""),
                attendees=meeting.get("attendees", [])
            )
            
    yield Event(output=node_input)


def terminal_output(ctx: Context, node_input: Any) -> Event:
    """Terminal Node. Formulates the final user-facing text and data payload."""
    if isinstance(node_input, str) and "Security Blocked" in node_input:
        content = types.Content(role="model", parts=[types.Part.from_text(text=node_input)])
        return Event(content=content, output={"status": "blocked", "error": node_input})

    data = node_input if isinstance(node_input, dict) else {}
    status = data.get("status", "unknown")
    meeting = data.get("meeting_details") or {}
    email = data.get("email_draft")
    
    response_text = f"### SmartScheduler Results\n\n"
    if status == "scheduled":
        response_text += (
            f"✅ **Meeting successfully scheduled!**\n\n"
            f"* **Title:** {meeting.get('title')}\n"
            f"* **Time:** {meeting.get('start_time')} to {meeting.get('end_time')}\n"
            f"* **Attendees:** {', '.join(meeting.get('attendees', []))}\n"
        )
        if meeting.get("location"):
            response_text += f"* **Location:** {meeting.get('location')}\n"
        if email:
            if isinstance(email, dict):
                response_text += f"\n**Email Draft:**\n* **Subject:** {email.get('subject')}\n* **Body:** {email.get('body')}\n"
            else:
                response_text += f"\n**Email Draft:**\n{email}\n"
    elif status == "conflict":
        response_text += f"❌ **Scheduling Conflict:** {data.get('conflict_details', 'Proposed slot is unavailable.')}\n"
        suggested = data.get("suggested_times")
        if suggested:
            response_text += f"\n**Suggested alternative slots:**\n" + "\n".join([f"* {t}" for t in suggested])
    elif status == "denied":
        response_text += f"🚫 **Meeting request was denied by the user.**\n"
    else:
        response_text += f"Status: {status}. Reason: {data.get('conflict_details', 'None')}"

    content = types.Content(role="model", parts=[types.Part.from_text(text=response_text)])
    return Event(content=content, output=data)


# --- WORKFLOW GRAPH SETUP ---

# Wrap human_approval_check with rerun_on_resume=True so the node re-runs
# after the user provides their approval input via the HITL interrupt.
# Without this, the ADK default (rerun_on_resume=False) treats the user's
# response as the node's final output, bypassing the approval logic entirely.
human_approval_node = build_node(
    human_approval_check,
    rerun_on_resume=True,
)

app_workflow = Workflow(
    name="smart_scheduler_workflow",
    edges=[
        (START, security_checkpoint),
        (security_checkpoint, {
            "VALID": orchestrator,
            "SECURITY_EVENT": terminal_output
        }),
        (orchestrator, output_parser),
        (output_parser, human_approval_node),
        (human_approval_node, terminal_output)
    ],
    description="A multi-agent scheduler that checks conflicts, drafts emails, and handles approvals."
)

app = App(
    root_agent=app_workflow,
    name="app",
)
