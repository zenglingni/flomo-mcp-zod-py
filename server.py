#!/usr/bin/env python3
"""
server.py
Flomo MCP Stdio Server
MCP SDK v1 lowlevel Server + Pydantic v2 参数校验
配置优先级：cli参数 --flomo-api-url > 环境变量 > .env
"""
import argparse
import asyncio
import os
from typing import Any
from dotenv import load_dotenv
from mcp.server import Server
from mcp.types import Tool, TextContent
from pydantic import BaseModel, Field
from flomo_client import FlomoClient

load_dotenv()

# ---------------------- Pydantic 参数模型 ----------------------
class WriteNoteInput(BaseModel):
    content: str = Field(min_length=1, description="要写入flomo的笔记内容，不能为空")

class SearchNoteInput(BaseModel):
    keyword: str = Field(min_length=1, description="搜索关键词，匹配笔记内容或标签")

class ReadNoteInput(BaseModel):
    note_id: int = Field(gt=0, description="笔记ID，必须是正整数")

class DeleteNoteInput(BaseModel):
    note_id: int = Field(gt=0, description="笔记ID，必须是正整数")

# ---------------------- 解析命令行参数 ----------------------
def parse_args():
    parser = argparse.ArgumentParser()
    parser.add_argument("--flomo-api-url", type=str, default="")
    return parser.parse_args()

args = parse_args()
FLOMO_URL = args.flomo_api_url or os.getenv("FLOMO_API_URL", "")
flomo = FlomoClient(FLOMO_URL)

app = Server("flomo-mcp-py")

@app.list_tools()
async def list_tools() -> list[Tool]:
    return [
        Tool(
            name="write_note",
            description="Write note to flomo（调用真实flomo iwh webhook写入笔记）",
            inputSchema=WriteNoteInput.model_json_schema()
        ),
        Tool(
            name="search_note",
            description="Search notes in flomo by keyword（本地内存模拟检索笔记）",
            inputSchema=SearchNoteInput.model_json_schema()
        ),
        Tool(
            name="read_note",
            description="Read a specific note from flomo by its ID（本地内存模拟读取单条笔记）",
            inputSchema=ReadNoteInput.model_json_schema()
        ),
        Tool(
            name="delete_note",
            description="Delete a note in flomo by its ID（本地内存模拟删除笔记）",
            inputSchema=DeleteNoteInput.model_json_schema()
        )
    ]

@app.call_tool()
async def call_tool(name: str, arguments: dict[str, Any]) -> list[TextContent]:
    try:
        if name == "write_note":
            params = WriteNoteInput(**arguments)
            res = await flomo.write_note(params.content)
            return [TextContent(type="text", text=f"Write success: {res}")]

        elif name == "search_note":
            params = SearchNoteInput(**arguments)
            res = await flomo.search_note(params.keyword)
            return [TextContent(type="text", text=f'Found {res["total"]} notes for "{params.keyword}":\n{res["data"]}')]

        elif name == "read_note":
            params = ReadNoteInput(**arguments)
            res = await flomo.read_note(params.note_id)
            return [TextContent(type="text", text=f"Note Details:\n{res}")]

        elif name == "delete_note":
            params = DeleteNoteInput(**arguments)
            res = await flomo.delete_note(params.note_id)
            return [TextContent(type="text", text=res["message"])]
        else:
            raise ValueError(f"未知工具名称：{name}")
    except Exception as e:
        return [TextContent(type="text", text=f"Execution failed: {str(e)}")]


async def main():
    from mcp.server.stdio import stdio_server
    async with stdio_server() as (read_stream, write_stream):
        await app.run(
            read_stream,
            write_stream,
            app.create_initialization_options()
        )

if __name__ == "__main__":
    asyncio.run(main())
