import { request } from './http'

/** GET /health 的响应体（探针接口不套统一响应结构）。 */
export interface HealthPayload {
  status: string
}

/** 查询后端健康状态。 */
export function fetchHealth(): Promise<HealthPayload> {
  return request<HealthPayload>({ url: '/health', method: 'GET' })
}
