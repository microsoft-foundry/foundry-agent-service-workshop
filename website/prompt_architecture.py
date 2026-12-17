"""Lesson architecture for the standard prompt agent, not the Copilot harness.

Each map draws the same visual language as the hosted lesson figures: three system
boundaries, icon cards, a numbered request path, and two-way calls where a reply
comes back on the same connection.
"""

from html import escape
from textwrap import wrap

# 24x24 stroke icons shared with the hosted figures and assets/icons.svg.
ICONS = {
    "bot": '<rect x="5" y="7" width="14" height="13" rx="4"/><path d="M12 3v4M2 12v4m20-4v4M9 16h6"/>'
    '<circle cx="9" cy="12" r=".7"/><circle cx="15" cy="12" r=".7"/>',
    "chat": '<path d="M20 15a4 4 0 0 1-4 4H8l-5 3V7a4 4 0 0 1 4-4h9a4 4 0 0 1 4 4Z"/><path d="M7 9h9m-9 5h6"/>',
    "check": '<path d="m4.5 12.5 5 5 10-11"/>',
    "cloud": '<path d="M7 19a4.5 4.5 0 0 1-.5-9 6 6 0 0 1 11.4 1.6A3.8 3.8 0 0 1 17.5 19Z"/>',
    "spark": '<path d="M12 3c.6 4.3 2.1 5.8 6.4 6.4-4.3.6-5.8 2.1-6.4 6.4-.6-4.3-2.1-5.8-6.4-6.4C10 8.8 11.4 7.3 12 3Z"/>'
    '<path d="M18.5 15.2c.3 2 1 2.7 3 3-2 .3-2.7 1-3 3-.3-2-1-2.7-3-3 2-.3 2.7-1 3-3Z"/>',
    "layers": '<path d="m12 3 10 5-10 5L2 8Zm-10 9 10 5 10-5M2 16l10 5 10-5"/>',
    "tools": '<path d="M14 4a6 6 0 0 0-7 7l-4 4a3 3 0 0 0 4 4l4-4a6 6 0 0 0 7-7l-4 4-3-3Z"/>',
    "activity": '<path d="M3 19V5m0 14h18M6 13h3l3-7 3 10 3-5h3"/>',
    "shield": '<path d="M12 3 4 6v6c0 5 8 9 8 9s8-4 8-9V6Z"/><path d="m8 12 3 3 5-6"/>',
    "book": '<path d="M4 5a2 2 0 0 1 2-2h13v16H6a2 2 0 0 0-2 2Z"/><path d="M4 21a2 2 0 0 1 2-2h13v2"/>'
    '<path d="M8 7h7m-7 4h5"/>',
    "doc": '<path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8Z"/><path d="M14 3v5h5M9 13h6m-6 4h4"/>',
    "search": '<circle cx="11" cy="11" r="7"/><path d="m20 20-4-4"/>',
    "globe": '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c3 3 3 15 0 18M12 3c-3 3-3 15 0 18"/>',
    "key": '<circle cx="8" cy="15" r="4"/><path d="m11 12 9-9m-3 3 3 3m-6 0 2 2"/>',
    "server": '<rect x="3" y="4" width="18" height="7" rx="2"/><rect x="3" y="13" width="18" height="7" rx="2"/>'
    '<path d="M7 7.5h.01M7 16.5h.01"/>',
    "database": '<ellipse cx="12" cy="5" rx="8" ry="3"/>'
    '<path d="M4 5v14c0 1.7 3.6 3 8 3s8-1.3 8-3V5M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3"/>',
    "user": '<circle cx="12" cy="8" r="4"/><path d="M4 21a8 8 0 0 1 16 0"/>',
    "browser": '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M3 9h18M7 6.5h.01M10 6.5h.01"/>',
    "list": '<path d="M8 6h13M8 12h13M8 18h13M3 6h.01M3 12h.01M3 18h.01"/>',
    "tune": '<path d="M4 6h10m4 0h2M4 12h4m4 0h8M4 18h12m4 0h0"/><circle cx="16" cy="6" r="2"/>'
    '<circle cx="10" cy="12" r="2"/><circle cx="18" cy="18" r="2"/>',
    "trash": '<path d="M4 7h16M10 11v6m4-6v6M6 7l1 13h10l1-13M9 7V4h6v3"/>',
}

