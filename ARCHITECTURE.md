# Architecture

    Dashboard -> /api/chat -> agent/loop.py -> MCP over HTTP -> /mcp -> services.py -> SQLite
    Claude Desktop / Cursor / Inspector -------------------------^           ^
    REST clients -> /api ----------------------------------------------------+

- `services.py` holds every rule; REST and MCP are thin wrappers.
- The user ID comes only from the bearer token.
- Confirmation id: bound to user and cart hash, 5 minutes, single use. Rs 2,000+ needs a second flag.
- Genie's model never receives `place_order`; code calls it only after the user's "yes".
- Restaurant descriptions are never stored, so injected text cannot reach a model.
- Allergens are checked at add, preview and place.
- Order status is derived from elapsed time (the simulator).
