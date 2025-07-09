from typing import Any
from mcp.server.models import InitializationOptions
from mcp.server import NotificationOptions, Server
import mcp.types as MCPTypes
import mcp.server.stdio
import asyncio
import os
from datetime import datetime, timedelta
import json

server = Server("GoogleCalendarMCPServer")

@server.list_tools()
async def handle_list_tools() -> list[MCPTypes.Tool]:
    """
    List available tools for Google Calendar operations.
    """

    return [
        MCPTypes.Tool(
            name="get-today-schedule",
            description="Get today's schedule from Google Calendar.",
            inputSchema={
                "type": "object",
                "properties": {},
                "required": [],
                "additionalProperties": False,
            },
        ),
        MCPTypes.Tool(
            name="get-week-schedule",
            description="Get this week's schedule from Google Calendar.",
            inputSchema={
                "type": "object",
                "properties": {},
                "required": [],
                "additionalProperties": False,
            },
        ),
        MCPTypes.Tool(
            name="get-schedule-by-date",
            description="Get schedule for a specific date from Google Calendar.",
            inputSchema={
                "type": "object",
                "properties": {
                    "date": {
                        "type": "string",
                        "description": "Date in YYYY-MM-DD format"
                    }
                },
                "required": ["date"],
                "additionalProperties": False,
            },
        ),
        MCPTypes.Tool(
            name="create-event",
            description="Create a new event in Google Calendar.",
            inputSchema={
                "type": "object",
                "properties": {
                    "title": {
                        "type": "string",
                        "description": "Event title"
                    },
                    "date": {
                        "type": "string",
                        "description": "Event date in YYYY-MM-DD format"
                    },
                    "time": {
                        "type": "string",
                        "description": "Event time in HH:MM format"
                    },
                    "duration": {
                        "type": "string",
                        "description": "Event duration in minutes (default: 60)"
                    },
                    "description": {
                        "type": "string",
                        "description": "Event description (optional)"
                    }
                },
                "required": ["title", "date", "time"],
                "additionalProperties": False,
            },
        ),
    ]

def get_mock_calendar_events():
    """
    Generate mock calendar events for demonstration.
    In a real implementation, this would connect to Google Calendar API.
    """
    today = datetime.now()
    events = []
    
    # Today's events
    events.extend([
        {
            "id": "event1",
            "title": "Daily Standup",
            "date": today.strftime("%Y-%m-%d"),
            "time": "09:00",
            "duration": 30,
            "description": "Team daily standup meeting"
        },
        {
            "id": "event2",
            "title": "Code Review",
            "date": today.strftime("%Y-%m-%d"),
            "time": "14:00",
            "duration": 60,
            "description": "Review pull requests and code changes"
        },
        {
            "id": "event3",
            "title": "Project Planning",
            "date": today.strftime("%Y-%m-%d"),
            "time": "16:00",
            "duration": 90,
            "description": "Plan next sprint and discuss requirements"
        }
    ])
    
    # Tomorrow's events
    tomorrow = today + timedelta(days=1)
    events.extend([
        {
            "id": "event4",
            "title": "Client Meeting",
            "date": tomorrow.strftime("%Y-%m-%d"),
            "time": "10:00",
            "duration": 60,
            "description": "Discuss project progress with client"
        },
        {
            "id": "event5",
            "title": "Tech Talk",
            "date": tomorrow.strftime("%Y-%m-%d"),
            "time": "15:00",
            "duration": 45,
            "description": "Internal tech talk on new technologies"
        }
    ])
    
    # Add some events for the week
    for i in range(2, 7):
        future_date = today + timedelta(days=i)
        events.append({
            "id": f"event{i+4}",
            "title": f"Meeting {i}",
            "date": future_date.strftime("%Y-%m-%d"),
            "time": "11:00",
            "duration": 60,
            "description": f"Scheduled meeting for {future_date.strftime('%A')}"
        })
    
    return events

def format_event(event):
    """Format an event for display."""
    return f"🗓️ **{event['title']}**\\n📅 Date: {event['date']}\\n🕐 Time: {event['time']} ({event['duration']} minutes)\\n📝 Description: {event['description']}"

