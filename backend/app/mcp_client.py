"""Persistent MCP client session over stdio, held for the app's lifetime.

Agents call KG tools through this — never raw Cypher — so every graph
access is a real MCP protocol call, visible and auditable.
"""
import json
import os
import sys
from contextlib import AsyncExitStack

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

_MCP_SERVER_PATH = os.path.join(os.path.dirname(__file__), "..", "..", "mcp", "server.py")


class MCPToolClient:
    def __init__(self):
        self._stack: AsyncExitStack | None = None
        self._session: ClientSession | None = None

    async def start(self):
        self._stack = AsyncExitStack()
        params = StdioServerParameters(command=sys.executable, args=[_MCP_SERVER_PATH])
        read, write = await self._stack.enter_async_context(stdio_client(params))
        self._session = await self._stack.enter_async_context(ClientSession(read, write))
        await self._session.initialize()

    async def stop(self):
        if self._stack:
            await self._stack.aclose()
            self._stack = None
            self._session = None

    async def call_tool(self, name: str, arguments: dict) -> dict:
        if self._session is None:
            raise RuntimeError("MCPToolClient not started")
        result = await self._session.call_tool(name, arguments)
        if result.isError:
            raise RuntimeError(f"MCP tool {name} failed: {result.content}")
        for block in result.content:
            if block.type == "text":
                return json.loads(block.text)
        return {}
