"""上下文管理器：按 token 预算为长会话组装发给模型的消息列表。

Token 估算说明：本模块统一使用 tiktoken 的 cl100k_base 编码估算 token
（见 app/services/token_utils.py）。Qwen 实际 tokenizer 与该编码不同，
估算值约有 ±10% 的误差，因此预算分配时按 TOKEN_SAFETY_FACTOR 预留安全余量，
所有阈值（如 2000 token）都应理解为“估算值”。

压缩触发条件：工具结果裁剪完成后，若合并后的总 token 仍超过 total_budget，
且存在早期对话，则对早期对话做摘要；已摘要过的会话在冷却窗口内只复用缓存，
直到新增消息再次撑爆预算才重新压缩。
"""

import hashlib
import logging
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TypedDict, cast

from openai.types.chat import ChatCompletionMessageParam

from app.core.config import BACKEND_DIR
from app.services.llm_client import LLMCallError, LLMClient
from app.services.token_utils import MESSAGE_OVERHEAD_TOKENS, count_tokens

logger = logging.getLogger(__name__)

DEFAULT_TOKEN_BUDGET: int = 8000
# 预算安全系数：抵消 cl100k_base 与 Qwen tokenizer 的 ±10% 误差
TOKEN_SAFETY_FACTOR: float = 0.95

# 分区比例：System Prompt 10% / 工具结果 40% / 近期对话 30% / 早期摘要 20%
BUDGET_RATIOS: dict[str, float] = {
    "system": 0.10,
    "tool": 0.40,
    "recent": 0.30,
    "summary": 0.20,
}

TOOL_RESULT_MAX_TOKENS: int = 2000
TOOL_KEEP_HEAD_CHARS: int = 500
TOOL_KEEP_TAIL_CHARS: int = 500
EARLY_HISTORY_TURNS: int = 20
COMPRESSION_COOLDOWN_MESSAGES: int = 6
MIN_RECENT_MESSAGES: int = 2
FALLBACK_SUMMARY_MAX_CHARS: int = 1200

DEFAULT_ARTIFACT_DIR: Path = BACKEND_DIR / "data" / "artifacts"
ARTIFACT_PLACEHOLDER: str = "[原文过长已裁剪，请调用 read_artifact(id) 获取，ID: {artifact_id}]"

SUMMARY_INSTRUCTION: str = (
    "你是会话历史压缩器。请把下面的早期对话压缩成一份高密度摘要，必须保留：\n"
    "1. 用户的原始目标；\n"
    "2. 已经确定的约束与决定（例如 API 地址、预算上限、技术栈等）；\n"
    "3. 尚未完成的待办事项；\n"
    "4. 已经调用过的工具及其结论。\n"
    "要求：只输出摘要正文，不要寒暄；不得编造对话中未出现的信息；"
    "关键数字、URL、专有名词必须原样保留。"
)

FALLBACK_KEYWORDS: tuple[str, ...] = (
    "https://",
    "预算",
    "金额",
    "约束",
    "决定",
    "待办",
    "目标",
    "接口",
    "Python",
)


class ToolCallFunction(TypedDict):
    """工具调用的函数描述。"""

    name: str
    arguments: str


class ToolCall(TypedDict):
    """一次工具调用的完整信息。"""

    id: str
    type: str
    function: ToolCallFunction


class ChatMessage(TypedDict, total=False):
    """会话消息。tool 消息可能同时带 content 与 tool_result。"""

    role: str
    content: str
    tool_calls: list[ToolCall]
    tool_call_id: str
    tool_result: str


@dataclass(frozen=True)
class BudgetPlan:
    """各分区可用 token 数。"""

    total: int
    system: int
    tool: int
    recent: int
    summary: int


@dataclass
class ContextStats:
    """一次上下文组装的可观测信息，便于评测与排查。"""

    plan: BudgetPlan
    total_tokens_before: int
    total_tokens_after: int
    pruned_tool_count: int
    summary_used: bool
    summary_from_cache: bool
    summary_degraded: bool
    early_messages_dropped: int


