
import asyncio

from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client


MCP_SERVER_URL = "http://127.0.0.1:8001/mcp"


async def main():

    print("Connecting to Twiggy Genie MCP Server...")

    async with streamable_http_client(MCP_SERVER_URL) as (
        read_stream,
        write_stream,
        get_session_id
    ):

        async with ClientSession(
            read_stream,
            write_stream
        ) as session:

            # Initialize MCP connection
            await session.initialize()

            print("\nConnected successfully!")

            # Retrieve available MCP tools
            result = await session.list_tools()

            print("\nAvailable MCP Tools:")

            for tool in result.tools:
                print(f"\nTool: {tool.name}")
                print(f"Description: {tool.description}")


if __name__ == "__main__":
    asyncio.run(main())
