# 一、带详细注释全套代码

## 1. flomo_client.py

```
#!/usr/bin/env python3
"""
flomo_client.py
Flomo webhook 客户端封装
职责：
1. 对接 flomo incoming webhook 写入笔记（真实API）
2. 内存mock存储，用于search/read/delete工具演示（仅本地内存，重启丢失）
"""
import httpx
import time
from typing import List, Dict, Any

class FlomoClient:
    def __init__(self, webhook_url: str):
        """
        初始化
        :param webhook_url: flomo 的 incoming webhook 地址
        """
        self.webhook_url = webhook_url
        # 内存模拟数据库，仅用于演示 search / read / delete，进程重启数据消失
        self.memo_store: List[Dict[str, Any]] = [
            {
                "id": 1,
                "content": "今天学习了 MCP 协议 #AI",
                "tag": "AI",
                "created_at": "2026-12-11 10:00:00"
            }
        ]

    async def write_memo(self, content: str) -> Dict[str, Any]:
        """
        调用 flomo webhook 真实写入笔记
        :param content: 笔记正文，支持 #tag 标签
        :return: 响应结果字典，包含success、message、raw_response
        """
        payload = {"content": content}
        async with httpx.AsyncClient() as client:
            resp = await client.post(self.webhook_url, json=payload)
            resp.raise_for_status()
            raw = resp.json()
            return {
                "success": True,
                "message": "笔记提交到flomo成功",
                "raw_response": raw
            }

    async def search_memo(self, keyword: str) -> List[Dict[str, Any]]:
        """
        内存mock搜索笔记，模糊匹配content
        :param keyword: 搜索关键词
        :return: 匹配到的笔记列表
        """
        result = [item for item in self.memo_store if keyword in item["content"]]
        return result

    async def get_memo(self, memo_id: int) -> Dict[str, Any]:
        """
        根据id读取单条笔记（mock）
        :param memo_id: 笔记id
        :return: 笔记dict，不存在抛异常
        """
        for item in self.memo_store:
            if item["id"] == memo_id:
                return item
        raise ValueError(f"memo id={memo_id} 不存在")

    async def delete_memo(self, memo_id: int) -> str:
        """
        删除内存里的笔记（mock，不会删除flomo线上数据）
        :param memo_id: 笔记id
        :return: 成功提示文本
        """
        idx = None
        for i, item in enumerate(self.memo_store):
            if item["id"] == memo_id:
                idx = i
                break
        if idx is None:
            raise ValueError(f"memo id={memo_id} 不存在")
        self.memo_store.pop(idx)
        return f"成功删除id={memo_id}的笔记（仅本地内存mock）"
```

## 2. server.py（MCP服务主程序，详细注释）

```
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
            res = await flomo.write_memo(params.content)
            return [TextContent(type="text", text=f"Write success: {res}")]

        elif name == "search_note":
            params = SearchNoteInput(**arguments)
            res = await flomo.search_memo(params.keyword)
            return [TextContent(type="text", text=f'Found {len(res)} notes for "{params.keyword}":\n{res}')]

        elif name == "read_note":
            params = ReadNoteInput(**arguments)
            res = await flomo.get_memo(params.note_id)
            return [TextContent(type="text", text=f"Note Details:\n{res}")]

        elif name == "delete_note":
            params = DeleteNoteInput(**arguments)
            res = await flomo.delete_memo(params.note_id)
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
```

## 3. test_client.py（回归测试客户端，注释版）

```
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
```

## 4. requirements.txt

```
mcp[cli]>=1.2.0,<2
pydantic>=2.0.0
python-dotenv>=1.0.0
httpx>=0.27.0
```

## 5. .gitignore

```
.venv/
.env
__pycache__/
*.pyc
*.pyo
*.pyd
.DS_Store
```

---

# 二、README.md（可直接上传GitHub）

```
# flomo-mcp-py
Flomo MCP Server，基于 Python + MCP SDK v1，对接 Flomo Webhook。
> Model Context Protocol stdio 服务，可接入 Claude Desktop、TRAE IDE 等支持MCP的AI Agent客户端，
> 用于 Agent 自动写笔记、笔记检索，同时适合 MCP 协议、Tool Calling、Agent评测的学习与测试项目。

## ✨ 项目特点
- ✅ Stdio transport，标准MCP协议，跨客户端兼容
- ✅ Pydantic 参数校验，自动生成 JSON Schema，工具入参强校验
- ✅ 区分真实能力与Mock能力：
  - `write_note`：调用 Flomo incoming webhook，**真实线上写入笔记**
  - `search_note / read_note / delete_note`：本地内存Mock实现，用于回归、断言、安全测试，不影响线上数据
- ✅ 配置支持：命令行参数 > 环境变量 > `.env`
- ✅ 自带自动化回归测试脚本，可接入 CI 门禁
- ✅ 适合 MCP / Tool Calling / Agent 测试开发场景，可放进简历项目

## 🧰 技术栈
- Python >=3.11
- MCP SDK v1 (`mcp[cli]<2`)
- Pydantic v2
- httpx 异步http
- python-dotenv

## 📁 项目结构
```

