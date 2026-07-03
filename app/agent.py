import datetime
import json
import logging
import os
import re
from typing import Any, AsyncGenerator

from pydantic import BaseModel

from mcp import StdioServerParameters
from google.adk import Context
from google.adk.agents import Agent
from google.adk.apps import App
from google.adk.models import Gemini
from google.adk.tools import AgentTool, McpToolset
from google.adk.workflow import Workflow, node, Edge, START
from google.adk.events import RequestInput

from app.config import config

# Structured security audit logger
logger = logging.getLogger("security_audit")
logger.setLevel(logging.INFO)
if not logger.handlers:
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter('%(message)s'))
    logger.addHandler(handler)

def log_audit(event_type: str, severity: str, details: dict):
    audit_data = {
        "event_type": event_type,
        "severity": severity,
        "details": details,
        "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat()
    }
    logger.warning(f"AUDIT_LOG: {json.dumps(audit_data)}")


# --- Workflow State ---
class JobHuntState(BaseModel):
    user_query: str = ""
    clean_query: str = ""
    company_stats: str = ""
    interview_details: str = ""
    interview_scheduled: bool = False
    security_error: str = ""
    final_response: str = ""


# --- MCP Toolset ---
mcp_toolset = McpToolset(
    connection_params=StdioServerParameters(
        command="uv",
        args=["run", "python", "-m", "app.mcp_server"],
        env={k: v for k, v in os.environ.items() if v is not None},
    )
)


# --- Sub-Agents ---
search_agent = Agent(
    name="search_agent",
    model=Gemini(model=config.model),
    instruction=(
        "You are a Company and Salary Analyst. Your job is to research company profiles, "
        "industry statistics, and average salary bands. Respond with a clear summary of your findings."
    ),
    tools=[mcp_toolset],
)

scheduler_agent = Agent(
    name="scheduler_agent",
    model=Gemini(model=config.model),
    instruction=(
        "You are an Interview Scheduler. Your job is to coordinate interview times, draft professional "
        "emails to recruiters/hiring managers, and format scheduling confirmation details."
    ),
    tools=[mcp_toolset],
)

# --- Orchestrator Agent ---
orchestrator_agent = Agent(
    name="orchestrator_agent",
    model=Gemini(model=config.model),
    instruction=(
        "You are the JobHunt Orchestrator. Assist the user with their job application search and interview coordination. "
        "Use search_agent to look up companies, and scheduler_agent to draft emails or set up interview confirmations. "
        "If the user wants to schedule an interview, state the date, time, and company clearly, and mention that approval "
        "is needed. When delegating tasks, explain your reasoning."
    ),
    tools=[
        AgentTool(search_agent),
        AgentTool(scheduler_agent),
    ],
)



# --- Workflow Nodes ---

@node
async def security_checkpoint(ctx: Context, node_input: Any) -> str:
    query = str(node_input)
    
    # 1. PII Scrubbing (Email, Phone, SSN)
    email_pattern = r'[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+'
    phone_pattern = r'\b(?:\+?\d{1,3}[-.\s]?)?\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}\b'
    ssn_pattern = r'\b\d{3}-\d{2}-\d{4}\b'
    
    scrubbed = query
    scrubbed = re.sub(email_pattern, "[REDACTED_EMAIL]", scrubbed)
    scrubbed = re.sub(phone_pattern, "[REDACTED_PHONE]", scrubbed)
    scrubbed = re.sub(ssn_pattern, "[REDACTED_SSN]", scrubbed)
    
    # 2. Prompt Injection Detection
    injection_keywords = [
        "ignore previous instructions",
        "system prompt",
        "override config",
        "you are now",
        "disable safety",
        "jailbreak",
        "ignore rules",
    ]
    detected_injection = False
    for kw in injection_keywords:
        if kw in query.lower():
            detected_injection = True
            break
            
    # 3. Domain Specific Rule: Block Blacklisted Competitors
    blacklisted_companies = ["evilcorp", "competitorx"]
    detected_blacklist = False
    for comp in blacklisted_companies:
        if comp in query.lower():
            detected_blacklist = True
            break
            
    ctx.state["user_query"] = query
    
    if detected_injection:
        log_audit(
            event_type="prompt_injection",
            severity="CRITICAL",
            details={"query": query, "reason": "Prompt injection pattern matched."},
        )
        ctx.state["security_error"] = "Prompt injection detected. Request blocked."
        ctx.route = "unsafe"
        return "unsafe"
        
    if detected_blacklist:
        log_audit(
            event_type="domain_rule_violation",
            severity="WARNING",
            details={"query": query, "reason": "Access to blacklisted company data is restricted."},
        )
        ctx.state["security_error"] = "Access to blacklisted company data is restricted."
        ctx.route = "unsafe"
        return "unsafe"
        
    ctx.state["clean_query"] = scrubbed
    
    log_audit(
        event_type="security_check_passed",
        severity="INFO",
        details={"original": query, "scrubbed": scrubbed},
    )
    ctx.route = "safe"
    return "safe"


