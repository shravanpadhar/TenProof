"""MCP server (stdio) for TenProof. Calls the public API only and needs no keys.

pip install "mcp>=2"        then register:  python clients/mcp_server.py
"""
import asyncio

from mcp.server import MCPServer

import cli

server = MCPServer("tenproof")


@server.tool()
async def ask_filings(question: str) -> str:
    """Answer a question about Apple, Microsoft or NVIDIA 10-K and 10-Q filings, with checked evidence.

    Not for investment advice, forecasts or other companies. New questions are limited per day.
    """
    try:
        return cli.format_answer(await asyncio.to_thread(cli.ask, question))
    except cli.TenProofError as e:
        return f"Error: {e}"


@server.tool()
async def get_answer(answer_id: str) -> str:
    """Read a saved TenProof answer by its id (the last part of an /a/... link)."""
    try:
        return cli.format_answer(await asyncio.to_thread(cli.get_answer, answer_id))
    except cli.TenProofError as e:
        return f"Error: {e}"


if __name__ == "__main__":
    server.run()
