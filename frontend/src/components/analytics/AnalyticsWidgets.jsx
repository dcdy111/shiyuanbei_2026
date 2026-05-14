import './AnalyticsWidgets.css'

function formatPercent(value) {
  return `${Math.round(Number(value || 0))}%`
}

export function DashboardHero({ eyebrow, title, meta = [], children }) {
  return (
    <section className="dash-hero">
      <div className="dash-hero-copy">
        <span className="dash-eyebrow">{eyebrow}</span>
        <h2>{title}</h2>
        <div className="dash-meta-row">
          {meta.map((item) => (
            <span key={item}>{item}</span>
          ))}
        </div>
      </div>
      <div className="dash-hero-side">{children}</div>
    </section>
  )
}

export function ControlField({ label, children, wide = false }) {
  return (
    <label className={`control-field${wide ? ' wide' : ''}`}>
      <span>{label}</span>
      {children}
    </label>
  )
}

export function SegmentedTabs({ options = [], value, onChange }) {
  return (
    <div className="segmented-tabs">
      {options.map((option) => (
        <button
          key={option.value}
          type="button"
          className={`segmented-tab${value === option.value ? ' active' : ''}`}
          onClick={() => onChange(option.value)}
        >
          {option.label}
        </button>
      ))}
    </div>
  )
}

export function ControlToolbar({ children }) {
  return <div className="control-toolbar">{children}</div>
}

export function DonutGauge({ value = 0, total = 100, label, hint, accent = '#1f6fb2' }) {
  const safeTotal = total || 100
  const ratio = Math.max(0, Math.min(1, Number(value || 0) / safeTotal))
  const angle = ratio * 360
  return (
    <div className="gauge-card">
      <div className="gauge-ring" style={{ '--gauge-angle': `${angle}deg`, '--gauge-accent': accent }}>
        <div className="gauge-core">
          <strong>{formatPercent(value)}</strong>
          <span>{label}</span>
        </div>
      </div>
      {hint ? <small>{hint}</small> : null}
    </div>
  )
}

export function TrendAreaChart({ values = [], labels = [], color = '#1f6fb2', height = 200, ceiling, floor = 0 }) {
  const series = values.length ? values : [0]
  const width = 520
  const padding = 18
  const top = 16
  const bottom = 26
  const min = Math.min(...series, floor)
  const max = ceiling == null ? Math.max(...series, floor + 1) : Math.max(...series, ceiling)
  const usableWidth = width - padding * 2
  const usableHeight = height - top - bottom
  const stepX = series.length > 1 ? usableWidth / (series.length - 1) : 0
  const getY = (value) => {
    if (max === min) return top + usableHeight / 2
    const ratio = (value - min) / (max - min)
    return top + usableHeight - ratio * usableHeight
  }
  const points = series.map((value, index) => `${padding + index * stepX},${getY(value)}`)
  const linePath = points.length ? `M${points.join(' L')}` : ''
  const areaPath = linePath
    ? `${linePath} L ${padding + (series.length - 1) * stepX},${height - bottom} L ${padding},${height - bottom} Z`
    : ''
  const gradientId = `trend-fill-${color.replace('#', '')}`

  return (
    <div className="trend-card">
      <svg viewBox={`0 0 ${width} ${height}`} className="trend-svg" preserveAspectRatio="none">
        <defs>
          <linearGradient id={gradientId} x1="0" x2="0" y1="0" y2="1">
            <stop offset="0%" stopColor={color} stopOpacity="0.26" />
            <stop offset="100%" stopColor={color} stopOpacity="0.03" />
          </linearGradient>
        </defs>
        {[0, 1, 2, 3].map((tick) => {
          const y = top + (usableHeight / 3) * tick
          return <line key={tick} x1={padding} x2={width - padding} y1={y} y2={y} className="trend-grid-line" />
        })}
        {areaPath ? <path d={areaPath} fill={`url(#${gradientId})`} /> : null}
        {linePath ? <path d={linePath} fill="none" stroke={color} strokeWidth="3" strokeLinecap="round" className="trend-line" /> : null}
        {series.map((value, index) => {
          const x = padding + index * stepX
          const y = getY(value)
          return (
            <g key={`${index}-${value}`}>
              <circle cx={x} cy={y} r="4.5" fill={color} className="trend-dot" />
            </g>
          )
        })}
      </svg>
      <div className="trend-labels">
        {(labels.length ? labels : series.map((_, index) => `#${index + 1}`)).map((label, index) => (
          <span key={`${label}-${index}`}>{label}</span>
        ))}
      </div>
    </div>
  )
}

