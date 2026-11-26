# 后端编码规范（Python / FastAPI）

本规范为强制约束，后端所有新增代码必须遵守。

## 1. 运行环境

- Python >= 3.11，虚拟环境固定放在 `backend/.venv`，禁止使用全局解释器安装依赖。
- 依赖统一记录在 `backend/requirements.txt`，并锁定主版本范围（如 `fastapi>=0.115,<1.0`）。
- 启动方式：`python -m uvicorn app.main:app --reload`，工作目录为 `backend/`。

## 2. 目录结构

```
backend/
├── requirements.txt
├── .env.example
└── app/
    ├── main.py              # 仅负责创建 app、注册中间件与路由
    ├── core/                # 配置、日志、安全等基础设施
    ├── api/
    │   ├── deps.py          # 依赖注入（DB Session、当前用户等）
    │   └── routes/          # 路由层，按资源拆分，每个文件一个 router
    ├── schemas/             # Pydantic 模型：请求 / 响应
    ├── services/            # 业务逻辑，可复用、与 HTTP 解耦
    ├── models/              # ORM 模型（如使用数据库时）
    └── utils/               # 纯函数工具
```

分层职责：

- **路由层**只做参数校验、调用 service、返回响应，禁止写复杂业务逻辑。
- **service 层**不感知 `Request` / `Response`，只接受普通参数与 Pydantic 模型。
- **schemas 层**不得导入 service 或路由，避免循环依赖。

## 3. 类型与模型

- **强制类型提示**：所有函数、方法（含 `__init__`）必须标注参数与返回值类型，`async def` 同样适用。
- 禁止使用 `Any`；不确定类型时用 `object` + 类型收窄，或定义明确的 Pydantic 模型。
- 所有请求体、响应体、配置项必须使用 Pydantic v2 模型，禁止裸 `dict` 作为接口出入参。
- 可选字段使用 `X | None = None`，禁止 `Optional[X]` 旧写法。
- 集合类型优先使用内置泛型：`list[str]`、`dict[str, int]`，禁止 `List` / `Dict`。

## 4. 统一响应

- 业务接口统一返回 `app/schemas/common.py` 的 `ApiResponse[T]`，通过 `success(data)` 构造，禁止手写 `{"code": 0, ...}`。
- 业务错误通过抛出 `HTTPException` 或统一异常处理器转换为 `{code, message, data}`，禁止在路由内 `try/except` 吞掉异常后返回 200。
- 探针接口 `GET /health` 例外，固定返回 `{"status": "ok"}`。
- 业务接口路径统一前缀 `/api/v1`；探针、文档留在根路径。

示例：

```python
@router.get("/users/{user_id}", response_model=ApiResponse[UserOut], summary="查询用户")
async def get_user(user_id: int) -> ApiResponse[UserOut]:
    """按 ID 查询用户详情。"""
    user: UserOut = await user_service.get_user(user_id)
    return success(user)
```

## 5. 命名规范

| 对象 | 规则 | 示例 |
| --- | --- | --- |
| 模块 / 包 | `snake_case` | `health.py`、`user_service.py` |
| 函数 / 变量 | `snake_case` | `get_user_by_id`、`api_prefix` |
| 类 / Pydantic 模型 | `PascalCase` | `HealthResponse`、`UserCreate` |
| 常量 | `UPPER_SNAKE_CASE` | `DEFAULT_PAGE_SIZE` |
| Pydantic 模型后缀 | `In` / `Out` / `Update` | `UserCreateIn`、`UserOut` |
| 接口字段（JSON） | `snake_case` | `created_at`、`user_name` |

- 布尔值命名以 `is_` / `has_` / `should_` 开头。
- 路由文件名与资源同名，`router = APIRouter()` 统一命名。

## 6. 代码风格

- 格式化使用 `ruff format`，静态检查使用 `ruff check`（行宽 100）。
- 导入顺序：标准库 → 第三方库 → 本项目 `app.*`，组间空一行；禁止通配导入。
- 模块、类、公开函数必须有简洁 docstring，说明职责而非复述代码。
- 注释只解释“为什么”，不复述“做了什么”。
- 函数保持单一职责，超过约 50 行应拆分；嵌套层级不超过 3 层。

## 7. 配置与日志

- 配置统一从 `app/core/config.py` 的 `settings` 读取，禁止在业务代码中直接 `os.getenv`。
- 敏感信息（密钥、连接串）只放 `.env`，`.env` 不提交版本库；必须提供 `.env.example`。
- 使用标准库 `logging` 输出日志，禁止使用 `print`。
- 日志必须包含可定位信息（模块名、关键业务 ID），禁止在日志中输出密码、token。

## 8. 异步与错误处理

- I/O 密集操作（数据库、HTTP 调用）使用 `async def`，禁止在异步函数中调用阻塞库。
- 明确的业务异常定义在 `app/core/exceptions.py`，由全局异常处理器统一转换为 `ApiResponse`。
- 参数校验交给 Pydantic / FastAPI，禁止手写重复校验逻辑。