@dataclass(frozen=True)
class ContextResult:
    """本次实际发给模型的消息列表。"""

    messages: list[ChatMessage]
    stats: ContextStats


def allocate_budget(
    total_tokens: int,
    ratios: dict[str, float] | None = None,
) -> BudgetPlan:
    """按比例计算各分区可用 token 数（独立于其他逻辑，便于单测）。"""
    if total_tokens <= 0:
        raise ValueError("total_tokens 必须为正整数")

    plan_ratios: dict[str, float] = ratios if ratios is not None else BUDGET_RATIOS
    missing: list[str] = sorted({"system", "tool", "recent", "summary"} - set(plan_ratios))
    if missing:
        raise ValueError(f"分区比例缺少键：{missing}")

    # 预留安全余量后再按比例切分，避免估算误差导致整体超预算
    usable: int = int(total_tokens * TOKEN_SAFETY_FACTOR)
    return BudgetPlan(
        total=total_tokens,
        system=int(usable * plan_ratios["system"]),
        tool=int(usable * plan_ratios["tool"]),
        recent=int(usable * plan_ratios["recent"]),
        summary=int(usable * plan_ratios["summary"]),
    )


def estimate_messages_tokens(messages: Sequence[ChatMessage], model: str = "") -> int:
    """估算一组消息的 token 数（含每条消息的固定开销）。"""
    total: int = 0
    for message in messages:
        total += MESSAGE_OVERHEAD_TOKENS + count_tokens(message.get("content", ""), model)
        for call in message.get("tool_calls", []):
            total += MESSAGE_OVERHEAD_TOKENS
            total += count_tokens(call["function"]["name"], model)
            total += count_tokens(call["function"]["arguments"], model)
    return total


class ArtifactStore:
    """工具结果原文的本地存储，落盘到 backend/data/artifacts/<id>.txt。"""

    def __init__(self, directory: Path | None = None) -> None:
        self.directory: Path = directory if directory is not None else DEFAULT_ARTIFACT_DIR
        self._ensured: bool = False

    def _ensure_directory(self) -> None:
        """首次写入时才创建目录，避免 import 阶段产生副作用。"""
        if not self._ensured:
            self.directory.mkdir(parents=True, exist_ok=True)
            self._ensured = True

    def save(self, text: str) -> str:
        """按内容哈希生成稳定 ID 并保存原文，重复内容不会重复写文件。"""
        self._ensure_directory()
        digest: str = hashlib.sha1(text.encode("utf-8")).hexdigest()[:12]
        artifact_id: str = f"art_{digest}"
        path: Path = self.directory / f"{artifact_id}.txt"
        if not path.exists():
            path.write_text(text, encoding="utf-8")
        return artifact_id

    def load(self, artifact_id: str) -> str:
        """按 ID 读回原文。"""
        path: Path = self.directory / f"{artifact_id}.txt"
        if not path.is_file():
            raise FileNotFoundError(f"未找到 artifact：{artifact_id}（路径：{path}）")
        return path.read_text(encoding="utf-8")


_DEFAULT_STORE: ArtifactStore | None = None


def _get_default_store() -> ArtifactStore:
    """惰性创建模块级默认存储。"""
    global _DEFAULT_STORE
    if _DEFAULT_STORE is None:
        _DEFAULT_STORE = ArtifactStore()
    return _DEFAULT_STORE


def read_artifact(artifact_id: str) -> str:
    """虚拟的原文取回函数，供模型在裁剪后按 ID 读取完整工具结果。"""
    return _get_default_store().load(artifact_id)


def _shrink_text(text: str, artifact_id: str) -> str:
    """保留首尾片段，中间用占位符替换，并提示模型按 ID 取回原文。"""
    head: str = text[:TOOL_KEEP_HEAD_CHARS]
    tail: str = text[-TOOL_KEEP_TAIL_CHARS:]
    placeholder: str = ARTIFACT_PLACEHOLDER.format(artifact_id=artifact_id)
    return f"{head}\n\n{placeholder}\n\n{tail}"