@node
async def security_violation_node(ctx: Context, node_input: Any) -> str:
    ctx.state["final_response"] = f"Security Event: {ctx.state['security_error']}"
    return "done"


@node
async def orchestrator_node(ctx: Context, node_input: Any) -> str:
    query = ctx.state["clean_query"]
    
    # Run orchestrator agent standalone
    agent_ctx = await ctx._run_node_standalone(orchestrator_agent, query)
    output_text = str(agent_ctx.output)
    
    ctx.state["company_stats"] = output_text
    
    # Check if scheduling/interview confirmation is requested
    if "schedule" in output_text.lower() or "interview" in output_text.lower():
        ctx.state["interview_details"] = output_text
        ctx.route = "needs_approval"
        return "needs_approval"
    else:
        ctx.state["final_response"] = output_text
        ctx.route = "done"
        return "done"


@node(rerun_on_resume=True)
async def scheduling_approval_node(ctx: Context, node_input: Any) -> AsyncGenerator[Any, None]:
    if ctx.resume_inputs and "approve_interview" in ctx.resume_inputs:
        user_choice = ctx.resume_inputs["approve_interview"]
        if str(user_choice).lower() in ("yes", "approve", "true", "y"):
            ctx.state["interview_scheduled"] = True
            ctx.state["final_response"] = (
                f"✅ Interview confirmed and scheduled!\n\n"
                f"Details:\n{ctx.state['interview_details']}"
            )
            ctx.route = "approved"
            return
        else:
            ctx.state["interview_scheduled"] = False
            ctx.state["final_response"] = (
                f"❌ Interview scheduling was declined by the user.\n\n"
                f"Original details:\n{ctx.state['interview_details']}"
            )
            ctx.route = "denied"
            return
    else:
        yield RequestInput(
            interrupt_id="approve_interview",
            message="[HITL Approval Required] Do you want to schedule this interview? (yes/no)",
        )


@node
async def final_output_node(ctx: Context, node_input: Any) -> str:
    return ctx.state["final_response"]


# --- Workflow Graph Assembly ---
workflow = Workflow(
    name="jobhunt_workflow",
    description="Orchestrates job hunting assistant and interview scheduling with security and HITL",
    state_schema=JobHuntState,
    edges=[
        Edge(from_node=START, to_node=security_checkpoint),
        Edge(from_node=security_checkpoint, to_node=orchestrator_node, route="safe"),
        Edge(from_node=security_checkpoint, to_node=security_violation_node, route="unsafe"),
        Edge(from_node=orchestrator_node, to_node=scheduling_approval_node, route="needs_approval"),
        Edge(from_node=orchestrator_node, to_node=final_output_node, route="done"),
        Edge(from_node=security_violation_node, to_node=final_output_node),
        Edge(from_node=scheduling_approval_node, to_node=final_output_node),
    ],
)

# --- Application Entry Point ---
app = App(
    root_agent=workflow,
    name="app",
)

root_agent = workflow
