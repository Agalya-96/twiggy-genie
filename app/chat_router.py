
import asyncio
import traceback
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from google import genai
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

from app.gemini_mcp_agent import (
    GEMINI_API_KEY,
    MCP_SERVER_URL,
    convert_mcp_tools_to_gemini,
    process_agent_message,
)

router = APIRouter()

CHAT_SESSIONS: dict = {}


class ChatRequest(BaseModel):
    token: str
    message: str


def get_chat_session(token: str) -> dict:
    if token not in CHAT_SESSIONS:
        CHAT_SESSIONS[token] = {
            "contents": [],
            "order_state": {
                "pending_confirmation_id": None,
                "awaiting_confirmation": False,
            },
            "lock": asyncio.Lock(),
        }

    return CHAT_SESSIONS[token]


@router.post("/api/chat")
async def chat(req: ChatRequest):
    from app.profile_store import USER_PROFILES

    # Validate user authentication.
    if req.token not in USER_PROFILES:
        raise HTTPException(
            status_code=401,
            detail="Invalid token"
        )

    session_state = get_chat_session(req.token)

    async with session_state["lock"]:

        tool_call_log = []

        gemini_client = genai.Client(
            api_key=GEMINI_API_KEY
        )

        async with gemini_client.aio as gemini:

            try:
                # MCP client returns two streams.
                async with streamable_http_client(
                    MCP_SERVER_URL
                ) as (
                    read_stream,
                    write_stream,
                    get_session_id,
                ):

                    async with ClientSession(
                        read_stream,
                        write_stream
                    ) as session:

                        # Initialize MCP connection.
                        await session.initialize()

                        # Retrieve available MCP tools.
                        tools = await session.list_tools()

                        # Convert MCP tools into Gemini tools.
                        gemini_tools = convert_mcp_tools_to_gemini(
                            tools.tools
                        )

                        # Process the user's message.
                        reply = await process_agent_message(
                            user_message=req.message,
                            session=session,
                            gemini=gemini,
                            gemini_tools=gemini_tools,
                            user_token=req.token,
                            contents=session_state["contents"],
                            order_state=session_state["order_state"],
                            tool_call_log=tool_call_log,
                        )

            except Exception as exc:
                print(f"\n========== MCP CONNECTION ERROR ==========")
                print(f"MCP URL: {MCP_SERVER_URL}")
                print(f"Error: {repr(exc)}")
                # Print the complete traceback.
                traceback.print_exc()
                # Print nested TaskGroup exceptions.
                if hasattr(exc, "exceptions"):
                    for index, sub_error in enumerate(exc.exceptions, 1):
                        print(f"\n========== SUB-ERROR {index} ==========")
                        traceback.print_exception(sub_error)
                print("========== END MCP ERROR ==========\n")
                raise HTTPException(
                    status_code=502,
                    detail="MCP connection failed. Check Render logs."
                )

    return {
        "reply": reply,
        "tool_calls": tool_call_log,
        "awaiting_confirmation": (
            session_state["order_state"]["awaiting_confirmation"]
        ),
    }