export function DualAxisChart({ items = [], barKey, lineKey, labelsKey = 'label', height = 220 }) {
  const width = 640
  const padding = 22
  const top = 18
  const bottom = 34
  const chartHeight = height - top - bottom
  const maxBar = Math.max(...items.map((item) => Number(item?.[barKey] || 0)), 1)
  const maxLine = Math.max(...items.map((item) => Number(item?.[lineKey] || 0)), 100)
  const slotWidth = items.length > 0 ? (width - padding * 2) / items.length : 0
  const barWidth = Math.min(26, slotWidth * 0.42)
  const linePoints = items.map((item, index) => {
    const x = padding + slotWidth * index + slotWidth / 2
    const value = Number(item?.[lineKey] || 0)
    const y = top + chartHeight - (value / maxLine) * chartHeight
    return `${x},${y}`
  })
  const linePath = linePoints.length ? `M${linePoints.join(' L')}` : ''

  return (
    <div className="trend-card dual-axis-card">
      <svg viewBox={`0 0 ${width} ${height}`} className="trend-svg" preserveAspectRatio="none">
        {[0, 1, 2, 3].map((tick) => {
          const y = top + (chartHeight / 3) * tick
          return <line key={tick} x1={padding} x2={width - padding} y1={y} y2={y} className="trend-grid-line" />
        })}
        {items.map((item, index) => {
          const value = Number(item?.[barKey] || 0)
          const x = padding + slotWidth * index + (slotWidth - barWidth) / 2
          const barHeight = (value / maxBar) * chartHeight
          const y = top + chartHeight - barHeight
          return <rect key={`bar-${index}`} x={x} y={y} width={barWidth} height={Math.max(barHeight, 3)} rx="10" className="dual-axis-bar" />
        })}
        {linePath ? <path d={linePath} fill="none" stroke="#1f6fb2" strokeWidth="3" strokeLinecap="round" className="trend-line" /> : null}
        {items.map((item, index) => {
          const x = padding + slotWidth * index + slotWidth / 2
          const value = Number(item?.[lineKey] || 0)
          const y = top + chartHeight - (value / maxLine) * chartHeight
          return <circle key={`dot-${index}`} cx={x} cy={y} r="4.5" className="dual-axis-dot" />
        })}
      </svg>
      <div className="dual-axis-legend">
        <span><i className="legend-bar" />尝试次数</span>
        <span><i className="legend-line" />正确率</span>
      </div>
      <div className="trend-labels">
        {items.map((item, index) => (
          <span key={`${item?.[labelsKey] || index}-${index}`}>{item?.[labelsKey] || `#${index + 1}`}</span>
        ))}
      </div>
    </div>
  )
}

export function RankedBars({ items = [], getLabel, getValue, suffix = '', tone = 'blue', emptyText = '暂无数据' }) {
  const max = Math.max(...items.map((item) => Number(getValue(item) || 0)), 1)
  if (!items.length) {
    return <div className="t-empty">{emptyText}</div>
  }
  return (
    <div className="ranked-bars">
      {items.map((item, index) => {
        const value = Number(getValue(item) || 0)
        const width = `${Math.max(8, (value / max) * 100)}%`
        return (
          <div className="ranked-bar-row" key={`${getLabel(item)}-${index}`}>
            <div className="ranked-bar-head">
              <span>{getLabel(item)}</span>
              <strong>{value}{suffix}</strong>
            </div>
            <div className="ranked-bar-track">
              <div className={`ranked-bar-fill ${tone}`} style={{ width }} />
            </div>
          </div>
        )
      })}
    </div>
  )
}

export function PhaseHeatmap({ phases = [], scenes = [] }) {
  if (!scenes.length) return <div className="t-empty">暂无场景诊断数据</div>
  const maxHeat = Math.max(...scenes.map((item) => Number(item.wrongCount || 0)), 1)
  const orderedPhases = phases.length ? phases.map((item) => item.phase) : [...new Set(scenes.map((item) => item.phase))]
  return (
    <div className="heatmap-grid">
      {orderedPhases.map((phase) => (
        <div className="heatmap-phase" key={phase}>
          <div className="heatmap-phase-head">
            <strong>{phase}</strong>
            <span>{scenes.filter((item) => item.phase === phase).reduce((sum, item) => sum + (item.wrongCount || 0), 0)} 次失误</span>
          </div>
          <div className="heatmap-cells">
            {scenes.filter((item) => item.phase === phase).map((scene) => {
              const intensity = Math.max(0.12, Number(scene.wrongCount || 0) / maxHeat)
              return (
                <div
                  key={scene.sceneId}
                  className="heatmap-cell"
                  style={{ '--cell-alpha': intensity }}
                  title={`${scene.title} · 错误率 ${Math.round(scene.errorRate || 0)}%`}
                >
                  <span>{scene.title}</span>
                  <strong>{Math.round(scene.errorRate || 0)}%</strong>
                  <small>{scene.wrongCount || 0} 次失误</small>
                </div>
              )
            })}
          </div>
        </div>
      ))}
    </div>
  )
}

export function AttemptPulse({ attempts = [] }) {
  if (!attempts.length) {
    return <div className="t-empty">暂无活跃记录</div>
  }
  return (
    <div className="attempt-pulse">
      {attempts.slice(0, 12).map((item, index) => {
        const total = item.scienceTotal || 0
        const rate = total ? (item.scienceCorrect / total) * 100 : 0
        const level = rate >= 80 ? 'high' : rate >= 50 ? 'mid' : 'low'
        return (
          <div className={`attempt-pulse-cell ${level}`} key={`${item.id}-${index}`} style={{ animationDelay: `${index * 80}ms` }}>
            <span>{item.student || item.storyTitle || `记录 ${index + 1}`}</span>
            <strong>{formatPercent(rate)}</strong>
          </div>
        )
      })}
    </div>
  )
}

export function MetricStrip({ items = [] }) {
  return (
    <div className="metric-strip">
      {items.map((item) => (
        <div className="metric-strip-item" key={item.label}>
          <span>{item.label}</span>
          <strong>{item.value}</strong>
          {item.hint ? <small>{item.hint}</small> : null}
        </div>
      ))}
    </div>
  )
}

export function ActivityFeed({ items = [] }) {
  if (!items.length) {
    return <div className="t-empty">暂无活动记录</div>
  }
  return (
    <div className="activity-feed">
      {items.map((item, index) => (
        <div key={`${item.type || 'activity'}-${item.title}-${index}`} className="activity-feed-row">
          <div className="activity-feed-dot" />
          <div className="activity-feed-copy">
            <strong>{item.title}</strong>
            <span>{item.subtitle || '-'}</span>
          </div>
          <time>{item.time ? new Date(item.time).toLocaleString('zh-CN') : '-'}</time>
        </div>
      ))}
    </div>
  )
}
