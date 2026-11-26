import { request } from './http'
import type { ContextComposition, DemoHistory } from '../types/demo'

/** 获取完整的演示会话历史。 */
export function fetchDemoHistory(): Promise<DemoHistory> {
  return request<DemoHistory>({ url: '/v1/demo/history', method: 'GET' })
}

/** 获取指定轮次与预算下的上下文构成。 */
export function fetchComposition(
  turn: number,
  budget: number,
  force = false,
): Promise<ContextComposition> {
  return request<ContextComposition>({
    url: '/v1/demo/context',
    method: 'GET',
    params: { turn, budget, force },
  })
}
