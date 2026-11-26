# agent-demo

前后端分离的全栈项目骨架：**FastAPI + Vite + React + TypeScript**，支持一条命令同时启动前后端进行联调。

编码规范为强制约束，编码前请先阅读：

- [backend_style.md](./backend_style.md)：Python 后端规范
- [frontend_style.md](./frontend_style.md)：前端规范

## 技术栈

| 层次 | 技术 |
| --- | --- |
| 后端 | Python 3.11+、FastAPI、Uvicorn、Pydantic v2（虚拟环境 `backend/.venv`） |
| 前端 | Vite、React、TypeScript（strict）、Axios |
| 联调 | Vite dev server 代理 `/api` → `http://127.0.0.1:8000` |
| 一键启动 | 根目录 `concurrently` |

## 目录结构

```
agent-demo/
├── README.md                 # 项目说明与 API 联调规范
├── backend_style.md          # 后端编码规范
├── frontend_style.md         # 前端编码规范
├── package.json              # 根级脚本：一键启动前后端
├── scripts/
│   └── dev-backend.mjs       # 跨平台定位 .venv 解释器并启动 FastAPI
├── backend/
│   ├── .venv/                # Python 虚拟环境（不提交版本库）
│   ├── requirements.txt      # 后端依赖
│   ├── .env.example          # 环境变量样例
│   └── app/
│       ├── main.py           # 应用入口，装配中间件与路由
│       ├── core/config.py    # 配置（环境变量 / .env）
│       ├── api/routes/       # 路由层（按资源拆分文件）
│       ├── schemas/          # Pydantic 模型（请求 / 响应）
│       └── services/         # 业务逻辑（按需新增）
└── frontend/
    ├── vite.config.ts        # 开发服务器与 /api 代理
    ├── .env.development      # 前端环境变量
    └── src/
        ├── main.tsx          # 应用入口
        ├── App.tsx           # 根组件
        ├── api/http.ts       # axios 实例 + 统一响应处理
        ├── api/health.ts     # 健康检查接口封装
        ├── components/       # 通用组件
        └── types/            # 共享类型定义
```

## 环境要求

- Python >= 3.11（已在 Python 3.14 验证）
- Node.js >= 20（已在 Node 24 验证）

## 快速开始

### 1. 安装依赖

```bash
# 1) 创建后端虚拟环境并安装依赖
python -m venv backend/.venv

# Windows
backend\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
# macOS / Linux
backend/.venv/bin/python -m pip install -r backend/requirements.txt

# 2) 安装前端依赖
npm --prefix frontend install

# 3) 安装根目录工具（concurrently）
npm install
```

### 2. 一条命令启动前后端

```bash
npm run dev
```

启动后：

| 服务 | 地址 |
| --- | --- |
| 前端页面 | http://localhost:5173 |
| 后端接口 | http://127.0.0.1:8000/health |
| 接口文档 | http://127.0.0.1:8000/docs |

页面会自动请求健康检查接口，正常时显示“后端连接成功”。

### 3. 其他命令

```bash
npm run dev:backend    # 仅启动后端（热重载）
npm run dev:frontend   # 仅启动前端
npm run build          # 前端类型检查 + 生产构建
```

## 统一 API 联调规范

### 1. 统一响应格式

除探针接口外，**所有业务接口**必须返回统一结构：

```json
{
  "code": 0,
  "message": "ok",
  "data": {}
}
```

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `code` | int | 业务码，`0` 表示成功，非 `0` 表示业务失败 |
| `message` | string | 提示信息，失败时为可直接展示的原因 |
| `data` | object \| array \| null | 业务数据，失败时通常为 `null` |

约定：

- HTTP 状态码只表达传输层语义（`200` / `4xx` / `5xx`），业务结果一律看 `code`。
- 后端统一使用 `app/schemas/common.py` 中的 `ApiResponse` 构造响应，禁止手写裸 dict。
- 字段命名统一 `snake_case`，前端类型定义与后端字段保持一致。

### 2. 探针接口例外

存活探针 `GET /health` 面向运维 / 容器检查，固定返回：

```json
{ "status": "ok" }
```

该接口不使用统一响应结构，前端在解析层做兼容（见 `frontend/src/api/http.ts`）。

### 3. 路径与版本

- 业务接口统一以 `/api/v1` 为前缀，例如 `/api/v1/users`。
- 探针、文档等基础设施接口放在根路径（`/health`、`/docs`）。
- 前端一律以 `/api` 为 axios `baseURL`，由 Vite 代理转发并去掉 `/api` 前缀，因此 `request('/health')` 实际访问 `GET /health`。

### 4. 前端调用约束

- 禁止在组件中直接使用 `axios` / `fetch`，必须通过 `src/api/` 下的封装函数。
- 统一解包：`request<T>()` 在响应体符合 `{code, message, data}` 时返回 `data`，`code !== 0` 时抛错；否则原样返回响应体。
- 组件只消费 `T` 类型数据，不感知响应外层结构。

### 5. 跨域与代理

- 开发环境：Vite 代理 `/api` 到 `http://127.0.0.1:8000`，浏览器同源，无跨域问题。
- 后端同时配置了 CORS 白名单（`http://localhost:5173`、`http://127.0.0.1:5173`），便于直接访问后端。

## 环境变量

后端（`backend/.env`，参考 `.env.example`）：

| 变量 | 默认值 | 说明 |
| --- | --- | --- |
| `APP_NAME` | `agent-demo-backend` | 应用名称，显示在接口文档标题 |
| `CORS_ORIGINS` | `["http://localhost:5173","http://127.0.0.1:5173"]` | 允许的前端来源（JSON 数组） |
| `DASHSCOPE_API_KEY` | 空 | 阿里云百炼 API Key，未填写时调用 LLM 会抛出 `LLMCallError` |
| `LLM_BASE_URL` | `https://llm-vwag97ghrr7p62xg.cn-beijing.maas.aliyuncs.com/compatible-mode/v1` | OpenAI 兼容接口地址 |
| `LLM_MODEL` | `qwen4-max` | 默认对话模型 |

前端（`frontend/.env.development`）：

| 变量 | 默认值 | 说明 |
| --- | --- | --- |
| `VITE_API_BASE_URL` | `/api` | axios 基础路径 |

## 常见问题

- **`未找到虚拟环境解释器`**：尚未创建 `backend/.venv`，执行「安装依赖」第 1 步。
- **端口被占用**：后端端口在 `scripts/dev-backend.mjs` 中修改，前端端口在 `frontend/vite.config.ts` 中修改。
- **页面显示连接失败**：确认后端已在 `127.0.0.1:8000` 启动，或直接访问 `/health` 排查。
