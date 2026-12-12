#!/usr/bin/env python3
"""
server.py
Flomo MCP Stdio Server
MCP SDK v1 版本，基于 stdio transport，兼容 Claude Desktop / TRAE IDE
功能说明：
- write_note：真实调用flomo webhook写笔记
- search_note / read_note / delete_note：本地内存mock，用于工具调用、断言、回归测试
- 使用 Pydantic 做入参校验，自动生成 MCP inputSchema
- 配置优先级：命令行参数 > 环境变量 > .env文件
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

# 加载 .env 文件到环境变量
load_dotenv()

# ===================== Pydantic 参数校验模型 =====================
class WriteNoteInput(BaseModel):
    """write_note 工具入参模型"""
    content: str = Field(min_length=1, description="要写入flomo的笔记内容，不能为空，支持 #标签")


class SearchNoteInput(BaseModel):
    """search_note 工具入参模型"""
    keyword: str = Field(min_length=1, description="搜索关键词，对笔记内容模糊匹配")


class ReadNoteInput(BaseModel):
    """read_note 工具入参模型"""
    note_id: int = Field(gt=0, description="笔记ID，正整数")


class DeleteNoteInput(BaseModel):
    """delete_note 工具入参模型"""
    note_id: int = Field(gt=0, description="笔记ID，正整数")


# ===================== 读取配置、初始化客户端 =====================
def parse_args():
    """解析命令行启动参数，优先级高于.env"""
    parser = argparse.ArgumentParser()
    parser.add_argument("--flomo-api-url", type=str, default="", help="flomo incoming webhook地址")
    return parser.parse_args()


args = parse_args()
# 命令行传参优先，其次读取环境变量/.env
FLOMO_URL = args.flomo_api_url or os.getenv("FLOMO_API_URL", "")
flomo = FlomoClient(FLOMO_URL)

# 创建MCP服务实例，服务名称
app = Server("flomo-mcp-py")


# ===================== MCP 工具注册回调 =====================
@app.list_tools()
async def list_tools() -> list[Tool]:
    """
    MCP 协议回调：客户端请求获取工具列表时触发
    返回全部可用工具，自动带上pydantic生成的JSON Schema，给Agent做参数提示和校验
    """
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
    """
    MCP 协议回调：客户端调用工具时触发
    :param name: 工具名称
    :param arguments: 客户端传入参数字典
    :return: MCP TextContent 列表，返回给Agent
    """
    try:
        if name == "write_note":
            # pydantic自动校验入参合法性
            params = WriteNoteInput(**arguments)
            res = await flomo.write_note(params.content)
            return [TextContent(type="text", text=f"Write success: {res}")]

        elif name == "search_note":
            params = SearchNoteInput(**arguments)
            res = await flomo.search_note(params.keyword)
            return [TextContent(type="text", text=f'Found {len(res)} notes for "{params.keyword}":\n{res}')]

        elif name == "read_note":
            params = ReadNoteInput(**arguments)
            res = await flomo.read_note(params.note_id)
            return [TextContent(type="text", text=f"Note Details:\n{res}")]

        elif name == "delete_note":
            params = DeleteNoteInput(**arguments)
            res = await flomo.delete_note(params.note_id)
            return [TextContent(type="text", text=res)]
        else:
            raise ValueError(f"未知工具名称：{name}")
    except Exception as e:
        # 捕获异常，包装成文本返回给Agent
        return [TextContent(type="text", text=f"Execution failed: {str(e)}")]


async def main():
    """服务主入口，启动stdio传输层，等待MCP客户端连接"""
    from mcp.server.stdio import stdio_server
    async with stdio_server() as (read_stream, write_stream):
        await app.run(
            read_stream,
            write_stream,
            app.create_initialization_options()
        )


if __name__ == "__main__":
    asyncio.run(main())
