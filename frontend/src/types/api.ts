/** 后端统一响应结构，与 README 中的 {code, message, data} 约定一致。 */
export interface ApiResponse<T> {
  code: number
  message: string
  data: T | null
}
