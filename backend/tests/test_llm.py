"""基础设施冒烟测试：token 计算 + LLM 调用。

用法（在 backend/test 目录下）：
    python test_llm.py
"""

import sys
from pathlib import Path

# 允许直接以脚本方式运行：把 backend 目录加入模块搜索路径
BACKEND_DIR: Path = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from openai.types.chat import ChatCompletionMessageParam  # noqa: E402

from app.services.llm_client import LLMCallError, LLMClient, estimate_cost  # noqa: E402
from app.services.token_utils import count_tokens  # noqa: E402

SAMPLE_TEXT: str = "你好，请自我介绍一下"
QUESTION: str = "9.9和9.11哪个大？"


def check_token_utils() -> int:
    """打印样例文本的 token 数。"""
    print("=" * 20 + " 1. token 统计 " + "=" * 20)
    token_count: int = count_tokens(SAMPLE_TEXT)
    print(f"文本：{SAMPLE_TEXT}")
    print(f"token 数：{token_count}")
    return token_count


def check_llm_client() -> None:
    """调用一次真实的 LLM 请求并打印聚合结果与预估费用。"""
    print("=" * 20 + " 2. LLM 调用 " + "=" * 20)
    client = LLMClient()
    print(f"模型：{client.model}")
    print(f"问题：{QUESTION}")

    messages: list[ChatCompletionMessageParam] = [
        {"role": "user", "content": QUESTION}
    ]

    try:
        result = client.chat(messages)
    except LLMCallError as exc:
        print(f"调用失败：{exc}")
        print("请在 backend/.env 中填写有效的 DASHSCOPE_API_KEY 后重试")
        return

    print("-" * 20 + " reasoning_content " + "-" * 20)
    print(result["reasoning_content"] or "（模型未返回思考过程）")
    print("-" * 20 + " content " + "-" * 20)
    print(result["content"] or "（模型未返回内容）")

    usage = result["usage"]
    print("-" * 20 + " usage " + "-" * 20)
    if usage is None:
        print("usage：未返回")
        print("预估费用：无法计算")
        return

    print(usage)
    prompt_tokens: int = usage.get("prompt_tokens", 0)
    completion_tokens: int = usage.get("completion_tokens", 0)
    total_tokens: int = usage.get("total_tokens", prompt_tokens + completion_tokens)
    cost: float = estimate_cost(prompt_tokens, completion_tokens)
    print(f"预估费用：¥{cost:.6f}（输入 {prompt_tokens} / 输出 {completion_tokens} / 合计 {total_tokens} token）")


def main() -> None:
    """依次执行各项检查。"""
    check_token_utils()
    check_llm_client()


if __name__ == "__main__":
    main()
