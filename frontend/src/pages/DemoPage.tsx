import { useCallback, useEffect, useState } from 'react'
import { fetchComposition, fetchDemoHistory } from '../api/demo'
import { DetailDrawer } from '../components/DetailDrawer'
import { StackedBar } from '../components/StackedBar'
import type { ContextComposition, SectionTokens } from '../types/demo'
import './DemoPage.css'

const DEFAULT_BUDGET: number = 8000
const MIN_BUDGET: number = 500
const MAX_BUDGET: number = 50000
const DEBOUNCE_MS: number = 150
const EMPTY_SECTIONS: SectionTokens = {
  system: 0,
  summary: 0,
  recent: 0,
  tool: 0,
  remaining: 0,
}

type DrawerKind = 'summary' | 'tools' | null

function clampBudget(value: number): number {
  if (Number.isNaN(value)) {
    return DEFAULT_BUDGET
  }
  return Math.min(Math.max(value, MIN_BUDGET), MAX_BUDGET)
}

function describeError(error: unknown): string {
  return error instanceof Error ? error.message : '请求失败，请确认后端已启动'
}

/** 上下文压缩演示页：轮次滑块 + 堆叠条 + 明细抽屉 + 调试面板。 */
export function DemoPage() {
  const [total, setTotal] = useState<number>(80)
  const [turn, setTurn] = useState<number>(80)
  const [budget, setBudget] = useState<number>(DEFAULT_BUDGET)
  const [composition, setComposition] = useState<ContextComposition | null>(null)
  const [isLoading, setIsLoading] = useState<boolean>(false)
  const [isForcing, setIsForcing] = useState<boolean>(false)
  const [error, setError] = useState<string | null>(null)
  const [drawer, setDrawer] = useState<DrawerKind>(null)

  // 页面加载时先取回历史，用于确定滑块范围
  useEffect(() => {
    let isCancelled = false
    fetchDemoHistory()
      .then((history) => {
        if (isCancelled) {
          return
        }
        setTotal(history.total)
        setTurn(history.total)
      })
      .catch((reason: unknown) => {
        if (isCancelled) {
          return
        }
        setError(describeError(reason))
      })
    return () => {
      isCancelled = true
    }
  }, [])

  // 轮次或预算变化时防抖重算
  useEffect(() => {
    let isCancelled = false
    const timer = window.setTimeout(() => {
      setIsLoading(true)
      fetchComposition(turn, budget, false)
        .then((data) => {
          if (isCancelled) {
            return
          }
          setComposition(data)
          setError(null)
        })
        .catch((reason: unknown) => {
          if (isCancelled) {
            return
          }
          setError(describeError(reason))
        })
        .finally(() => {
          if (!isCancelled) {
            setIsLoading(false)
          }
        })
    }, DEBOUNCE_MS)

    return () => {
      isCancelled = true
      window.clearTimeout(timer)
    }
  }, [turn, budget])

  const handleForceCompress = useCallback(async (): Promise<void> => {
    setIsForcing(true)
    try {
      const data = await fetchComposition(turn, budget, true)
      setComposition(data)
      setError(null)
      setDrawer('summary')
    } catch (reason: unknown) {
      setError(describeError(reason))
    } finally {
      setIsForcing(false)
    }
  }, [turn, budget])

  const sections: SectionTokens = composition?.sections ?? EMPTY_SECTIONS
  const usedTokens: number =
    sections.system + sections.summary + sections.recent + sections.tool
  const currentBudget: number = composition?.budget ?? budget

  return (
    <main className="demo">
      <header className="demo__header">
        <p className="demo__eyebrow">context compression demo</p>
        <h1 className="demo__title">第 N 轮发给模型的上下文</h1>
        <p className="demo__subtitle">
          拖动滑块，查看 80 轮会话累积到某一轮时，ContextManager 如何分配 token 预算、
          裁剪工具结果并压缩早期对话。
        </p>
      </header>

      <section className="demo__card">
        <div className="demo__slider-row">
          <label className="demo__slider-label" htmlFor="turn-slider">
            当前轮次
          </label>
          <span className="demo__slider-value">
            {turn} / {total}
          </span>
        </div>
        <input
          id="turn-slider"
          className="demo__slider"
          type="range"
          min={1}
          max={total}
          value={turn}
          onChange={(event) => setTurn(Number(event.target.value))}
        />

        <StackedBar
          sections={sections}
          budget={currentBudget}
          onSelectSummary={() => setDrawer('summary')}
          onSelectTools={() => setDrawer('tools')}
        />

        <div className="demo__chips">
          <span className="demo__chip">消息 {composition?.message_count ?? 0} 条</span>
          <span className="demo__chip">
            已用 {usedTokens} / {currentBudget} token
          </span>
          <span className="demo__chip">
            {composition?.summary_used
              ? '摘要：本次触发'
              : composition?.summary_text
                ? '摘要：来自缓存'
                : '摘要：未触发'}
          </span>
          {isLoading ? <span className="demo__chip demo__chip--loading">计算中…</span> : null}
          {error ? <span className="demo__chip demo__chip--error">{error}</span> : null}
        </div>

        <p className="demo__hint">点击「早期摘要」或「工具结果」色块可查看明细。</p>
      </section>

      <section className="demo__card demo__debug">
        <div className="demo__debug-copy">
          <h2 className="demo__section-title">调试面板</h2>
          <p className="demo__hint">
            修改预算后自动重算；「强制触发一次压缩」会忽略预算与冷却限制，立即对早期对话做摘要。
          </p>
        </div>
        <div className="demo__debug-controls">
          <label className="demo__budget-label" htmlFor="budget-input">
            Token 预算
          </label>
          <input
            id="budget-input"
            className="demo__budget-input"
            type="number"
            min={MIN_BUDGET}
            max={MAX_BUDGET}
            step={500}
            value={budget}
            onChange={(event) => setBudget(clampBudget(Number(event.target.value)))}
          />
          <button
            type="button"
            className="demo__button"
            onClick={handleForceCompress}
            disabled={isForcing}
          >
            {isForcing ? '压缩中…' : '强制触发一次压缩'}
          </button>
        </div>
      </section>

      {drawer === 'summary' ? (
        <DetailDrawer
          title="早期摘要"
          subtitle={`第 ${turn} 轮 · ${composition?.summary_used ? '本次新生成' : '缓存内容'}`}
          onClose={() => setDrawer(null)}
        >
          {composition?.summary_text ? (
            <pre className="drawer__pre">{composition.summary_text}</pre>
          ) : (
            <p className="drawer__empty">
              当前预算下尚未触发早期摘要。可以调低预算，或点击「强制触发一次压缩」。
            </p>
          )}
        </DetailDrawer>
      ) : null}

      {drawer === 'tools' ? (
        <DetailDrawer
          title="工具结果对比"
          subtitle={`共 ${composition?.tools.length ?? 0} 条工具消息`}
          onClose={() => setDrawer(null)}
        >
          {composition && composition.tools.length > 0 ? (
            <div className="tool-list">
              {composition.tools.map((tool) => (
                <article key={tool.tool_call_id || tool.artifact_id} className="tool-card">
                  <header className="tool-card__header">
                    <strong className="tool-card__id">{tool.tool_call_id || '未知调用'}</strong>
                    <span className={tool.pruned ? 'tag tag--pruned' : 'tag'}>
                      {tool.pruned ? '已裁剪' : '未裁剪'}
                    </span>
                    {tool.artifact_id ? (
                      <code className="tag tag--artifact">{tool.artifact_id}</code>
                    ) : null}
                  </header>
                  <p className="tool-card__meta">
                    {tool.original_chars} 字符 → {tool.pruned_chars} 字符
                  </p>
                  <div className="tool-card__grid">
                    <section className="tool-card__column">
                      <h4 className="tool-card__label">原始文本</h4>
                      <pre className="tool-card__pre">{tool.original_text}</pre>
                    </section>
                    <section className="tool-card__column">
                      <h4 className="tool-card__label">裁剪后文本</h4>
                      <pre className="tool-card__pre">{tool.pruned_text}</pre>
                    </section>
                  </div>
                </article>
              ))}
            </div>
          ) : (
            <p className="drawer__empty">当前预算下没有工具消息。</p>
          )}
        </DetailDrawer>
      ) : null}
    </main>
  )
}
