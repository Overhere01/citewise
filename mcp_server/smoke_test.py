"""Start the citewise MCP server over stdio, as an MCP client would, list its tools and documents, and ask questions.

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
            if result.structured_content is not None:
                print(json.dumps(result.structured_content, indent=2, ensure_ascii=False))
            else:
                print(result.content)


if __name__ == "__main__":
    anyio.run(main, sys.argv[1:])
