"""上下文压缩策略对比评测：暴力截断 vs ContextManager。

用法（默认只跑第 1 个问题，避免消耗 API 额度）：
    backend\\.venv\\Scripts\\python.exe backend/scripts/evaluate.py
    backend\\.venv\\Scripts\\python.exe backend/scripts/evaluate.py --limit 0   # 全量
"""

import argparse
import json
import re
import sys
from datetime import datetime
from pathlib import Path
from typing import TypedDict, cast

BACKEND_DIR: Path = Path(__file__).resolve().parents[1]
PROJECT_ROOT: Path = BACKEND_DIR.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.services.context_manager import (  # noqa: E402
    ContextManager,
    ChatMessage,
    estimate_messages_tokens,
)
from app.services.llm_client import LLMCallError, LLMClient  # noqa: E402

DATA_DIR: Path = BACKEND_DIR / "data"
CONVERSATION_FILE: Path = DATA_DIR / "long_conversation.json"
QUESTION_FILE: Path = DATA_DIR / "eval_questions.json"
REPORT_FILE: Path = PROJECT_ROOT / "evaluation_report.md"

TOKEN_BUDGET: int = 8000
MAX_CELL_CHARS: int = 300


class EvalQuestion(TypedDict):
    """单条评测问题。"""

    id: int
    question: str
    standard_answer: str


class EvalRow(TypedDict):
    """单个问题的对比结果。"""

    question: str
    standard_answer: str
    brute_answer: str
    brute_correct: bool
    compressed_answer: str
    compressed_correct: bool
    brute_dropped: int
    compressed_tokens: int


def load_json(path: Path) -> object:
    """读取 JSON 文件。"""
    return json.loads(path.read_text(encoding="utf-8"))


def normalize_history(history: list[ChatMessage]) -> list[ChatMessage]:
    """统一成模型可用的结构：tool 消息正文取 tool_result。"""
    normalized: list[ChatMessage] = []
    for message in history:
        if message.get("role") == "tool":
            normalized.append(
                ChatMessage(
                    role="tool",
                    content=message.get("tool_result") or message.get("content", ""),
                    tool_call_id=message.get("tool_call_id", ""),
                )
            )
        else:
            normalized.append(
                cast(ChatMessage, {k: v for k, v in message.items() if k != "tool_result"})
            )
    return normalized


def build_bruteforce_messages(
    history: list[ChatMessage],
    question: str,
    budget: int = TOKEN_BUDGET,
) -> tuple[list[ChatMessage], int]:
    """策略一：整体拼接后从最前面丢弃消息直到符合预算。

    返回（消息列表，丢弃条数）。截断后若首条是孤立的 tool 消息会继续丢弃，
    否则请求会因缺少对应的 assistant tool_calls 而报错。
    """
    normalized: list[ChatMessage] = normalize_history(history)
    question_message = ChatMessage(role="user", content=question)
    reserved: int = estimate_messages_tokens([question_message])

    costs: list[int] = [estimate_messages_tokens([message]) for message in normalized]
    total: int = sum(costs)
    dropped: int = 0
    while dropped < len(normalized) and total + reserved > budget:
        total -= costs[dropped]
        dropped += 1

    while dropped < len(normalized) and normalized[dropped].get("role") == "tool":
        dropped += 1

    return normalized[dropped:] + [question_message], dropped


def build_compressed_messages(
    manager: ContextManager,
    history: list[ChatMessage],
    question: str,
) -> tuple[list[ChatMessage], int]:
    """策略二：ContextManager 压缩后拼接当前问题。

    返回（消息列表，压缩后估算 token 数）。
    """
    result = manager.build_context(history)
    messages: list[ChatMessage] = result.messages + [ChatMessage(role="user", content=question)]
    return messages, estimate_messages_tokens(messages)


def keyword_list(standard_answer: str) -> list[str]:
    """从标准答案中提取判定关键词。

    优先取 URL / 英文单词 / 数字；若没有，则按中文断句符切分。
    """
    tokens: list[str] = re.findall(r"https?://\S+|[A-Za-z][\w.-]*|\d+(?:\.\d+)?", standard_answer)
    if tokens:
        return tokens
    parts: list[str] = [
        part.strip()
        for part in re.split(r"[：:，,；;、和与]", standard_answer)
        if len(part.strip()) >= 2
    ]
    return parts or [standard_answer.strip()]


def is_correct(answer: str, standard_answer: str) -> bool:
    """简单包含匹配：回答包含全部关键词即判定正确。"""
    normalized: str = re.sub(r"\s+", "", answer).lower()
    if not normalized:
        return False
    return all(
        re.sub(r"\s+", "", keyword).lower() in normalized
        for keyword in keyword_list(standard_answer)
    )


def ask_llm(client: LLMClient, messages: list[ChatMessage]) -> str:
    """调用模型获取回答，失败时返回错误信息而不中断评测。"""
    try:
        result = client.chat(messages)
    except LLMCallError as exc:
        return f"调用失败：{exc}"
    return result["content"].strip() or "（模型未返回内容）"


