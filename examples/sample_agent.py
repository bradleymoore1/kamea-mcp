"""Zero-dependency Python example that calls the live Kamea MCP endpoint."""
import json
import urllib.request

MCP_URL = "https://retroarcade.ai/kamea/mcp"


def mcp_call(method, params=None, req_id=1):
    payload = json.dumps({
        "jsonrpc": "2.0",
        "id": req_id,
        "method": method,
        "params": params or {},
    }).encode("utf-8")
    req = urllib.request.Request(
        MCP_URL,
        data=payload,
        headers={"Content-Type": "application/json", "User-Agent": "kamea-starter", "Accept": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


if __name__ == "__main__":
    info = mcp_call("initialize", {}, 1)
    print("Connected:", info["result"]["serverInfo"])
    tools = mcp_call("tools/list", {}, 2)
    print("Tools:", [t["name"] for t in tools["result"]["tools"]])
    puzzle = mcp_call("tools/call", {"name": "kamea_daily_puzzle", "arguments": {}}, 3)
    data = json.loads(puzzle["result"]["content"][0]["text"])
    print("\nToday's Daily Puzzle:\n" + data["asciiBoard"])
    print("Legal moves:", data["legalMoves"][:8])