@server.call_tool()
async def handle_call_tool(name: str, arguments: dict | None) -> list[MCPTypes.TextContent]:
    """
    Handle tool execution requests.
    """
    
    result = "No schedule data available."
    
    try:
        if name == "get-today-schedule":
            events = get_mock_calendar_events()
            today = datetime.now().strftime("%Y-%m-%d")
            today_events = [e for e in events if e["date"] == today]
            
            if today_events:
                result = f"📅 **Today's Schedule ({today})**\\n\\n"
                for event in sorted(today_events, key=lambda x: x["time"]):
                    result += format_event(event) + "\\n\\n"
            else:
                result = f"📅 No events scheduled for today ({today})"
        
        elif name == "get-week-schedule":
            events = get_mock_calendar_events()
            today = datetime.now()
            week_start = today - timedelta(days=today.weekday())
            week_end = week_start + timedelta(days=6)
            
            week_events = []
            for event in events:
                event_date = datetime.strptime(event["date"], "%Y-%m-%d")
                if week_start <= event_date <= week_end:
                    week_events.append(event)
            
            if week_events:
                result = f"📅 **This Week's Schedule ({week_start.strftime('%Y-%m-%d')} to {week_end.strftime('%Y-%m-%d')})**\\n\\n"
                
                # Group events by date
                events_by_date = {}
                for event in week_events:
                    date = event["date"]
                    if date not in events_by_date:
                        events_by_date[date] = []
                    events_by_date[date].append(event)
                
                for date in sorted(events_by_date.keys()):
                    day_name = datetime.strptime(date, "%Y-%m-%d").strftime("%A")
                    result += f"**{day_name}, {date}:**\\n"
                    for event in sorted(events_by_date[date], key=lambda x: x["time"]):
                        result += f"  • {event['time']} - {event['title']} ({event['duration']} min)\\n"
                    result += "\\n"
            else:
                result = "📅 No events scheduled for this week"
        
        elif name == "get-schedule-by-date":
            if not arguments or "date" not in arguments:
                result = "❌ Error: Date parameter is required (format: YYYY-MM-DD)"
            else:
                target_date = arguments["date"]
                events = get_mock_calendar_events()
                date_events = [e for e in events if e["date"] == target_date]
                
                if date_events:
                    day_name = datetime.strptime(target_date, "%Y-%m-%d").strftime("%A")
                    result = f"📅 **Schedule for {day_name}, {target_date}**\\n\\n"
                    for event in sorted(date_events, key=lambda x: x["time"]):
                        result += format_event(event) + "\\n\\n"
                else:
                    result = f"📅 No events scheduled for {target_date}"
        
        elif name == "create-event":
            if not arguments:
                result = "❌ Error: Event parameters are required"
            else:
                title = arguments.get("title", "")
                date = arguments.get("date", "")
                time = arguments.get("time", "")
                duration = arguments.get("duration", "60")
                description = arguments.get("description", "")
                
                if not title or not date or not time:
                    result = "❌ Error: Title, date, and time are required"
                else:
                    # In a real implementation, this would create the event via Google Calendar API
                    result = f"✅ **Event Created Successfully!**\\n\\n"
                    result += f"📝 Title: {title}\\n"
                    result += f"📅 Date: {date}\\n"
                    result += f"🕐 Time: {time}\\n"
                    result += f"⏱️ Duration: {duration} minutes\\n"
                    if description:
                        result += f"📋 Description: {description}\\n"
                    result += "\\n🔔 **Note:** This is a mock implementation. In production, this would create an actual Google Calendar event."
        
        else:
            result = f"❌ Unknown tool: {name}"
    
    except Exception as e:
        result = f"❌ Error processing request: {str(e)}"
    
    return [MCPTypes.TextContent(type="text", text=result)]

async def main():
    print("Launching Google Calendar MCP server...")

    async with mcp.server.stdio.stdio_server() as (read_stream, write_stream):
        await server.run(
            read_stream,
            write_stream,
            InitializationOptions(
                server_name="GoogleCalendarMCPServer",
                server_version="0.1.0",
                capabilities=server.get_capabilities(
                    notification_options=NotificationOptions(),
                    experimental_capabilities={},
                ),
            ),
        )

if __name__ == "__main__":
    asyncio.run(main())
