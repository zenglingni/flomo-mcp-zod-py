#!/usr/bin/env python3
"""
test_client.py
MCP v1 回归测试脚本
作用：作为MCP客户端，拉起本地server子进程，完成握手、工具调用自动化测试
可直接用于本地验证，或接入CI门禁自动回归
"""
import asyncio
import os
from dotenv import load_dotenv
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

# 加载.env配置
load_dotenv()

async def run_test():
    # 读取flomo webhook配置
    flomo_url = os.getenv("FLOMO_API_URL")
    if not flomo_url:
        print("❌ 缺少 FLOMO_API_URL，请检查 .env")
        return

    # 构造子进程启动参数：启动 python server.py
    server_params = StdioServerParameters(
        command="python",
        args=["server.py"],
        env=os.environ.copy()
    )

    # 打开stdio通道，和MCP服务通信
    async with stdio_client(server_params) as (read, write):
        async with ClientSession(read, write) as session:
            # MCP initialize握手
            await session.initialize()
            print("✅ MCP Client connected（握手成功）")

            # 获取工具列表
            tools = await session.list_tools()
            print("\n📋 Available tools:")
            for t in tools.tools:
                print(f"- {t.name}: {t.description}")

            # 测试 1：write_note，真实写入flomo
            print("\n🔧 call write_note")
            write_result = await session.call_tool("write_note", {"content": "Python MCP版本测试，Pydantic校验 #python #mcp"})
            for c in write_result.content:
                print(c.text)

            # 测试 2：search_note，内存mock查询
            print("\n🔧 call search_note")
            search_result = await session.call_tool("search_note", {"keyword": "MCP"})
            for c in search_result.content:
                print(c.text)


if __name__ == "__main__":
    asyncio.run(run_test())
