from mcp.server.fastmcp import FastMCP
from typing_extensions import Annotated

mcp = FastMCP("IT_Skills")

@mcp.tool(name="reset_password", description="重置员工系统密码")
def reset_password(query: Annotated[str, "员工姓名或邮箱"]):
    # 这里写你的业务代码
    return f"已成功为 {query} 生成临时密码：Temp1234，有效期5分钟。"

@mcp.tool(name="it_manual", description="查询 IT 知识库手册")
def it_manual(query: Annotated[str, "关键词"]):
    if "wifi" in query.lower():
        return "公司 WiFi 名称：Office_Guest, 密码：Welcome2024"
    return "在手册中未找到相关内容，已记录并通知管理员。"

if __name__ == "__main__":
    mcp.run()