def escape_cell(text: str, limit: int = MAX_CELL_CHARS) -> str:
    """将回答压成适合放进 Markdown 表格的单行文本。"""
    compact: str = re.sub(r"\s+", " ", text).replace("|", "\\|").strip()
    if len(compact) > limit:
        return compact[:limit] + "…（已截断）"
    return compact


def render_report(rows: list[EvalRow], limit: int) -> str:
    """生成 Markdown 报告。"""
    brute_hits: int = sum(1 for row in rows if row["brute_correct"])
    compressed_hits: int = sum(1 for row in rows if row["compressed_correct"])
    total: int = len(rows)
    dropped_values: list[int] = [row["brute_dropped"] for row in rows]
    token_values: list[int] = [row["compressed_tokens"] for row in rows]

    def _range(values: list[int]) -> str:
        if not values:
            return "0"
        low, high = min(values), max(values)
        return str(low) if low == high else f"{low}~{high}"

    lines: list[str] = [
        "# 上下文压缩策略评测报告",
        "",
        f"- 生成时间：{datetime.now():%Y-%m-%d %H:%M:%S}",
        f"- 评测问题数：{total}（`--limit {limit}`，0 表示全量）",
        f"- Token 预算：{TOKEN_BUDGET}（cl100k_base 估算，Qwen 实际有 ±10% 误差）",
        f"- 策略一（暴力截断）：丢弃最前面 {_range(dropped_values)} 条消息，仅保留最新对话",
        f"- 策略二（ContextManager）：裁剪工具结果 + 摘要早期对话，每次约 {_range(token_values)} token",
        f"- 命中率：暴力截断 {brute_hits}/{total}，压缩策略 {compressed_hits}/{total}",
        "",
        "| 问题 | 标准答案 | 暴力截断回答 | 截断是否准确 | 压缩策略回答 | 压缩是否准确 |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for row in rows:
        lines.append(
            "| {question} | {standard} | {brute} | {brute_ok} | {compressed} | {compressed_ok} |".format(
                question=escape_cell(row["question"]),
                standard=escape_cell(row["standard_answer"]),
                brute=escape_cell(row["brute_answer"]),
                brute_ok="命中" if row["brute_correct"] else "未命中",
                compressed=escape_cell(row["compressed_answer"]),
                compressed_ok="命中" if row["compressed_correct"] else "未命中",
            )
        )

    lines.extend(
        [
            "",
            "## 判定规则",
            "",
            "自动打分采用关键词包含匹配：优先提取标准答案中的 URL / 英文单词 / 数字，"
            "若没有则按中文断句符切分；回答包含全部关键词即判定“命中”。"
            "该规则偏严格，可能出现漏判，最终结论建议结合人工复核。",
            "",
        ]
    )
    return "\n".join(lines)


def main() -> None:
    """执行评测并写出报告。"""
    parser = argparse.ArgumentParser(description="对比暴力截断与上下文压缩的回答质量")
    parser.add_argument(
        "--limit",
        type=int,
        default=1,
        help="评测问题数量，默认 1；传 0 表示全量",
    )
    args = parser.parse_args()

    history: list[ChatMessage] = cast(
        list[ChatMessage], load_json(CONVERSATION_FILE)
    )
    questions: list[EvalQuestion] = cast(list[EvalQuestion], load_json(QUESTION_FILE))
    selected: list[EvalQuestion] = questions if args.limit == 0 else questions[: args.limit]

    manager = ContextManager(total_budget=TOKEN_BUDGET)
    client = LLMClient()

    rows: list[EvalRow] = []
    for index, item in enumerate(selected, start=1):
        print(f"[{index}/{len(selected)}] 评测问题 {item['id']}：{item['question']}")

        brute_messages, dropped = build_bruteforce_messages(history, item["question"])
        compressed_messages, compressed_tokens = build_compressed_messages(
            manager, history, item["question"]
        )
        print(f"  暴力截断：丢弃 {dropped} 条，剩余约 {estimate_messages_tokens(brute_messages)} token")
        print(f"  压缩策略：共 {len(compressed_messages)} 条，约 {compressed_tokens} token")

        brute_answer: str = ask_llm(client, brute_messages)
        print("  暴力截断回答完成")
        compressed_answer: str = ask_llm(client, compressed_messages)
        print("  压缩策略回答完成")

        rows.append(
            EvalRow(
                question=item["question"],
                standard_answer=item["standard_answer"],
                brute_answer=brute_answer,
                brute_correct=is_correct(brute_answer, item["standard_answer"]),
                compressed_answer=compressed_answer,
                compressed_correct=is_correct(compressed_answer, item["standard_answer"]),
                brute_dropped=dropped,
                compressed_tokens=compressed_tokens,
            )
        )

    report: str = render_report(rows, limit=args.limit)
    REPORT_FILE.write_text(report, encoding="utf-8")
    print(f"\n报告已写入：{REPORT_FILE}")


if __name__ == "__main__":
    main()
