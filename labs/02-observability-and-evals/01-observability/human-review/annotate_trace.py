"""Record a human review of an agent response as a trace annotation.

Usage: python annotate_trace.py <trace-id> good|bad "<comment>"
"""

import json
import logging
import os
import sys
from datetime import timedelta

from azure.ai.projects import AIProjectClient
from azure.ai.projects.models import ConnectionType
from azure.identity import DefaultAzureCredential
from azure.monitor.opentelemetry import configure_azure_monitor
from azure.monitor.query import LogsQueryClient
from dotenv import load_dotenv
from opentelemetry import context, trace
from opentelemetry._logs import get_logger_provider
from opentelemetry.trace import NonRecordingSpan, SpanContext, TraceFlags

load_dotenv()
# Foundry SDK GenAI tracing is still experimental and off by default.
os.environ["AZURE_EXPERIMENTAL_ENABLE_GENAI_TRACING"] = "true"

if len(sys.argv) != 4 or sys.argv[2] not in ("good", "bad"):
    sys.exit(__doc__)
trace_id, rating, comment = sys.argv[1].strip().lower(), sys.argv[2], sys.argv[3]

endpoint = os.environ.get("FOUNDRY_PROJECT_ENDPOINT")
if not endpoint:
    sys.exit("Missing setting: FOUNDRY_PROJECT_ENDPOINT")

credential = DefaultAzureCredential()
project = AIProjectClient(endpoint=endpoint, credential=credential)
connection = project.connections.get_default(ConnectionType.APPLICATION_INSIGHTS)
app_insights_id = connection.target

# Find the agent span that holds the response you reviewed.
query = f"""requests
| where operation_Id == '{trace_id}' and name == 'invoke_agent'
| project id, agent = tostring(customDimensions['gen_ai.agent.name'])
| take 1"""
rows = LogsQueryClient(credential).query_resource(app_insights_id, query, timespan=timedelta(days=7)).tables[0].rows
if not rows:
    sys.exit(f"No agent span found for trace {trace_id}. Check the ID, or wait a few minutes and try again.")
span_id, agent_name = rows[0]

# Sign in with Microsoft Entra ID: the resource doesn't accept key-based writes.
configure_azure_monitor(
    connection_string=connection.metadata["ApplicationInsightsConnectionString"],
    credential=credential,
    logger_name="human_review",
)
logger = logging.getLogger("human_review")
logger.setLevel(logging.INFO)

passed = rating == "good"
review = {
    "microsoft.custom_event.name": "gen_ai.evaluation.result",
    "gen_ai.evaluation.name": "task_completion",
    "gen_ai.evaluation.score.value": 1.0 if passed else 0.0,
    "gen_ai.evaluation.score.label": "pass" if passed else "fail",
    "gen_ai.evaluation.explanation": comment,
    "gen_ai.agent.name": agent_name,
    "microsoft.gen_ai.human_evaluation.source": "builder",
    "microsoft.gen_ai.evaluation.actor.type": "human",
    "internal_properties": json.dumps({
        "gen_ai.evaluation.type": "boolean",
        "gen_ai.evaluation.min_value": "0.0",
        "gen_ai.evaluation.max_value": "1.0",
        "gen_ai.evaluation.threshold": "1.0",
        "gen_ai.evaluation.desirable_direction": "increase",
    }),
}

# Attach the review to the agent span so it shows on that trace.
span = SpanContext(int(trace_id, 16), int(span_id, 16), is_remote=True, trace_flags=TraceFlags(TraceFlags.SAMPLED))
token = context.attach(trace.set_span_in_context(NonRecordingSpan(span)))
try:
    logger.info("gen_ai.evaluation.result", extra=review)
finally:
    context.detach(token)
get_logger_provider().force_flush()

print(f"Saved a {rating} review on the {agent_name} span of trace {trace_id}.")
