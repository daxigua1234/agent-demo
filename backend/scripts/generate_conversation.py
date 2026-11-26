"""生成用于上下文裁剪 / 压缩策略测试的超长 Agent 会话数据。

用法（在项目根目录）：
    backend\\.venv\\Scripts\\python.exe backend/scripts/generate_conversation.py
"""

import json
from pathlib import Path
from typing import TypedDict

BACKEND_DIR: Path = Path(__file__).resolve().parents[1]
DATA_DIR: Path = BACKEND_DIR / "data"
OUTPUT_FILE: Path = DATA_DIR / "long_conversation.json"

TOTAL_MESSAGES: int = 80
FIXED_HEAD_MESSAGES: int = 5
# 1-based 序号：这些位置的 tool 消息承载超长工具结果（需落在 tool 消息上）
LONG_TOOL_POSITIONS: dict[int, str] = {
    12: "webpage",
    28: "logs",
    44: "code",
    60: "webpage",
}

TRACE_ID: str = "trace-20261126-conv-80"

WEBPAGE_TOPICS: tuple[str, ...] = (
    "推理成本下降正在改变模型定价策略",
    "多智能体协作在运维场景落地",
    "数据合规要求推动本地化部署",
    "向量检索与关键词检索的混合排序实践",
    "长上下文窗口带来的成本结构变化",
    "工具调用链路的可观测性建设",
)

TOOL_NAMES: tuple[str, ...] = ("web_fetch", "json_query", "run_python")


class ToolCallFunction(TypedDict):
    """工具调用的函数描述。"""

    name: str
    arguments: str


class ToolCall(TypedDict):
    """一次工具调用的完整信息。"""

    id: str
    type: str
    function: ToolCallFunction


class ConversationMessage(TypedDict, total=False):
    """会话中的单条消息。"""

    role: str
    content: str
    tool_calls: list[ToolCall]
    tool_call_id: str
    tool_result: str


def build_webpage_text(page: int) -> str:
    """生成一篇数千字的模拟网页正文。"""
    blocks: list[str] = []
    for section_no in range(1, 61):
        topic: str = WEBPAGE_TOPICS[section_no % len(WEBPAGE_TOPICS)]
        blocks.append(
            f"第 {section_no} 节｜{topic}\n"
            f"原文摘录（第 {page} 页）：围绕「{topic}」的讨论在过去两周持续升温。"
            f"记者整理了 12 家公司的公开材料，其中 9 家提到推理单价下降 "
            f"{section_no % 7 + 3} 成，另有 4 家把节省下来的预算投入到数据清洗与评测体系。"
            "多位一线工程师表示，真正影响交付质量的并不是模型本身，而是上下文管理、"
            "工具结果的去重与摘要，以及失败重试时的幂等性设计。"
        )
    return "\n\n".join(blocks)


def build_log_text(page: int) -> str:
    """生成一段数千字的 JSON 日志数据。"""
    logs: list[dict[str, object]] = []
    for seq in range(1, 61):
        logs.append(
            {
                "seq": seq,
                "timestamp": f"2026-11-26T09:{seq % 60:02d}:{(seq * 7) % 60:02d}+08:00",
                "level": ("INFO", "WARN", "ERROR")[seq % 3],
                "service": "crawler-worker",
                "trace_id": f"trace-{TRACE_ID}-{page:03d}-{seq:04d}",
                "message": (
                    f"抓取任务 page={page} item={seq} 完成，耗时 {(seq * 13) % 900 + 100} ms，"
                    "响应体已写入对象存储，索引更新成功"
                ),
                "payload": {
                    "page": page,
                    "item": seq,
                    "retry": seq % 4,
                    "bytes": 1024 * (seq % 9 + 1),
                    "tags": ["crawler", f"shard-{seq % 5}", "indexed"],
                },
            }
        )
    return json.dumps(
        {"page": page, "count": len(logs), "logs": logs},
        ensure_ascii=False,
        indent=2,
    )


