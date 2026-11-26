import axios, { type AxiosRequestConfig, type AxiosResponse } from 'axios'
import type { ApiResponse } from '../types/api'

const BASE_URL: string = import.meta.env.VITE_API_BASE_URL ?? '/api'
const TIMEOUT_MS: number = 10_000

/** 全局唯一的 axios 实例，业务代码不得另外创建。 */
const http = axios.create({
  baseURL: BASE_URL,
  timeout: TIMEOUT_MS,
})

/** 判断响应体是否符合统一响应结构 {code, message, data}。 */
function isApiResponse(body: unknown): body is ApiResponse<unknown> {
  return (
    typeof body === 'object' &&
    body !== null &&
    'code' in body &&
    typeof body.code === 'number'
  )
}

// 业务失败（code !== 0）统一抛出错误，交由调用方处理
http.interceptors.response.use((response: AxiosResponse<unknown>) => {
  const body: unknown = response.data
  if (isApiResponse(body) && body.code !== 0) {
    return Promise.reject(new Error(body.message || `接口返回错误码 ${body.code}`))
  }
  return response
})

/**
 * 发起请求并返回业务数据。
 * 符合统一响应结构时返回 `data`；探针类接口则原样返回响应体。
 */
export async function request<T>(config: AxiosRequestConfig): Promise<T> {
  const response: AxiosResponse<unknown> = await http.request<unknown>(config)
  const body: unknown = response.data
  return (isApiResponse(body) ? body.data : body) as T
}

export default http