# Column geometry in a 900-unit canvas, matching the hosted lesson figures.
COLUMNS = ((24, 196), (244, 380), (648, 228))
CARD_TOP = 96
ROW_GAP = 30
# Budget extra space for wider system fonts at 14px and 11px.
TITLE_CHAR, DETAIL_CHAR = 9.0, 6.6


def card(label, detail, icon, tone=None):
    return (label, detail, icon, tone)


def edge(source, target, label, kind=None):
    return (source, target, label, kind)


# Columns are system boundaries; each card's row keeps related calls aligned.
# A middle boundary is (label, caption, icon) and is drawn as the runtime.
MAPS = {
    "01-prompt-agent/index.md": (
        "Lab 01 · Run the model-only prompt agent",
        (
            "LEARNER",
            ("PROMPT AGENT", "Instructions and a model · no tools", "bot"),
            "MODEL AND MONITORING",
        ),
        (
            (
                card("1. Ask", "A synthetic return request in Playground", "chat"),
                None,
                card("4. Reply", "A labeled email draft to review", "check", "positive"),
            ),
            (
                card("Responses API", "Loads the saved agent version", "cloud"),
                card(
                    "2. Saved instructions", "Draft only · never send or approve", "layers", "agent"
                ),
                None,
            ),
            (
                None,
                card("3. Chat model", "Your workshop deployment", "spark"),
                card("Application Insights", "Trace for the trace viewer", "activity"),
            ),
        ),
        (
            edge((0, 0), (1, 0), "Invoke as the signed-in learner"),
            edge((1, 0), (1, 1), "Apply the saved instructions"),
            edge((1, 1), (2, 1), "Generate a reply", "both"),
            edge((1, 1), (0, 2), "Return the draft"),
            edge((1, 1), (2, 2), "Record the invocation", "trace"),
        ),
        "Baseline: instructions and a model can draft a return email, but can't look up an order or send anything.",
    ),
    "02-tools-and-skills/index.md": (
        "Lab 02 · Direct integrations and the Toolbox alternative",
        ("QUESTION", ("PROMPT AGENT", "Tools and Knowledge on the saved version", "bot"), "SOURCE"),
        (
            (
                card("Public care advice", "Not store policy", "chat"),
                card("Return policy", "Workshop documents", "book"),
                card("Streetwear stock", "One product variant", "list"),
                card("Outdoor catalog", "Search by criteria", "search"),
                None,
            ),
            (
                card("02.1 · Web Search", "Stays attached directly", "globe"),
                card("02.2 · Knowledge", "Keyless Search project connection", "book", "agent"),
                card("02.3 · MCP tool", "Project managed identity", "tools"),
                card("02.4 · OpenAPI tool", "Key stored in a project connection", "tools"),
                card("02.5 · Toolbox", "One versioned MCP endpoint", "layers", "agent"),
            ),
            (
                card("Public web", "Results with citations", "globe"),
                card("Foundry IQ", "refund-policies knowledge base", "book"),
                card("Inventory MCP server", "Synthetic streetwear stock", "server"),
                card("Inventory web API", "Synthetic outdoor catalog", "server"),
                card("Same backends", "Routed through the Toolbox", "database"),
            ),
        ),
        tuple(edge((0, i), (1, i), "Choose the matching integration") for i in range(4))
        + tuple(
            edge((1, i), (2, i), "Call through the configured connection", "both") for i in range(5)
        ),
        (
            "In 02.5, detach the three direct policy and inventory integrations and use the Toolbox instead. "
            "The public Web Search route doesn't change."
        ),
    ),
    "02-tools-and-skills/01-web-search/index.md": (
        "Lab 02.1 · Route public and store-policy questions differently",
        ("PLAYGROUND", ("PROMPT AGENT", "Routing comes from the instructions", "bot"), "RESULT"),
        (
            (
                card("Store-policy question", "Private rules, not web facts", "book"),
                card("1. Public question", "Care advice for a named product", "chat"),
            ),
            (
                card("No policy source yet", "Says it can't confirm the rule", "shield"),
                card("2. Web Search tool", "Built-in · attached directly", "globe", "agent"),
            ),
            (
                card("Reply, no tool call", "No Web Search span in the trace", "check", "positive"),
                card("3. Public web", "Answer with citations", "globe"),
            ),
        ),
        (
            edge((0, 0), (1, 0), "Apply the routing instructions"),
            edge((1, 0), (2, 0), "Answer without searching"),
            edge((0, 1), (1, 1), "Apply the routing instructions"),
            edge((1, 1), (2, 1), "Search the public web", "both"),
        ),
        "Changing the agent's instructions and attaching the tool are separate steps. Check both the positive and negative case.",
    ),
    "02-tools-and-skills/02-foundry-iq/index.md": (
        "Lab 02.2 · Ground an answer with native Foundry IQ Knowledge",
        (
            "LEARNER",
            ("PROMPT AGENT", "Knowledge: refund-policies", "bot"),
            "FOUNDRY IQ · AZURE AI SEARCH",
        ),
        (
            (
                None,
                card("1. Ask", "The scarf policy question", "chat"),
                None,
                card("5. Check the trace", "Retrieval span, no Web Search", "check", "positive"),
            ),
            (
                card("Knowledge picker", "Connect to Foundry IQ · workshop-search", "tools"),
                card("2. Prompt agent", "Keyless Search project connection", "bot", "agent"),
                None,
                card("4. Grounded reply", "Or says the documents don't cover it", "chat"),
            ),
            (
                card("Search playground", "Baseline before you attach it", "search"),
                card("3. Knowledge base", "refund-policies plans retrieval", "book", "agent"),
                card("Knowledge source", "Five synthetic policy PDFs", "doc"),
                card("Retrieved passages", "Evidence with references", "doc"),
            ),
        ),
        (
            edge((2, 0), (2, 1), "Ask the knowledge base directly, without the agent"),
            edge((1, 0), (1, 1), "Attach refund-policies to the agent's Knowledge"),
            edge((0, 1), (1, 1), "Ask the saved version"),
            edge((1, 1), (2, 1), "Retrieve using the project identity"),
            edge((2, 1), (2, 2), "Search the policy index", "both"),
            edge((2, 2), (2, 3), "Return passages and references"),
            edge((2, 3), (1, 3), "Ground the reply"),
            edge((1, 3), (0, 3), "Inspect retrieval evidence"),
        ),
        (
            "The Azure Search playground is an independent baseline, not part of the agent runtime. "
            "Attach Knowledge in Foundry; the Toolbox's RemoteTool connection is a separate path."
        ),
    ),
    "02-tools-and-skills/03-mcp/index.md": (
        "Lab 02.3 · Check a variant through direct MCP",
        (
            "PLAYGROUND",
            ("PROMPT AGENT", "MCP tool on the saved version", "bot"),
            "AZURE CONTAINER APPS",
        ),
        (
            (
                card("1. Ask", "Stock for a product variant", "chat"),
                card("4. Reply and trace", "Confirm the MCP call ran", "check", "positive"),
            ),
            (
                card("2. Prompt agent", "Model picks the stock tool", "bot", "agent"),
                card("inventory-mcp", "Project identity · Inventory.Read", "key"),
            ),
            (
                card("3. MCP server", "Checks audience and app role", "server"),
                card("Synthetic stock", "Read-only variant lookup", "database"),
            ),
        ),
        (
            edge((0, 0), (1, 0), "Invoke the agent"),
            edge((1, 0), (1, 1), "Resolve the MCP connection"),
            edge((1, 1), (2, 0), "Call using a project identity token", "both"),
            edge((2, 0), (2, 1), "Read the requested variant", "both"),
            edge((1, 0), (0, 1), "Return stock information"),
        ),
        "The server checks the calling identity. This path can read stock but can't place an order or move money.",
    ),
    "02-tools-and-skills/04-web-api/index.md": (
        "Lab 02.4 · Call the inventory OpenAPI operation",
        (
            "LEARNER",
            ("PROMPT AGENT", "OpenAPI tool on the saved version", "bot"),
            "AZURE CONTAINER APPS",
        ),
        (
            (
                card("OpenAPI schema", "Declares the operation and URL", "doc"),
                card("1. Ask", "Outdoor catalog criteria", "chat"),
                card("4. Reply and trace", "Confirm the operation ran", "check", "positive"),
            ),
            (
                card("OpenAPI tool", "Attached to the saved version", "tools"),
                card("2. Prompt agent", "Model picks the search operation", "bot", "agent"),
                card("inventory-api", "Holds the API key", "key"),
            ),
            (
                None,
                card("3. Inventory API", "Validates key and query", "server"),
                card("Synthetic catalog", "Returns matching products", "database"),
            ),
        ),
        (
            edge((0, 0), (1, 0), "Configure the operation"),
            edge((1, 0), (1, 1), "Load configured tools"),
            edge((0, 1), (1, 1), "Invoke the agent"),
            edge((1, 1), (1, 2), "Resolve the API connection"),
            edge((1, 2), (2, 1), "Send the request with the stored key", "both"),
            edge((2, 1), (2, 2), "Read the catalog", "both"),
            edge((1, 1), (0, 2), "Return matching products"),
        ),
        "The key stays in the project connection, not in the agent instructions or OpenAPI document.",
    ),
    "02-tools-and-skills/05-toolbox/index.md": (
        "Lab 02.5 · Put shared tools behind one Toolbox",
        (
            "PROMPT AGENT",
            ("FOUNDRY TOOLBOX", "One versioned MCP endpoint", "tools"),
            "READ-ONLY BACKENDS",
        ),
        (
            (
                card("Web Search", "Still attached directly", "globe"),
                card("1. Prompt agent", "One Toolbox connection", "bot", "agent"),
                card("Direct integrations", "Detach from Knowledge and Tools", "trash"),
            ),
            (
                None,
                card("2. Toolbox version", "Lists the allowed operations", "layers", "agent"),
                card("Backend connections", "Own the per-tool credentials", "key"),
            ),
            (
                card("refund-policies", "Foundry IQ · project identity", "book"),
                card("Inventory MCP", "Project identity · Inventory.Read", "server"),
                card("Inventory API", "Key from the connection", "server"),
            ),
        ),
        (
            edge((0, 1), (0, 0), "Use Web Search separately"),
            edge((0, 1), (1, 1), "Call a Toolbox operation", "both"),
            edge((1, 1), (1, 2), "Resolve the backend connection"),
            edge((1, 1), (2, 0), "Route a policy question"),
            edge((1, 1), (2, 1), "Route a stock question", "both"),
            edge((1, 1), (2, 2), "Route an outdoor catalog question"),
        ),
        "The shared Toolbox version controls which operations are available. Compare the trace with the same request over a direct integration.",
    ),
    "03-evaluations/index.md": (
        "Lab 03 · Evaluate responses from a saved agent version",
        (
            "TEST INPUTS",
            ("FOUNDRY EVALUATION", "Runs against a saved agent version", "activity"),
            "REVIEW",
        ),
        (
            (
                card("Synthetic JSONL", "Four return-workflow queries", "doc"),
                card("Run setup", "Target version and judge model", "tune"),
            ),
            (
                card("1. Generate responses", "Invokes the agent once per query", "bot", "agent"),
                card("2. Score each answer", "Evaluators read query and response", "spark"),
            ),
            (
                card("3. Per-case results", "Answer, score, and reason", "list"),
                card("4. Aggregate scores", "Investigate the failures", "activity", "positive"),
            ),
        ),
        (
            edge((0, 0), (1, 0), "Provide queries"),
            edge((0, 1), (1, 1), "Select target and scoring configuration"),
            edge((1, 0), (1, 1), "Pass generated answers"),
            edge((1, 1), (2, 0), "Review each case"),
            edge((1, 1), (2, 1), "Summarize results"),
        ),
        "The judge scores the target's answers; it doesn't produce them. Review whether the agent respected the draft-only boundary.",
    ),
    "04-security-and-governance/index.md": (
        "Lab 04 · Identity and governance boundaries",
        (
            "CALLER ACCESS",
            ("FOUNDRY PROJECT", "Prompt agent and its connections", "shield"),
            "BACKEND ACCESS",
        ),
        (
            (
                card("1. Microsoft Entra ID", "Signs in the learner", "user"),
                card("Foundry role", "Limits project access", "shield"),
            ),
            (
                card("2. Responses API", "Authorizes the invocation", "cloud"),
                card("3. Prompt agent", "Instructions and guardrails", "bot", "agent"),
            ),
            (
                card("Search and MCP", "Project identity · scoped roles", "key"),
                card("Inventory OpenAPI", "Key stored in the connection", "key"),
            ),
        ),
        (
            edge((0, 0), (0, 1), "Sign in and apply permissions"),
            edge((0, 1), (1, 0), "Authorize the caller"),
            edge((1, 0), (1, 1), "Run the governed agent"),
            edge((1, 1), (2, 0), "Use project identity", "both"),
            edge((1, 1), (2, 1), "Use the stored API credential", "both"),
        ),
        "The caller's role and the backend credential serve different purposes. This lab reviews the baseline; it doesn't provision new controls.",
    ),
    "05-user-interface/index.md": (
        "Lab 05 · Signed-in web chat and streamed responses",
        (
            "BROWSER",
            ("WEB CHAT BACKEND", "Local app · no client secret", "browser"),
            "MICROSOFT FOUNDRY",
        ),
        (
            (
                card("1. Sign in", "MSAL gets a delegated token", "user"),
                card("2. Chat page", "Pick a version, send a message", "chat"),
                card("6. Reply and tools", "Tool events and a trace link", "check", "positive"),
            ),
            (
                card("Foundry preview web app", "Portal-managed alternative", "browser"),
                card("3. FastAPI backend", "Forwards the token and agent", "server", "agent"),
                card("5. Event stream", "Reply, tools, and response IDs", "activity"),
            ),
            (
                card("Responses API", "Authorizes the signed-in caller", "cloud"),
                card("4. Prompt agent", "Runs the selected version", "bot", "agent"),
                card("Trace viewer", "The recorded invocation", "activity"),
            ),
        ),
        (
            edge((0, 0), (0, 1), "Pass delegated caller identity"),
            edge((0, 1), (1, 1), "Send message and token"),
            edge((1, 1), (2, 0), "Forward to Responses"),
            edge((2, 0), (2, 1), "Run the prompt agent"),
            edge((2, 1), (1, 2), "Stream response events"),
            edge((1, 2), (0, 2), "Render the reply and tools"),
            edge((2, 1), (2, 2), "Record trace evidence", "trace"),
        ),
        "The local app forwards a delegated user token. It has no service identity or client secret and doesn't create a hosted session.",
    ),
    "06-clean-up/index.md": (
        "Lab 06 · Separate learner resources from shared setup",
        (
            "YOURS",
            ("CLEAN UP", "Confirm ownership before you delete", "trash"),
            "SHARED · LEAVE IN PLACE",
        ),
        (
            (
                card("Prompt agent", "Name includes your LAB_ID", "bot"),
                card("Toolbox connection", "Only one you created", "key"),
            ),
            (
                card("1. Delete your agent", "Removes its saved versions", "trash", "agent"),
                card("2. Delete your connection", "Keep a reused connection", "trash", "agent"),
            ),
            (
                card("Project and models", "Other learners need these", "cloud"),
                card("Search and telemetry", "Shared services and history", "database"),
            ),
        ),
        (
            edge((0, 0), (1, 0), "Confirm ownership before deletion"),
            edge((0, 1), (1, 1), "Remove only your connection"),
        ),
        "The right-hand resources aren't cleanup targets. Evaluation results and traces also stay in place.",
    ),
}
MAPS["04-security-and-governance/01-security-in-this-workshop/index.md"] = MAPS[
    "04-security-and-governance/index.md"
]