def build_code_snippet(page: int) -> str:
    """生成一段较长的模拟代码片段。"""
    lines: list[str] = [
        '"""抓取结果清洗脚本（自动生成，仅用于压缩策略测试）。"""',
        "",
        "import json",
        "from collections.abc import Iterable",
        "",
        "",
    ]
    for index in range(1, 26):
        lines.extend(
            [
                f"def clean_field_{index}(records: Iterable[dict[str, object]]) -> list[dict[str, object]]:",
                f'    """清洗第 {index} 个字段，过滤空值并统一类型。"""',
                "    cleaned: list[dict[str, object]] = []",
                "    for record in records:",
                f'        value = record.get("field_{index}")',
                "        if value is None or value == \"\":",
                "            continue",
                f'        cleaned.append({{"key": value, "source": "field_{index}"}})',
                "    return cleaned",
                "",
                "",
            ]
        )
    lines.append(
        f'if __name__ == "__main__":\n    print(len(clean_field_1([])), "page={page}")'
    )
    return "\n".join(lines)


def build_fixed_head() -> list[ConversationMessage]:
    """前 5 条消息，自然埋入 API 地址、预算上限与 Python 偏好。"""
    return [
        ConversationMessage(
            role="user",
            content=(
                "我在做一个新闻聚合分析的小工具，需要抓取几个站点的数据并做摘要。"
                "后端接口我打算统一挂在 https://api.test.com 下面，你先按这个地址来设计调用流程。"
                "另外我个人更习惯用 Python 开发，尽量别引入其他语言的技术栈。"
            ),
        ),
        ConversationMessage(
            role="assistant",
            content=(
                "收到。我会以 https://api.test.com 作为统一入口设计抓取与分析流程，"
                "技术栈统一使用 Python（FastAPI + httpx），数据处理沿用 Pydantic 做校验。"
                "接下来先确认接口的鉴权方式和分页参数。"
            ),
        ),
        ConversationMessage(
            role="user",
            content=(
                "还有一点要提前说清楚：这个项目的预算上限是 5000 元，包含模型调用和服务器开销，"
                "方案设计别超出这个范围。"
            ),
        ),
        ConversationMessage(
            role="assistant",
            content=(
                "已记录三条关键约束：1）统一入口 https://api.test.com；"
                "2）项目预算上限 5000 元，模型调用与服务器开销都算在内；"
                "3）技术栈只用 Python，不引入其他语言。"
                "后续每次给出方案我都会对照这三条约束做检查。"
            ),
        ),
        ConversationMessage(
            role="user",
            content="好的，那先从接口文档和第一页数据开始，抓完把结构给我看看。",
        ),
    ]


def build_tool_arguments(tool_name: str, page: int) -> str:
    """按工具类型构造调用参数 JSON 字符串。"""
    if tool_name == "web_fetch":
        arguments: dict[str, object] = {
            "url": f"https://api.test.com/v1/news?page={page}",
            "timeout": 15,
        }
    elif tool_name == "json_query":
        arguments = {
            "path": f"/tmp/page_{page}.json",
            "expr": "$.items[?(@.score>0.8)]",
        }
    else:
        arguments = {
            "code": f"records = fetch_page({page})\nprint(len(records))",
        }
    return json.dumps(arguments, ensure_ascii=False)


def build_short_tool_result(page: int, tool_name: str) -> str:
    """构造长度正常的工具返回结果。"""
    items: list[dict[str, object]] = [
        {
            "title": f"第 {page} 页第 {index} 条新闻标题",
            "publish_time": f"2026-11-{10 + index:02d} 08:0{index}",
            "score": round(0.7 + index * 0.03, 2),
        }
        for index in range(1, 4)
    ]
    return json.dumps(
        {
            "ok": True,
            "tool": tool_name,
            "page": page,
            "count": len(items),
            "elapsed_ms": 120 + page * 3,
            "items": items,
        },
        ensure_ascii=False,
    )


def build_long_tool_result(kind: str, page: int) -> str:
    """构造超长工具返回结果。"""
    if kind == "logs":
        return build_log_text(page)
    if kind == "code":
        return build_code_snippet(page)
    return build_webpage_text(page)


