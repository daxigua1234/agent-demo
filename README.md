# agent-demo

一个针对**长上下文 Agent** 的上下文管理器（Context Manager）演示项目：把 80 轮、4.2 万 token 的会话压缩到 8000 token 预算内，并用可视化页面直观展示每一轮真正发给模型的内容构成。

技术栈：**FastAPI + Pydantic v2**（后端） / **Vite + React 19 + TypeScript**（前端），一条 `npm run dev` 启动前后端联调。

编码规范（强制）：[backend_style.md](./backend_style.md) · [frontend_style.md](./frontend_style.md)

## 页面演示

![上下文压缩演示页面](docs/dashboard.png)

## 核心策略

`backend/app/services/context_manager.py` 中的 `ContextManager` 按顺序执行四步：

- **分区预算（Budget Allocation）**
  把总预算按 `System 10% / 工具结果 40% / 近期对话 30% / 早期摘要 20%` 切分；分配前先乘 `0.95` 安全系数，为 tokenizer 误差留余量。8000 预算实测分为 `760 / 3040 / 2280 / 1520`。
- **工具结果裁剪 + 落盘回读（Tool Result Pruning）**
  单条 `tool_result` 估算超过 2000 token 时，原文按内容哈希落盘到 `backend/data/artifacts/art_<hash>.txt`，消息正文替换为「首 500 字 + `[原文过长已裁剪，请调用 read_artifact(id) 获取，ID: xxx]` + 尾 500 字」；若工具分区总量仍超 40% 额度，按体积从大到小继续裁剪。
- **带强约束的早期摘要（Early History Summarization）**
  裁剪后仍超预算时，把早期对话交给 LLM 压缩；摘要 Prompt 强制保留四类信息：用户原始目标、已确定的约束与决定（API 地址 / 预算上限 / 技术栈）、未完成的待办、已调用工具及其结论，并要求关键数字与 URL 原样保留。LLM 不可用时自动降级为规则化摘要，流程不中断。
- **带缓存的压缩时机（Compression Timing & Caching）**
  摘要结果缓存在实例上：首次压缩后，冷却窗口内（默认新增 6 条消息）只复用缓存、不重复调用 LLM；当早期窗口出现「尚未被摘要覆盖」的消息且冷却期满时，才把新增部分连同旧摘要合并压缩，避免信息被静默丢弃。另支持 `force_summary=True` 强制触发，供演示与调试。

Token 估算统一使用 **tiktoken `cl100k_base`**；Qwen 实际 tokenizer 不同，估算约有 **±10%** 误差，因此所有阈值都应理解为估算值。

## 实测效果对比

数据：80 轮会话（含 4 条 9k–28k 字符的超长工具结果），预算 8000 token。

| 指标 | 原始会话 | 暴力截断 | ContextManager |
| --- | --- | --- | --- |
| Token 规模 | 42,707 | ~1,400（丢弃前 60 条） | **~3,500**（含当前问题） |
| 消息条数 | 80 | 20 | 22（1 条摘要 + 近期窗口） |
| 保留关键约束 | — | 否（前 5 条已被丢弃） | **是**（摘要中保留） |

不同摘要来源下的输出规模：真实 LLM 摘要约 3,200 token；无 Key 走本地降级摘要时约 2,300 token；评测脚本中固定带提问、约为 3,500 token。

9 道评测题（答案均位于前 5 轮）自动打分结果：

| 策略 | 命中 | 说明 |
| --- | --- | --- |
| 暴力截断 | 5 / 9 | 前 5 条被丢弃，只能依赖尾部重复提及 |
| ContextManager | **6 / 9** | **Q9「三条关键约束」完整命中**：统一入口 `https://api.test.com`、预算 5000 元（含模型调用与服务器开销）、技术栈只用 Python |

> 打分为关键词包含匹配，存在误判：暴力截断在 Q5 出现“关键词共现但结论相反”的误命中；压缩策略在 Q7、Q8 因中文断句过严被误判未命中（回答本身正确）。因此上表更适合看趋势，逐题结论请以 `evaluation_report.md` 中的原文为准。

完整评测过程与逐题回答见根目录 [evaluation_report.md](./evaluation_report.md)。

## 前端演示说明

演示页（`frontend/src/pages/DemoPage.tsx`）提供四个能力：

- **轮次滑块**：1–80 轮拖动切换，实时展示「如果当前在第 N 轮，发给模型的上下文构成」
- **堆叠条**：System / 早期摘要 / 近期对话 / 工具结果 / 剩余预算 五段占比，附 token 与百分比图例
- **裁剪对比抽屉**：点击「工具结果」查看每条工具结果的原始长文本、裁剪后文本与 `artifact_id`；点击「早期摘要」查看摘要正文
- **调试面板**：可修改 token 预算并「强制触发一次压缩」，立即看到摘要行为变化

演示接口内部使用空 Key 的客户端，摘要走本地降级逻辑，**点击页面不会产生真实 API 费用**。

## 如何运行

### 环境要求

- Python >= 3.11（已在 3.14 验证）
- Node.js >= 20（已在 24 验证）

### 安装依赖

```bash
python -m venv backend/.venv
backend\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt   # macOS/Linux 用 backend/.venv/bin/python
npm --prefix frontend install
npm install
```

### 一条命令启动前后端

```bash
npm run dev
```

| 服务 | 地址 |
| --- | --- |
| 演示页面 | http://localhost:5173 |
| 后端接口 | http://127.0.0.1:8000/health |
| 接口文档 | http://127.0.0.1:8000/docs |

`concurrently` 同时拉起 uvicorn（热重载）与 Vite，Vite 将 `/api` 代理到 `127.0.0.1:8000` 并去掉前缀。

### 跑评测