def prune_tool_results(
    messages: Sequence[ChatMessage],
    *,
    budget_tokens: int,
    store: ArtifactStore,
    max_tokens: int = TOOL_RESULT_MAX_TOKENS,
) -> tuple[list[ChatMessage], int]:
    """裁剪过长的工具结果。

    两轮处理：
    1. 单条估算超过 max_tokens 的 tool 消息，原文落盘后替换为首尾片段 + 占位符；
    2. 若工具分区总量仍超过 budget_tokens，则按体积从大到小继续裁剪剩余消息。
    返回（处理后的消息列表，被裁剪的条数）。
    """
    working: list[ChatMessage] = [cast(ChatMessage, dict(message)) for message in messages]
    tool_positions: list[int] = [
        index for index, message in enumerate(working) if message.get("role") == "tool"
    ]
    shrunk: set[int] = set()

    def shrink(position: int) -> bool:
        text: str = working[position].get("content", "")
        # 文本本身不够长时，首尾保留会重复内容，反而变大，直接跳过
        if len(text) <= TOOL_KEEP_HEAD_CHARS + TOOL_KEEP_TAIL_CHARS:
            return False
        artifact_id: str = store.save(text)
        working[position]["content"] = _shrink_text(text, artifact_id)
        shrunk.add(position)
        return True

    # 第一轮：处理单条超阈值的工具结果
    for position in tool_positions:
        if count_tokens(working[position].get("content", "")) > max_tokens:
            shrink(position)

    # 第二轮：工具分区总量仍超预算时，优先裁剪最大的结果
    def tool_tokens() -> int:
        return sum(count_tokens(working[pos].get("content", "")) for pos in tool_positions)

    for position in sorted(
        tool_positions,
        key=lambda pos: -count_tokens(working[pos].get("content", "")),
    ):
        if tool_tokens() <= budget_tokens:
            break
        if position not in shrunk:
            shrink(position)

    return working, len(shrunk)


def build_summary_messages(
    early: Sequence[ChatMessage],
    previous_summary: str | None = None,
) -> list[ChatCompletionMessageParam]:
    """构造摘要请求：system 给出硬性保留项，user 提供待压缩的对话文本。"""
    transcript_lines: list[str] = []
    for message in early:
        role: str = message.get("role", "unknown")
        content: str = message.get("content", "")
        if role == "assistant" and message.get("tool_calls"):
            tool_names: str = ", ".join(
                call["function"]["name"] for call in message["tool_calls"]
            )
            content = f"{content}（调用工具：{tool_names}）"
        transcript_lines.append(f"[{role}] {content}")

    user_parts: list[str] = []
    if previous_summary is not None:
        user_parts.append(f"已有摘要（需要与新内容合并，不要丢弃其中的关键约束）：\n{previous_summary}")
    user_parts.append("待压缩的早期对话：\n" + "\n".join(transcript_lines))

    return cast(
        list[ChatCompletionMessageParam],
        [
            {"role": "system", "content": SUMMARY_INSTRUCTION},
            {"role": "user", "content": "\n\n".join(user_parts)},
        ],
    )


def _truncate(text: str, limit: int) -> str:
    """按字符数截断，用于降级摘要控制长度。"""
    return text if len(text) <= limit else text[:limit] + "…"


def _fallback_summary(early: Sequence[ChatMessage]) -> str:
    """LLM 不可用时的规则化摘要：保留首条诉求、约束关键词句与工具结论。"""
    lines: list[str] = ["【本地降级摘要】LLM 摘要不可用，以下为规则提取结果："]
    if early:
        lines.append(f"- 用户初始诉求：{_truncate(early[0].get('content', ''), 200)}")

    seen: set[str] = set()
    for message in early:
        content: str = message.get("content", "")
        if message.get("role") == "tool":
            snippet: str = (
                f"- 工具调用 {message.get('tool_call_id', 'unknown')} 已返回："
                f"{_truncate(content, 120)}"
            )
        elif any(keyword in content for keyword in FALLBACK_KEYWORDS):
            snippet = f"- [{message.get('role', 'unknown')}] {_truncate(content, 160)}"
        else:
            continue
        if snippet in seen:
            continue
        seen.add(snippet)
        lines.append(snippet)

    return _truncate("\n".join(lines), FALLBACK_SUMMARY_MAX_CHARS)


