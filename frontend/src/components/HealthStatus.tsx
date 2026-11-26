import { useEffect, useState } from 'react'
import { fetchHealth } from '../api/health'
import './HealthStatus.css'

type ConnectionStatus = 'loading' | 'online' | 'offline'

/** 展示后端健康检查结果。 */
export function HealthStatus() {
  const [status, setStatus] = useState<ConnectionStatus>('loading')
  const [detail, setDetail] = useState<string>('正在连接后端…')

  useEffect(() => {
    let isCancelled = false

    fetchHealth()
      .then((payload) => {
        if (isCancelled) {
          return
        }
        if (payload.status === 'ok') {
          setStatus('online')
          setDetail('后端连接成功')
        } else {
          setStatus('offline')
          setDetail(`后端状态异常：${payload.status}`)
        }
      })
      .catch((error: unknown) => {
        if (isCancelled) {
          return
        }
        setStatus('offline')
        setDetail(error instanceof Error ? `后端连接失败：${error.message}` : '后端连接失败')
      })

    return () => {
      isCancelled = true
    }
  }, [])

  return (
    <section className={`health-status health-status--${status}`} aria-live="polite">
      <span className="health-status__dot" aria-hidden="true" />
      <div>
        <p className="health-status__title">{detail}</p>
        <p className="health-status__endpoint">GET /health</p>
      </div>
    </section>
  )
}
