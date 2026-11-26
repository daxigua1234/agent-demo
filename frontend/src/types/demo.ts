/** 演示页面使用的类型定义，字段与后端 snake_case 保持一致。 */

export interface SectionTokens {
  system: number
  summary: number
  recent: number
  tool: number
  remaining: number
}

export interface ToolDetail {
  tool_call_id: string
  artifact_id: string | null
  original_chars: number
  pruned_chars: number
  original_text: string
  pruned_text: string
  pruned: boolean
}

export interface ContextComposition {
  turn: number
  budget: number
  message_count: number
  summary_used: boolean
  summary_text: string | null
  sections: SectionTokens
  tools: ToolDetail[]
}

export interface HistoryTurn {
  role: string
  content: string
}

export interface DemoHistory {
  total: number
  turns: HistoryTurn[]
}