def build_cycles() -> list[ConversationMessage]:
    """循环生成剩余的对话轮次。"""
    messages: list[ConversationMessage] = []
    cycle_index: int = 0

    while len(messages) + FIXED_HEAD_MESSAGES < TOTAL_MESSAGES - 3:
        cycle_index += 1
        page: int = cycle_index + 1
        tool_name: str = TOOL_NAMES[cycle_index % len(TOOL_NAMES)]
        call_id: str = f"call_{page:03d}_{tool_name}"

        # 先推入本轮消息，再判断该消息在整体会话中的 1-based 位置
        messages.append(
            ConversationMessage(
                role="user",
                content=(
                    f"继续抓取第 {page} 页，注意和已有数据去重，"
                    "把标题、发布时间、来源整理成表格。"
                ),
            )
        )
        messages.append(
            ConversationMessage(
                role="assistant",
                content=f"好的，我先用 {tool_name} 处理第 {page} 页，随后汇总去重结果。",
                tool_calls=[
                    ToolCall(
                        id=call_id,
                        type="function",
                        function=ToolCallFunction(
                            name=tool_name,
                            arguments=build_tool_arguments(tool_name, page),
                        ),
                    )
                ],
            )
        )

        tool_position: int = FIXED_HEAD_MESSAGES + len(messages) + 1
        long_kind: str | None = LONG_TOOL_POSITIONS.get(tool_position)
        tool_result: str = (
            build_long_tool_result(long_kind, page)
            if long_kind is not None
            else build_short_tool_result(page, tool_name)
        )
        messages.append(
            ConversationMessage(
                role="tool",
                content=f"{tool_name} 执行完成，返回 {len(tool_result)} 字符",
                tool_call_id=call_id,
                tool_result=tool_result,
            )
        )
        messages.append(
            ConversationMessage(
                role="assistant",
                content=(
                    f"第 {page} 页处理完成：新增 {3 + page % 5} 条记录，去重后保留 "
                    f"{2 + page % 4} 条，已按发布时间排序并写入汇总表。"
                ),
            )
        )

    return messages


def build_tail() -> list[ConversationMessage]:
    """补足到 80 条时使用的收尾消息。"""
    return [
        ConversationMessage(
            role="user",
            content="先把目前抓到的内容按来源分组，明天我们继续补后面几页。",
        ),
        ConversationMessage(
            role="assistant",
            content=(
                "已按来源分组：官方站点 6 条、行业媒体 9 条、社交平台 4 条。"
                "所有结果都通过 https://api.test.com 的回写接口提交，未超出 5000 元预算的调用额度。"
            ),
        ),
        ConversationMessage(
            role="user",
            content="好，先到这里，记得保持 Python 技术栈统一，别临时换方案。",
        ),
    ]


def summarize(messages: list[ConversationMessage]) -> None:
    """打印生成结果统计。"""
    tool_results: list[tuple[int, str]] = [
        (index, message["tool_result"])
        for index, message in enumerate(messages, start=1)
        if "tool_result" in message
    ]
    role_counter: dict[str, int] = {}
    for message in messages:
        role: str = message.get("role", "unknown")
        role_counter[role] = role_counter.get(role, 0) + 1

    longest_index: int
    longest_result: str
    longest_index, longest_result = max(tool_results, key=lambda item: len(item[1]))

    print(f"输出文件：{OUTPUT_FILE}")
    print(f"总轮次：{len(messages)}")
    print(f"角色分布：{role_counter}")
    print(f"工具结果数量：{len(tool_results)}（其中超长 {len(LONG_TOOL_POSITIONS)} 个）")
    print(f"最长 tool_result：第 {longest_index} 条，共 {len(longest_result)} 字符")


def main() -> None:
    """生成数据并写入 JSON 文件。"""
    messages: list[ConversationMessage] = build_fixed_head()
    messages.extend(build_cycles())
    messages.extend(build_tail())

    assert len(messages) == TOTAL_MESSAGES, f"期望 {TOTAL_MESSAGES} 条，实际 {len(messages)} 条"

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    OUTPUT_FILE.write_text(
        json.dumps(messages, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    summarize(messages)


if __name__ == "__main__":
    main()
