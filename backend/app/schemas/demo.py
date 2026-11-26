"""演示页面所需的响应模型。"""

from pydantic import BaseModel, ConfigDict, Field


class ToolCallFunctionOut(BaseModel):
    """工具调用的函数描述。"""

    name: str
    arguments: str


class ToolCallOut(BaseModel):
    """一次工具调用。"""

    id: str
    type: str
    function: ToolCallFunctionOut


class MessageOut(BaseModel):
    """会话消息。"""

    model_config = ConfigDict(extra="ignore")

    role: str = Field(description="消息角色：user / assistant / tool / system")
    content: str = ""
    tool_calls: list[ToolCallOut] | None = None
    tool_call_id: str | None = None
    tool_result: str | None = None


class HistoryPayload(BaseModel):
    """完整会话历史。"""

    total: int = Field(description="消息总条数")
    turns: list[MessageOut]


class SectionTokens(BaseModel):
    """上下文各分区占用的 token 估算值。"""

    system: int = 0
    summary: int = 0
    recent: int = 0
    tool: int = 0
    remaining: int = 0


class ToolDetail(BaseModel):
    """单个工具结果的裁剪对比信息。"""

    tool_call_id: str
    artifact_id: str | None = Field(default=None, description="原文落盘 ID，未裁剪时为 null")
    original_chars: int
    pruned_chars: int
    original_text: str
    pruned_text: str
    pruned: bool


class ContextComposition(BaseModel):
    """指定轮次下发给模型的上下文构成。"""

    turn: int
    budget: int
    message_count: int
    summary_used: bool
    summary_text: str | None = None
    sections: SectionTokens
    tools: list[ToolDetail]