flomo-mcp-zod-py/
├── server.py          # MCP Stdio 服务主程序
├── flomo_client.py    # flomo api封装 + 内存mock存储
├── test_client.py     # MCP客户端回归测试脚本
├── requirements.txt   # 依赖清单
├── .env               # 本地环境变量（不要提交git）
├── .gitignore
└── README.md

```

## 🚀 快速开始
### 1. 克隆 & 准备虚拟环境
```bash
git clone <your-repo-url>
cd flomo-mcp-zod-py
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 2. 配置 .env

先去 Flomo 设置里开启 `incoming webhook`，拿到webhook地址

```
FLOMO_API_URL=https://flomoapp.com/iwh/xxxx/xxxx
```

### 3. 启动MCP服务（给 Claude Desktop / TRAE IDE 使用）

```
python server.py
# 或者命令行直接传参，覆盖.env
python server.py --flomo-api-url "https://flomoapp.com/iwh/xxxx/xxxx"
```

### 4. 运行自动化回归测试

拉起子进程，自动握手、拉取工具列表、调用工具

```
python test_client.py
```

输出样例：握手成功、打印工具列表、write真实写flomo、search返回mock数据

## 🛠 MCP 工具列表

| 工具名 | 功能 | 是否访问真实Flomo |
| --- | --- | --- |
| write_note | 新增笔记，支持#tag标签 | ✅ 真实Webhook写入 |
| search_note | 关键词模糊检索笔记 | ❌ 本地内存Mock |
| read_note | 根据ID读取单条笔记 | ❌ 本地内存Mock |
| delete_note | 根据ID删除笔记 | ❌ 本地内存Mock（仅内存） |

## 📌 客户端接入配置示例（TRAE / Claude Desktop json）

```
{
  "mcpServers": {
    "flomo-py": {
      "command": "python",
      "args": ["/你的绝对路径/flomo-mcp-zod-py/server.py"],
      "env": {
        "FLOMO_API_URL": "https://flomoapp.com/iwh/xxxx/xxxx"
      }
    }
  }
}
```

## 🧪 调试方式

1. 回归测试：`python test_client.py`（推荐，简单稳定）
2. MCP Inspector（需要Node环境）

```
npx @modelcontextprotocol/inspector -- python server.py
```
测试结果：
((.venv) ) (base) zengzini@zengzinideMacBook-Air flomo-mcp-zod-py % python test_client.py
✅ MCP Client connected（握手成功）

📋 Available tools:
- write_note: Write note to flomo（调用真实flomo iwh webhook写入笔记）
- search_note: Search notes in flomo by keyword（本地内存模拟检索笔记）
- read_note: Read a specific note from flomo by its ID（本地内存模拟读取单条笔记）
- delete_note: Delete a note in flomo by its ID（本地内存模拟删除笔记）

🔧 call write_note
Write success: {'success': True, 'message': '笔记提交到flomo成功', 'raw_response': '{"code":0,"message":"\\u5df2\\u8bb0\\u5f55","memo":{"creator_id":3026241,"source":"incoming_webhook","memo_from":"api","content":"<p>Python MCP\\u7248\\u672c\\u6d4b\\u8bd5\\uff0cPydantic\\u6821\\u9a8c #python #mcp<\\/p>","tags":["python","mcp"],"updated_at":"2026-12-12 23:22:40","created_at":"2026-12-12 23:22:40","linked_memos":[],"linked_count":0,"slug":"MjcwMDA2Mzcy"}}'}

🔧 call search_note
Found 1 notes for "MCP":
[{'id': 1, 'content': '今天学习了 MCP 协议 #AI', 'tag': 'AI', 'created_at': '2026-12-11 10:00:00'}]
((.venv) ) (base) zengzini@zengzinideMacBook-Air flomo-mcp-zod-py % 

## 📎 项目拓展方向（适合测试开发/Agent评测方向）

- 增加 GitHub Actions CI，每次提交自动跑 test_client.py，作为回归门禁
- 增加LLM-as-judge断言、越狱测试、工具参数投毒测试（和你mcp-trace-eval体系打通）
- 把mock存储换成sqlite，持久化测试数据
- 补充真实flomo笔记查询API（需要flomo开放接口）

## ⚠️ 注意事项

1. `.env` 包含webhook密钥，禁止提交到git
2. search/read/delete 当前仅本地内存mock，进程重启数据清空
3. 本项目基于 MCP SDK v1，v2 API改动巨大，请勿混用版本

## License

MIT

```

如果你需要，我可以再帮你写一份 GitHub Actions 的 workflow，自动跑这个 test_client 做CI门禁。
```