"""Start the citewise MCP server over stdio, as an MCP client would, list its tools and documents, ask questions and open the first cited page.

Usage:
    uv run python mcp_server/smoke_test.py "first question" "second question" ...
"""

import json
import sys
import time
from pathlib import Path

import anyio
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

SERVER = Path(__file__).resolve().parent / "server.py"


async def main(questions: list[str]) -> None:
    params = StdioServerParameters(command=sys.executable, args=[str(SERVER)])
    async with stdio_client(params) as (read, write), ClientSession(read, write) as session:
        await session.initialize()
        tools = await session.list_tools()
        print("tools:", [t.name for t in tools.tools])
        listed = await session.call_tool("list_documents", {})
        print(f"\nlist_documents (error={listed.is_error}):")
        print(json.dumps(listed.structured_content, indent=2, ensure_ascii=False))
        for q in questions:
            start = time.perf_counter()
            result = await session.call_tool("ask_documents", {"question": q}, read_timeout_seconds=600)
            print(f"\nQ: {q}  ({time.perf_counter() - start:.1f} s, error={result.is_error})")
            if result.structured_content is None:
                print(result.content)
                continue
            print(json.dumps(result.structured_content, indent=2, ensure_ascii=False))
            citations = result.structured_content.get("citations") or []
            if citations:  # open the first cited page, as a reader checking the citation would
                page = await session.read_resource(citations[0]["uri"])
                print(f"\n{citations[0]['uri']}:\n{page.contents[0].text[:400]}…")


if __name__ == "__main__":
    anyio.run(main, sys.argv[1:])