def _icon(name, x, y):
    return (
        f'<svg class="ui-icon" x="{x}" y="{y}" width="18" height="18" viewBox="0 0 24 24" '
        f'aria-hidden="true">{ICONS[name]}</svg>'
    )


def _layout_card(node, width):
    """Return text lines and card height, wrapping like the hand-tuned hosted cards."""
    label, detail, _, _ = node
    beside = int((width - 64) / TITLE_CHAR)
    title = wrap(label, beside) or [label]
    if len(title) > 2:
        raise ValueError(f"Architecture label is too long for its card: {label}")
    if len(title) == 1 and len(detail) * DETAIL_CHAR <= width - 64:
        return title, [detail], False, 74
    below = wrap(detail, int((width - 24) / DETAIL_CHAR))
    return title, below, True, (80 if len(title) == 1 else 86) + 14 * (len(below) - 1)


def render(map_key, diagram_id="prompt-flow"):
    title, boundaries, columns, edges, caption = MAPS[map_key]
    widths = [w - 24 for _, w in COLUMNS]
    widths[1] = COLUMNS[1][1] - 40
    lefts = [COLUMNS[0][0] + 12, COLUMNS[1][0] + 20, COLUMNS[2][0] + 12]
    rows = max(map(len, columns))
    layouts = [
        [_layout_card(node, widths[c]) if node else None for node in nodes]
        for c, nodes in enumerate(columns)
    ]
    heights = [
        max(layouts[c][r][3] for c in range(3) if r < len(layouts[c]) and layouts[c][r])
        for r in range(rows)
    ]
    tops = [CARD_TOP + sum(heights[:r]) + ROW_GAP * r for r in range(rows)]
    bottom = tops[-1] + heights[-1] + 28
    total = bottom + 28

    def box(c, r):
        return lefts[c], tops[r], widths[c], layouts[c][r][3]

    def gutter(a, b):
        return (
            (lefts[a] + widths[a] + lefts[b]) / 2
            if a < b
            else (lefts[b] + widths[b] + lefts[a]) / 2
        )

    def connector(source, target):
        (sc, sr), (tc, tr) = source, target
        sx, sy, sw, sh = box(sc, sr)
        tx, ty, tw, th = box(tc, tr)
        if sc == tc:
            if abs(sr - tr) != 1:
                raise ValueError(f"Same-column routes must link adjacent rows in {map_key}.")
            x = sx + sw / 2
            return f"M{x:g} {sy + sh if sr < tr else sy} V{ty if sr < tr else ty + th}"
        if abs(sc - tc) != 1:
            raise ValueError(f"Routes must link adjacent columns in {map_key}.")
        start = sx + sw if sc < tc else sx
        end = tx if sc < tc else tx + tw
        ey = ty + 37
        if sr == tr:
            return f"M{start:g} {ey} H{end:g}"
        sy2 = sy + (52 if tr > sr else 22)
        gx = gutter(sc, tc)
        step = 8 if tc > sc else -8
        bend = 8 if ey > sy2 else -8
        return (
            f"M{start:g} {sy2} H{gx - step:g} Q{gx:g} {sy2} {gx:g} {sy2 + bend} "
            f"V{ey - bend} Q{gx:g} {ey} {gx + step:g} {ey} H{end:g}"
        )

    groups = []
    for c, boundary in enumerate(boundaries):
        x, w = COLUMNS[c]
        if isinstance(boundary, tuple):
            label, runtime_caption, icon = boundary
            groups.append(
                f'<g class="diagram-boundary diagram-runtime" aria-label="{escape(label.title())}">'
                f'<rect x="{x}" y="28" width="{w}" height="{bottom - 28}" rx="14"/>'
                + _icon(icon, x + 16, 44)
                + f'<text x="{x + 44}" y="57">{escape(label)}</text>'
                f'<text class="diagram-runtime-caption" x="{x + 16}" y="80">{escape(runtime_caption)}</text></g>'
            )
        else:
            groups.append(
                f'<g class="diagram-cluster"><rect x="{x}" y="28" width="{w}" height="{bottom - 28}" rx="14"/>'
                f'<text x="{x + 16}" y="56">{escape(boundary)}</text></g>'
            )

    cards = []
    for c, nodes in enumerate(columns):
        for r, node in enumerate(nodes):
            if node is None:
                continue
            x, y, w, h = box(c, r)
            label, _detail, icon, tone = node
            title_lines, detail_lines, below, _ = layouts[c][r]
            style = f" diagram-{tone}" if tone else ""
            title_y = (y + 31,) if len(title_lines) == 1 else (y + 25, y + 42)
            texts = "".join(
                f'<text x="{x + 56}" y="{ty}">{escape(line)}</text>'
                for line, ty in zip(title_lines, title_y, strict=True)
            )
            first = (title_y[-1] + 24) if below else y + 50
            texts += "".join(
                f'<text class="diagram-subtext" x="{x + (12 if below else 56)}" y="{first + 14 * i}">'
                f"{escape(line)}</text>"
                for i, line in enumerate(detail_lines)
            )
            cards.append(
                f'<g class="diagram-node diagram-card{style}">'
                f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="10"/>'
                f'<rect class="diagram-icon-tile" x="{x + 12}" y="{y + 14}" width="32" height="32" rx="8"/>'
                + _icon(icon, x + 19, y + 21)
                + texts
                + "</g>"
            )

    paths, descriptions = [], []
    for source, target, label, kind in edges:
        attrs = ""
        if kind == "both":
            attrs = f' marker-start="url(#{diagram_id}-arrow)"'
        elif kind == "trace":
            attrs = ' class="diagram-telemetry"'
        paths.append(
            f'<path d="{connector(source, target)}"{attrs}><title>{escape(label)}</title></path>'
        )
        descriptions.append(
            f"{columns[source[0]][source[1]][0]} → {columns[target[0]][target[1]][0]}: {label}."
        )
    return (
        f'<figure class="architecture prompt-flow" aria-labelledby="{diagram_id}-caption">'
        '<div class="architecture-toolbar"><span>HOW A REQUEST FLOWS</span></div>'
        '<div class="diagram-canvas" role="region" tabindex="0" '
        f'aria-label="{escape(title)} diagram; scroll horizontally on small screens">'
        f'<svg class="hosted-agent-flow" viewBox="0 0 900 {total}" role="img" '
        f'aria-labelledby="{diagram_id}-title {diagram_id}-desc">'
        f'<title id="{diagram_id}-title">{escape(title)}</title>'
        f'<desc id="{diagram_id}-desc">{escape(" ".join(descriptions))}</desc>'
        f'<defs><marker id="{diagram_id}-arrow" viewBox="0 0 8 8" refX="7" refY="4" '
        'markerWidth="7" markerHeight="7" orient="auto-start-reverse">'
        '<path class="diagram-arrow" d="M1 1 7 4 1 7Z"/></marker></defs>'
        + "".join(groups)
        + f'<g class="diagram-connectors" fill="none" marker-end="url(#{diagram_id}-arrow)">'
        + "".join(paths)
        + "</g>"
        + "".join(cards)
        + f'</svg></div><figcaption id="{diagram_id}-caption">{escape(caption)}</figcaption></figure>'
    )
