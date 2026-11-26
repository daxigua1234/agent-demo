import type { SectionTokens } from '../types/demo'
import './StackedBar.css'

interface SegmentMeta {
  key: keyof SectionTokens
  label: string
  className: string
}

const SEGMENTS: SegmentMeta[] = [
  { key: 'system', label: 'System', className: 'stacked-bar__segment--system' },
  { key: 'summary', label: '早期摘要', className: 'stacked-bar__segment--summary' },
  { key: 'recent', label: '近期对话', className: 'stacked-bar__segment--recent' },
  { key: 'tool', label: '工具结果', className: 'stacked-bar__segment--tool' },
  { key: 'remaining', label: '剩余预算', className: 'stacked-bar__segment--remaining' },
]

interface StackedBarProps {
  sections: SectionTokens
  budget: number
  onSelectSummary: () => void
  onSelectTools: () => void
}

/** 水平堆叠条：展示各分区占预算的比例，摘要与工具结果可点击查看详情。 */
export function StackedBar({
  sections,
  budget,
  onSelectSummary,
  onSelectTools,
}: StackedBarProps) {
  const total: number = budget > 0 ? budget : 1

  return (
    <div className="stacked-bar">
      <div className="stacked-bar__track">
        {SEGMENTS.map((segment) => {
          const value: number = sections[segment.key]
          const percent: number = Math.min((value / total) * 100, 100)
          const isClickable: boolean = segment.key === 'summary' || segment.key === 'tool'
          const className: string = [
            'stacked-bar__segment',
            segment.className,
            isClickable ? 'stacked-bar__segment--clickable' : '',
          ]
            .filter(Boolean)
            .join(' ')
          const style = { width: `${percent}%` }
          const label: string = percent >= 9 ? segment.label : ''

          if (isClickable) {
            return (
              <button
                key={segment.key}
                type="button"
                className={className}
                style={style}
                onClick={segment.key === 'summary' ? onSelectSummary : onSelectTools}
                title={`${segment.label}：${value} token（${percent.toFixed(1)}%）`}
              >
                {label}
              </button>
            )
          }

          return (
            <div
              key={segment.key}
              className={className}
              style={style}
              title={`${segment.label}：${value} token（${percent.toFixed(1)}%）`}
            >
              {label}
            </div>
          )
        })}
      </div>

      <ul className="stacked-bar__legend">
        {SEGMENTS.map((segment) => {
          const value: number = sections[segment.key]
          const percent: number = (value / total) * 100
          return (
            <li key={segment.key} className="stacked-bar__legend-item">
              <span className={`stacked-bar__dot ${segment.className}`} aria-hidden="true" />
              <span className="stacked-bar__legend-label">{segment.label}</span>
              <span className="stacked-bar__legend-value">
                {value} token · {percent.toFixed(1)}%
              </span>
            </li>
          )
        })}
      </ul>
    </div>
  )
}
