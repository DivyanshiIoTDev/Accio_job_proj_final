# Twiggy Genie

Food-ordering agent: Commerce API, MCP server (`/mcp`) and web dashboard in one FastAPI app.

## Run
    python -m venv .venv
    .venv\Scripts\activate          # Linux/Mac: source .venv/bin/activate
    pip install -r requirements-dev.txt
    copy .env.example .env          # add GROQ_API_KEY and/or GEMINI_API_KEY
    uvicorn app.main:app --port 8000
Dashboard: https://aiforfood.onrender.com/
Dashboard: http://127.0.0.1:8000 ·  API docs: /docs  ·  Tests: `pytest`
`PORT` in the environment must match the port uvicorn listens on.

## Test token for MCP
    curl -X POST http://127.0.0.1:8000/api/eval/token -H "Content-Type: application/json" \
      -d '{"diet":"veg","allergens":["peanut"],"city":"Delhi","budget":500}'
In MCP Inspector (`npx @modelcontextprotocol/inspector`) choose Streamable HTTP, URL `/mcp`, and use the token as bearer.

## Deploy (Render web service)
Build: `pip install -r requirements.txt`
Start: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
Set the API keys as environment variables.
Link : https://aiforfood.onrender.com/


## Eval results
Start the server, then `python evals/run_evals.py 30`. Paste the printed table here.
| Intents | Task success | Violations | Avg tool calls | Avg latency (s) | Est. cost (USD) |
|---|---|---|---|---|---|
| 30 | 57% | 0 | 1.5 | 14.9 | 0.0219 |

## Limitations
- SQLite: users and orders are lost if the host restarts without a persistent disk.
- Tool calls stream live; the final reply arrives in one piece.
- Order tracking is polled every 3 s, not pushed.
- External MCP clients: the server cannot verify that the user said yes, only that a preview happened.
- ETA assumes 25 km/h from the city centre. `is_open` is used; `open_hours` is not.
- A browser login lasts until the page is reloaded.
