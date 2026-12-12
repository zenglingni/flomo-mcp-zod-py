"""
flomo_client.py
Flomo 业务封装：真实IWH写入 + 内存mock笔记库
"""
import httpx

class FlomoClient:
    def __init__(self, iwh_url: str):
        self.iwh_url = iwh_url
        # 内存mock数据库，进程重启丢失
        self.mock_notes = [
            {"id": 1, "content": "今天学习了 MCP 协议 #AI", "tag": "AI", "created_at": "2026-12-11 10:00:00"},
            {"id": 2, "content": "买牛奶、鸡蛋、面包 #生活", "tag": "生活", "created_at": "2026-12-11 11:30:00"},
            {"id": 3, "content": "TypeScript 接口与泛型练习 #技术", "tag": "技术", "created_at": "2026-12-11 14:00:00"},
        ]

    async def write_note(self, content: str):
        """
        调用 flomo webhook 真实写入笔记
        :param content: 笔记正文，支持 #tag 标签
        :return: 响应结果字典，包含success、message、raw_response
        """
        """真实调用 flomo IWH webhook 写入笔记"""
        if not self.iwh_url:
            raise ValueError("FLOMO_API_URL 未配置")
        payload = {"content": content}
        async with httpx.AsyncClient() as client:
            resp = await client.post(self.iwh_url, json=payload, timeout=10)
            if resp.status_code >= 400:
                raise RuntimeError(f"Flomo IWH 请求失败, status={resp.status_code}, resp={resp.text}")
            return {
                "success": True,
                "message": "笔记提交到flomo成功",
                "raw_response": resp.text
            }

    async def search_note(self, keyword: str):
        """
        内存mock搜索笔记，模糊匹配content
        :param keyword: 搜索关键词
        :return: 匹配到的笔记列表
        """
        """mock：关键词检索笔记，匹配content或tag"""
        matched = [
            item for item in self.mock_notes
            if keyword in item["content"] or keyword in item["tag"]
        ]
        return {
            "keyword": keyword,
            "total": len(matched),
            "data": matched
        }

    async def read_note(self, note_id: int):
        """
        根据id读取单条笔记（mock）
        :param memo_id: 笔记id
        :return: 笔记dict，不存在抛异常
        """
        """mock：按id读取笔记"""
        target = next((x for x in self.mock_notes if x["id"] == note_id), None)
        if target is None:
            raise ValueError(f"找不到 ID = {note_id} 的笔记")
        return target

    async def delete_note(self, note_id: int):
        """
        删除内存里的笔记（mock，不会删除flomo线上数据）
        :param memo_id: 笔记id
        :return: 成功提示文本
        """
        """mock：删除笔记，id=3固定模拟权限不足"""
        if note_id == 3:
            raise PermissionError(f"无法删除 ID = {note_id} 的笔记，权限不足(mock模拟)")
        target = next((x for x in self.mock_notes if x["id"] == note_id), None)
        if target is None:
            raise ValueError(f"找不到 ID = {note_id} 的笔记，无法删除")
        self.mock_notes.remove(target)
        return {
            "success": True,
            "message": f"笔记 (ID: {note_id}) 已成功删除(mock模拟)"
        }

