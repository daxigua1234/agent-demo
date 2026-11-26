# 前端编码规范（Vite + React + TypeScript）

本规范为强制约束，前端所有新增代码必须遵守。

## 1. 基础约定

- TypeScript 必须保持严格模式：`strict: true`，禁止用 `@ts-ignore` 压制错误（确有必要时用 `@ts-expect-error` 并说明原因）。
- **禁止使用 `any`**：不确定类型时使用 `unknown` 并在使用前做类型收窄，或定义明确 `interface` / `type`。
- 禁止隐式 `any`：事件对象、`catch` 变量、第三方返回值都要显式标注。
- 使用 `type` 导入纯类型：`import type { Foo } from './types'`。
- 优先 `const`，禁止 `var`；比较统一使用 `===` / `!==`。

## 2. 目录结构

```
frontend/src/
├── main.tsx              # 入口，仅挂载根组件
├── App.tsx               # 根组件
├── api/                  # 接口封装：每个资源一个文件
│   ├── http.ts           # axios 实例 + 拦截器（唯一的网络层入口）
│   └── health.ts
├── components/           # 可复用组件
├── hooks/                # 自定义 hooks
├── types/                # 共享类型定义
├── utils/                # 纯函数工具
└── assets/               # 静态资源
```

## 3. 命名规范

| 对象 | 规则 | 示例 |
| --- | --- | --- |
| 组件文件 & 组件名 | `PascalCase` | `HealthStatus.tsx` → `HealthStatus` |
| hook | `use` + `PascalCase` | `useHealthCheck` |
| 函数 / 变量 | `camelCase` | `fetchHealth`、`isLoading` |
| 常量 | `UPPER_SNAKE_CASE` | `REQUEST_TIMEOUT` |
| 类型 / 接口 | `PascalCase`，不加 `I` 前缀 | `HealthPayload` |
| 布尔变量 | `is` / `has` / `should` 前缀 | `isLoading` |
| CSS 类名 | `kebab-case` | `health-status` |

- 一个文件只导出一个组件（同文件可含仅服务该组件的私有子组件）。
- 组件使用具名函数声明（如 `export function HealthStatus() { ... }`），返回类型由 TS 推断，不使用 `React.FC`。

## 4. 网络请求

- **组件内禁止直接使用 `axios` 或 `fetch`**，必须调用 `src/api/` 下的封装函数。
- 所有请求必须走 `src/api/http.ts` 的 `request<T>()`，不得自行创建 axios 实例。
- 统一响应 `{code, message, data}` 在拦截器中处理：`code !== 0` 直接抛错，成功时 `request<T>()` 返回 `data`。
- 接口函数必须声明入参与返回值类型，例如：

```ts
export function fetchHealth(): Promise<HealthPayload> {
  return request<HealthPayload>({ url: '/health', method: 'GET' })
}
```

- 请求路径不含 `/api` 前缀（由 `baseURL` + Vite 代理处理）；业务接口使用 `/v1/xxx` 形式。
- 接口返回类型定义放在 `src/api/<resource>.ts` 或 `src/types/`，字段命名与后端 `snake_case` 保持一致。

## 5. 组件开发

- 函数组件 + Hooks，禁止使用 class 组件。
- 组件只负责渲染与交互，业务逻辑抽到 hooks 或 `api/` 层。
- 副作用统一写在 `useEffect` 中，必须返回清理函数（订阅、定时器、取消请求）。
- 异步请求须处理三态：加载中、成功、失败，页面上不得出现无反馈的空白。
- props 必须定义类型；禁止使用 `defaultProps`，默认值写在解构参数里。
- 列表渲染必须提供稳定的 `key`，禁止使用数组下标作为 `key`。

## 6. 样式

- 优先使用独立 CSS 文件并配合语义化类名，避免全局选择器污染。
- 颜色、间距、圆角等使用 CSS 变量（定义在 `:root`），禁止在组件中硬编码魔法值。
- 禁止使用内联 `style` 承载主题样式，仅允许动态计算的必要场景。

## 7. 质量保障

- 提交前必须通过 `npm run build`（含 `tsc` 类型检查）与 `npm run lint`。
- 禁止 `console.log` 遗留；调试信息使用 `console.debug` 或统一日志工具，并在合并前清理。
- 环境变量必须通过 `import.meta.env.VITE_*` 读取，禁止在代码中硬编码后端地址。
- 不得引入未使用的依赖或未使用的变量 / 导入。