```bash
# 默认只跑第 1 题，避免消耗额度
backend\.venv\Scripts\python.exe backend\scripts\evaluate.py

# 全量 9 题，结果写入 evaluation_report.md
backend\.venv\Scripts\python.exe backend\scripts\evaluate.py --limit 0
```

### 跑单元测试

```bash
cd backend
.venv\Scripts\python.exe -m pytest tests -v
```

测试用 `unittest.mock` 替换 `LLMClient.chat`，不会发起真实请求。

### 重新生成演示数据

```bash
backend\.venv\Scripts\python.exe backend\scripts\generate_conversation.py
```

## 目录结构

```
agent-demo/
├── README.md / backend_style.md / frontend_style.md
├── evaluation_report.md              # 评测产物
├── docs/dashboard.png                # 演示截图
├── ai-log/                           # 开发轨迹与用量记录
├── package.json                      # npm run dev：一键启动
├── scripts/dev-backend.mjs           # 定位 .venv 解释器启动 uvicorn
├── backend/
│   ├── app/
│   │   ├── main.py                   # 装配中间件与路由
│   │   ├── api/routes/               # health / demo
│   │   ├── schemas/                  # 统一响应与演示模型
│   │   └── services/
│   │       ├── context_manager.py    # 核心：分区预算/裁剪/摘要/缓存
│   │       ├── llm_client.py         # Qwen OpenAI 兼容封装（含流式解析）
│   │       └── token_utils.py        # tiktoken 估算与 fallback
│   ├── data/                         # 会话数据、评测题、artifact 原文
│   ├── scripts/                      # 数据生成与评测脚本
│   └── tests/                        # pytest 单元测试
└── frontend/
    └── src/
        ├── pages/DemoPage.tsx        # 演示页
        ├── components/               # StackedBar / DetailDrawer
        ├── api/                      # axios 统一封装
        └── types/                    # 共享类型
```

## API 约定

业务接口统一返回 `{code, message, data}`（`code = 0` 表示成功），探针接口 `GET /health` 例外，固定返回 `{"status": "ok"}`。前端统一通过 `src/api/http.ts` 的 `request<T>()` 调用并自动解包。

| 方法 | 路径（前端视角） | 说明 |
| --- | --- | --- |
| GET | `/health` | 存活探针 |
| GET | `/api/v1/demo/history` | 80 条演示会话 |
| GET | `/api/v1/demo/context` | 参数 `turn` / `budget` / `force`，返回上下文构成 |

## 环境变量

后端（`backend/.env`，参考 `.env.example`）：

| 变量 | 默认值 | 说明 |
| --- | --- | --- |
| `APP_NAME` | `agent-demo-backend` | 应用名称 |
| `CORS_ORIGINS` | `["http://localhost:5173","http://127.0.0.1:5173"]` | 允许的前端来源 |
| `DASHSCOPE_API_KEY` | 空 | 阿里云百炼 Key，未填时 LLM 相关功能降级 |
| `LLM_BASE_URL` | 兼容模式地址 | OpenAI 兼容接口地址 |
| `LLM_MODEL` | `qwen4-max` | 默认模型 |

前端（`frontend/.env.development`）：`VITE_API_BASE_URL=/api`。

## AI 辅助开发记录

整个项目（骨架搭建、上下文管理器、评测脚本、页面与测试）均在 TRAE 中完成，全程使用 **DeepSeek-V4.1-Flash** 模型。

| 项目 | 数值 |
| --- | --- |
| 模型 | DeepSeek-V4.1-Flash |
| 消耗积分 | **118** |
| 折算 token | **≈ 118 万**（按 1 积分 ≈ 1 万 token 估算） |
| 输入 / 输出 token | ≈ 82.6 万 / 35.4 万（按 7:3 估算） |
| 折算费用 | **≈ ¥4.48**（约 \$0.63） |

费用口径：输入按 ¥2/百万 token、输出按 ¥8/百万 token 估算（DeepSeek 系列公开 API 定价），即 `0.826 × 2 + 0.354 × 8 ≈ ¥4.48`。积分与 token 的换算没有官方公开比例，此处按 1 积分 ≈ 1 万 token 的粗略口径折算，仅用于量级参考。

完整开发轨迹见 [ai-log/trae_log.md](./ai-log/trae_log.md)，用量截图见 [ai-log/dev_token_cost.png](./ai-log/dev_token_cost.png)：

![TRAE 用量记录](ai-log/dev_token_cost.png)

### 推理模型调用成本（qwen4-max）

项目运行期（`test_llm.py`、`evaluate.py`、摘要生成）共调用 qwen4-max 约 **10 万 token**。

| 项目 | 数值 |
| --- | --- |
| 模型 | qwen4-max（阿里云百炼） |
| 累计 token | ≈ 10 万 |
| 输入 / 输出 token | ≈ 7 万 / 3 万（按 7:3 估算） |
| 折算费用 | **≈ ¥3.20** |
| 实际现金支出 | ¥0（免费额度内） |

费用口径：按项目内置 `estimate_cost()` 的单价估算——输入 ¥0.02/千 token、输出 ¥0.06/千 token，即 `70 × 0.02 + 30 × 0.06 ≈ ¥3.20`。截图显示该模型的免费额度剩余 905,773 / 1,000,000，开发与评测期间的调用均未超出免费额度。

![qwen4-max 用量](ai-log/llm_token_cost.png)

## 已知限制

- Token 估算基于 `cl100k_base`，与 Qwen 分词存在约 ±10% 偏差，预算已预留 5% 余量
- 摘要调用同步阻塞，若在 `async def` 路由中使用需放入线程池（可用 `LLMClient.achat`）
- 自动打分关键词匹配偏机械，建议结合人工复核
- Artifact 落盘目前无清理策略，长期运行需加 TTL 或容量上限
