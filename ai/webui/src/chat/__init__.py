"""
Planner chat of the web GUI (design-7d400678 §8.0, §9.0; change-e534ddb0).

    profiles  the planner profile of the governance model and System Default
    binding   the planner model binding (webui.planner) and the model list
    sessions  sessions in ai/chat/sessions/: append-only JSON lines and an index
    context   the request messages: system prompt, context block, history
    tools     read-only tools: MCP read-only tools and the GUI tools
    runner    one planner reply, streamed to the event hub

The planner reads; it never writes, runs commands or approves (CON-08,
CON-09). Everything here imports ai/core/src/ and ai/webui/src/ only.
"""