def _prepare_for_model(history: Sequence[ChatMessage]) -> list[ChatMessage]:
    """统一成发给模型的结构：tool 消息的正文取 tool_result。"""
    prepared: list[ChatMessage] = []
    for message in history:
        if message.get("role") == "tool":
            prepared.append(
                ChatMessage(
                    role="tool",
                    content=message.get("tool_result") or message.get("content", ""),
                    tool_call_id=message.get("tool_call_id", ""),
                )
            )
        else:
            prepared.append(
                cast(ChatMessage, {k: v for k, v in message.items() if k != "tool_result"})
            )
    return prepared


class ContextManager:
    """按 token 预算裁剪长会话，输出本次真正发给模型的消息列表。

    策略：
    1. 分区预算：system 10% / 工具结果 40% / 近期对话 30% / 早期摘要 20%；
    2. 工具结果裁剪：单条超过 2000 token 时保留首尾各 500 字符，原文落盘；
    3. 早期对话摘要：裁剪后仍超预算时，把早期对话交给 LLM 压缩；
    4. 压缩缓存：摘要结果缓存在实例上，冷却窗口内只复用、不重复调用 LLM。

    压缩触发条件：
    - 首次：裁剪后的总 token > total_budget 且存在早期对话；
    - 再次：早期窗口中出现尚未被摘要覆盖的消息（这些消息即将被丢弃），
      且距上次压缩已新增至少 cooldown_messages 条消息（避免每轮都调用 LLM）。

    Token 估算基于 tiktoken cl100k_base，与 Qwen 实际 tokenizer 存在约 ±10% 误差；
    预算已按 TOKEN_SAFETY_FACTOR（0.95）预留余量。
    """

    def __init__(
        self,
        total_budget: int = DEFAULT_TOKEN_BUDGET,
        *,
        ratios: dict[str, float] | None = None,
        llm_client: LLMClient | None = None,
        artifact_store: ArtifactStore | None = None,
        early_turns: int = EARLY_HISTORY_TURNS,
        cooldown_messages: int = COMPRESSION_COOLDOWN_MESSAGES,
    ) -> None:
        self.total_budget: int = total_budget
        self.ratios: dict[str, float] = ratios if ratios is not None else dict(BUDGET_RATIOS)
        self.llm_client: LLMClient = llm_client if llm_client is not None else LLMClient()
        self.artifact_store: ArtifactStore = (
            artifact_store if artifact_store is not None else ArtifactStore()
        )
        self.early_turns: int = early_turns
        self.cooldown_messages: int = cooldown_messages

        # 压缩缓存：摘要正文、摘要是否降级、已覆盖到的消息下标、压缩时的历史长度
        self._summary: str | None = None
        self._summary_degraded: bool = False
        self._compressed_upto: int = 0
        self._last_compress_len: int = 0

    @property
    def summary(self) -> str | None:
        """当前缓存的早期对话摘要，便于外部展示与调试。"""
        return self._summary

    def build_context(
        self,
        history: list[ChatMessage],
        force_summary: bool = False,
    ) -> ContextResult:
        """组装本次发送给模型的消息列表。

        force_summary=True 时跳过预算与冷却判断，强制对早期对话执行一次摘要，
        供演示 / 调试使用。
        """
        plan: BudgetPlan = allocate_budget(self.total_budget, self.ratios)

        prepared: list[ChatMessage] = _prepare_for_model(history)
        tokens_before: int = estimate_messages_tokens(prepared)

        # 1. 工具结果裁剪
        pruned, pruned_count = prune_tool_results(
            prepared,
            budget_tokens=plan.tool,
            store=self.artifact_store,
        )

        # 2. 切分 system / 对话，并按近期预算从后往前取近期窗口
        system_messages: list[ChatMessage] = [
            message for message in pruned if message.get("role") == "system"
        ]
        dialogue: list[ChatMessage] = [
            message for message in pruned if message.get("role") != "system"
        ]
        early, recent = self._split_history(dialogue, plan)

        base_tokens: int = (
            estimate_messages_tokens(system_messages) + estimate_messages_tokens(dialogue)
        )

        summary_used: bool = False
        summary_from_cache: bool = False

        # 3. 判断是否需要压缩早期对话
        if self._summary is None:
            if (base_tokens > plan.total or force_summary) and early:
                self._summary = self._summarize(early, previous_summary=None)
                self._compressed_upto = len(early)
                self._last_compress_len = len(dialogue)
                summary_used = True
        else:
            # 早期窗口随历史增长而扩大，超出已摘要覆盖范围的消息若不复压就会被静默丢弃
            has_uncovered: bool = len(early) > self._compressed_upto
            if force_summary or (has_uncovered and self._should_recompress(len(dialogue))):
                # 只把“尚未覆盖的早期消息”连同旧摘要一起合并，控制调用成本
                new_early: list[ChatMessage] = early[self._compressed_upto :]
                self._summary = self._summarize(
                    new_early if new_early else early,
                    previous_summary=self._summary,
                )
                self._compressed_upto = len(early)
                self._last_compress_len = len(dialogue)
                summary_used = True
            else:
                summary_from_cache = True

        # 4. 组装输出：system → 历史摘要 → 近期对话
        output: list[ChatMessage] = list(system_messages)
        if self._summary is not None:
            output.append(
                ChatMessage(role="system", content=f"【历史摘要】\n{self._summary}")
            )
            output.extend(recent)
        else:
            output.extend(dialogue)

        output_tokens: int = estimate_messages_tokens(output)
        if output_tokens > plan.total:
            logger.warning(
                "上下文仍超出预算：budget=%s, estimated=%s", plan.total, output_tokens
            )

        stats = ContextStats(
            plan=plan,
            total_tokens_before=tokens_before,
            total_tokens_after=output_tokens,
            pruned_tool_count=pruned_count,
            summary_used=summary_used,
            summary_from_cache=summary_from_cache,
            summary_degraded=self._summary_degraded,
            early_messages_dropped=len(early) if self._summary is not None else 0,
        )
        return ContextResult(messages=output, stats=stats)

    def _split_history(
        self,
        dialogue: list[ChatMessage],
        plan: BudgetPlan,
    ) -> tuple[list[ChatMessage], list[ChatMessage]]:
        """按近期分区预算从末尾倒序取近期窗口，其余归入早期对话。"""
        recent: list[ChatMessage] = []
        used: int = 0
        for message in reversed(dialogue):
            cost: int = estimate_messages_tokens([message])
            if len(recent) >= MIN_RECENT_MESSAGES and used + cost > plan.recent:
                break
            recent.insert(0, message)
            used += cost

        # 早期对话至少保留 early_turns 条（不影响本轮新消息），避免窗口抖动
        keep_early: int = min(self.early_turns, max(0, len(dialogue) - MIN_RECENT_MESSAGES))
        if len(dialogue) - len(recent) < keep_early:
            recent = dialogue[keep_early:]

        early: list[ChatMessage] = dialogue[: len(dialogue) - len(recent)]
        return early, recent

    def _should_recompress(self, history_len: int) -> bool:
        """冷却判断：距上次压缩新增消息数达到阈值才允许再次调用 LLM。"""
        if self._last_compress_len == 0:
            return True
        return history_len - self._last_compress_len >= self.cooldown_messages

    def _summarize(
        self,
        early: Sequence[ChatMessage],
        previous_summary: str | None,
    ) -> str:
        """调用 LLM 生成摘要；失败时降级为规则化摘要，保证流程不中断。"""
        try:
            result = self.llm_client.chat(build_summary_messages(early, previous_summary))
            summary: str = result["content"].strip()
            if not summary:
                raise LLMCallError("摘要结果为空")
            self._summary_degraded = False
            return summary
        except LLMCallError as exc:
            logger.warning("LLM 摘要失败，降级为本地规则摘要：%s", exc)
            self._summary_degraded = True
            parts: list[str] = []
            if previous_summary is not None:
                parts.append(previous_summary)
            parts.append(_fallback_summary(early))
            return _truncate("\n".join(parts), FALLBACK_SUMMARY_MAX_CHARS)
