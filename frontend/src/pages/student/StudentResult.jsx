import { useState, useEffect, useRef } from 'react'
import { useParams, useNavigate } from 'react-router-dom'
import { api } from '../../services/api'
import RadarChart from '../../components/RadarChart'
import './StudentResult.css'

export default function StudentResult() {
  const { id } = useParams()
  const navigate = useNavigate()
  const [attempt, setAttempt] = useState(null)
  const canvasRef = useRef(null)
  const loading = Boolean(id && id !== '0' && !attempt)

  useEffect(() => {
    if (!id || id === '0') return
    api.getAttempt(id).then(setAttempt).catch(console.error)
  }, [id])

  useEffect(() => {
    if (!attempt || !canvasRef.current) return
    const canvas = canvasRef.current
    const ctx = canvas.getContext('2d')
    if (!ctx) return

    ctx.clearRect(0, 0, canvas.width, canvas.height)
    ctx.fillStyle = '#0f172a'
    ctx.fillRect(0, 0, canvas.width, canvas.height)

    ctx.fillStyle = '#f8fafc'
    ctx.font = 'bold 28px sans-serif'
    ctx.fillText(attempt.title || '未命名称号', 24, 42)
    ctx.font = '16px sans-serif'
    ctx.fillStyle = '#cbd5e1'
    ctx.fillText(attempt.summary || '学习结果图谱', 24, 72)
    ctx.fillStyle = '#38bdf8'
    ctx.font = 'bold 18px sans-serif'
    ctx.fillText(`科学判断：${attempt.scienceCorrect}/${attempt.scienceTotal}`, 24, 108)

    Object.entries(attempt.spiritScores || {}).forEach(([key, value], index) => {
      const top = 150 + index * 28
      ctx.fillStyle = '#e2e8f0'
      ctx.font = '15px sans-serif'
      ctx.fillText(key, 24, top)
      ctx.fillStyle = '#1e293b'
      ctx.fillRect(96, top - 12, 200, 12)
      ctx.fillStyle = '#60a5fa'
      ctx.fillRect(96, top - 12, Math.max(0, Math.min(200, value * 20)), 12)
      ctx.fillStyle = '#f8fafc'
      ctx.fillText(String(value), 306, top)
    })
  }, [attempt])

  const handleSaveChart = () => {
    const canvas = canvasRef.current
    if (!canvas) return
    const url = canvas.toDataURL('image/png')
    const a = document.createElement('a')
    a.href = url
    a.download = `学习图谱_${attempt?.title || '学习结果'}.png`
    a.click()
  }

  if (loading) return <div className="s-loading">加载中...</div>

  const scores = attempt?.spiritScores || {}
  const correct = attempt?.scienceCorrect || 0
  const total = attempt?.scienceTotal || 0
  const titleMeta = attempt?.titleMeta

  return (
    <div className="result-page">
      <div className="result-bg" />

      <div className="result-container">
        {/* 标题区 */}
        <div className="result-header">
          <div className="result-medal">
            {correct === total && total > 0 ? '🌟' : correct >= total / 2 ? '✨' : '🌙'}
          </div>
          <h1 className="result-title">{attempt?.title || '未命名称号'}</h1>
          <p className="result-subtitle">{attempt?.summary || titleMeta?.summary || '你已完成本次学习任务。'}</p>
          {titleMeta?.epilogue ? <p className="result-epilogue">{titleMeta.epilogue}</p> : null}
          {titleMeta ? (
            <div className="result-rule">
              <span>判定条件：{titleMeta.scienceRule}</span>
              <span>精神高点：{(titleMeta.spiritRule || []).join(' · ') || '任意组合'}</span>
            </div>
          ) : null}
        </div>

        {/* 雷达图 + 统计 */}
        <div className="result-body">
          <div className="result-chart-area">
            <div className="result-chart-wrap">
              <canvas ref={canvasRef} width={360} height={360} style={{ display: 'none' }} />
              <RadarChart scores={scores} size={320} animated={true} />
            </div>
            <div className="result-chart-label">六维精神雷达图</div>
          </div>

          <div className="result-details">
            <div className="result-detail-card">
              <div className="result-detail-label">科学判断</div>
              <div className="result-detail-value">
                <span className="result-correct">{correct}</span>
                <span className="result-divider">/</span>
                <span className="result-total">{total}</span>
              </div>
              <div className="result-detail-sub">科学判断正确数</div>
            </div>

            <div className="result-spirits">
              {Object.entries(scores).map(([k, v]) => (
                <div key={k} className="result-spirit-item">
                  <span className="spirit-name">{k}</span>
                  <div className="spirit-bar-bg">
                    <div className="spirit-bar-fill" style={{ width: `${Math.min(100, (v / 10) * 100)}%` }} />
                  </div>
                  <span className="spirit-val">{v}</span>
                </div>
              ))}
            </div>
          </div>
        </div>

        {/* 操作按钮 */}
        <div className="result-actions">
          <button className="result-btn-primary" onClick={handleSaveChart}>
            保存图谱
          </button>
          <button className="result-btn-secondary" onClick={() => navigate('/student')}>
            返回任务列表
          </button>
          <button className="result-btn-secondary" onClick={() => navigate('/student')}>
            重新开始
          </button>
        </div>
      </div>
    </div>
  )
}
