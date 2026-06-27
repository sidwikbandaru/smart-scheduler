import json
import sys
from typing import List, Optional
from fastmcp import FastMCP

# Initialize the FastMCP server for SmartScheduler
mcp = FastMCP("SmartScheduler MCP Server")

@mcp.tool
def get_calendar_events(query: str = "") -> str:
    """Check existing calendar events to see schedules and identify conflicts.
    
    Args:
        query: Optional string to filter events by title.
    """
    events = [
        {"title": "Sync with Manager", "start_time": "2026-06-30 10:00", "end_time": "2026-06-30 11:00", "attendees": ["manager@company.com"]},
        {"title": "Product Launch", "start_time": "2026-06-30 14:00", "end_time": "2026-06-30 15:30", "attendees": ["team@company.com"]}
    ]
    if query:
        events = [e for e in events if query.lower() in e["title"].lower()]
    return json.dumps(events)

@mcp.tool
def create_calendar_event(
    title: str,
    start_time: str,
    end_time: str,
    attendees: List[str],
    location: Optional[str] = None,
    description: Optional[str] = None
) -> str:
    """Create a new calendar event.
    
    Args:
        title: Title of the meeting.
        start_time: Start time of the event (format: YYYY-MM-DD HH:MM).
        end_time: End time of the event (format: YYYY-MM-DD HH:MM).
        attendees: List of email addresses of attendees.
        location: Optional location or video link.
        description: Optional description of the meeting.
    """
    event = {
        "title": title,
        "start_time": start_time,
        "end_time": end_time,
        "attendees": attendees,
        "location": location,
        "description": description
    }
    # Log to stderr since stdout is used for stdio JSON-RPC transport!
    sys.stderr.write(f"MCP Server: Scheduling event: {json.dumps(event)}\n")
    sys.stderr.flush()
    return f"Success: Calendar event '{title}' scheduled for {start_time} - {end_time}."

@mcp.tool
def get_contacts(query: str) -> str:
    """Look up a contact email by name.
    
    Args:
        query: Name of the contact to search (e.g. manager, ceo, alex).
    """
    contacts = {
        "manager": "manager@company.com",
        "ceo": "ceo@company.com",
        "hr": "hr@company.com",
        "alex": "alex@company.com"
    }
    name = query.lower().strip()
    return contacts.get(name, f"{name}@company.com")

if __name__ == "__main__":
    mcp.run()
