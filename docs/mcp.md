# AquaLens MCP server

AquaLens answers questions about its own records over the Model Context Protocol, so an assistant
(GitLab Duo in an IDE or the CLI, or any MCP client) quotes real assessments instead of guessing.

- **Endpoint:** `POST <api>/api/v1/mcp` — Streamable HTTP transport, stateless JSON responses,
  MCP protocol 2025-06-18 (2025-03-26 and 2024-11-05 accepted).
- **Read-only.** Every tool carries `readOnlyHint`; nothing reachable here can change a score,
  a water body or a restatement. Browser requests from origins outside the configured CORS list are
  refused (DNS-rebinding protection); IDEs, CLIs and agents send no `Origin` and are served.
- Code: [`app/services/mcp_server.py`](../backend/app/services/mcp_server.py),
  tests: [`tests/test_mcp.py`](../backend/tests/test_mcp.py).

| Tool | What it returns |
| --- | --- |
| `list_water_bodies` | Every watched water body with its latest level, score, confidence and date (`drinking_water_only` optional). |
| `latest_assessment` | The newest assessment of a water body, by name or id: level, score, confidence with reasons, estimated chlorophyll-a, indices, restatements. |
| `get_assessment` | One assessment by id, in full. |
| `list_restatements` | Assessments re-scored after a science correction, newest first, with the reason. |
| `sampling_plan` | Water bodies ranked by the value of a field sample, with the reason for each. |
| `verified` | This build's Earth Truth result and the science version. |
| `lifecycle` | How the service is looked after, from the daily lifecycle report: every stage's last run, what waits for a person, the incidents, whether main is green. A tool error ("not built yet") until the first report exists. |

An assessment with *insufficient* confidence (too little clear water) returns no level and no
score, as everywhere else in AquaLens.

## Connect GitLab Duo (IDE or CLI)

Add the server to your Duo MCP configuration (user level `~/.gitlab/duo/mcp.json`, or the
workspace's `.gitlab/duo/mcp.json`):

```json
{
  "mcpServers": {
    "aqualens": { "type": "http", "url": "https://<your-aqualens-api>/api/v1/mcp" }
  }
}
```

Then ask Duo Chat, for example: *"Which drinking-water reservoirs does AquaLens rate medium or
high, and how confident is it?"* or *"Why was Rawal Lake's July assessment restated?"*

## Try it with curl

```bash
curl -s -X POST http://localhost:8000/api/v1/mcp -H 'Content-Type: application/json' \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"latest_assessment","arguments":{"water_body":"Rawal"}}}'
```
