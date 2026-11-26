import { useEffect, type ReactNode } from 'react'
import './DetailDrawer.css'

interface DetailDrawerProps {
  title: string
  subtitle?: string
  onClose: () => void
  children: ReactNode
}

/** 右侧抽屉：用于展示摘要正文与工具结果对比。 */
export function DetailDrawer({ title, subtitle, onClose, children }: DetailDrawerProps) {
  useEffect(() => {
    function handleKeyDown(event: KeyboardEvent): void {
      if (event.key === 'Escape') {
        onClose()
      }
    }
    window.addEventListener('keydown', handleKeyDown)
    return () => window.removeEventListener('keydown', handleKeyDown)
  }, [onClose])

  return (
    <div className="drawer" role="dialog" aria-modal="true" aria-label={title}>
      <button type="button" className="drawer__backdrop" aria-label="关闭抽屉" onClick={onClose} />
      <aside className="drawer__panel">
        <header className="drawer__header">
          <div>
            <h2 className="drawer__title">{title}</h2>
            {subtitle ? <p className="drawer__subtitle">{subtitle}</p> : null}
          </div>
          <button type="button" className="drawer__close" onClick={onClose}>
            关闭
          </button>
        </header>
        <div className="drawer__body">{children}</div>
      </aside>
    </div>
  )
}
