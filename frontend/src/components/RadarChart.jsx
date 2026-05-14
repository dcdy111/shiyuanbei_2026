import { useState, useRef, useEffect, useId } from 'react'

const SPIRIT_KEYS = ['爱国', '创新', '求实', '奉献', '协同', '育人']
const COLORS = ['#ef4444', '#f97316', '#eab308', '#22c55e', '#3b82f6', '#8b5cf6']

export default function RadarChart({ scores = {}, size = 300, animated = true }) {
  const [progress, setProgress] = useState(animated ? 0 : 1)
  const frameRef = useRef(null)
  const rawId = useId()

  useEffect(() => {
    if (!animated) return
    const start = performance.now()
    const duration = 1200
    const animate = (now) => {
      const t = Math.min((now - start) / duration, 1)
      const ease = 1 - Math.pow(1 - t, 3)
      setProgress(ease)
      if (t < 1) frameRef.current = requestAnimationFrame(animate)
    }
    frameRef.current = requestAnimationFrame(animate)
    return () => cancelAnimationFrame(frameRef.current)
  }, [animated, scores])

  const maxScore = 10
  const cx = size / 2
  const cy = size / 2
  const radius = size * 0.38
  const labelRadius = size * 0.48
  const levels = 5

  const getPoint = (angle, r) => ({
    x: cx + r * Math.cos(angle - Math.PI / 2),
    y: cy + r * Math.sin(angle - Math.PI / 2),
  })

  const angleStep = (2 * Math.PI) / SPIRIT_KEYS.length

  const gridLevels = []
  for (let l = 1; l <= levels; l++) {
    const r = (radius * l) / levels
    const pts = SPIRIT_KEYS.map((_, i) => {
      const { x, y } = getPoint(i * angleStep, r)
      return `${x},${y}`
    }).join(' ')
    gridLevels.push(<polygon key={l} points={pts} fill="none" stroke="rgba(255,255,255,0.1)" strokeWidth="1" />)
  }

  const axes = SPIRIT_KEYS.map((_, i) => {
    const { x, y } = getPoint(i * angleStep, radius)
    return <line key={i} x1={cx} y1={cy} x2={x} y2={y} stroke="rgba(255,255,255,0.15)" strokeWidth="1" />
  })

  const values = SPIRIT_KEYS.map((key, i) => {
    const val = Math.max(0, Math.min(maxScore, scores[key] || 0))
    const r = (val / maxScore) * radius * progress
    return getPoint(i * angleStep, r)
  })

  const areaPts = values.map(p => `${p.x},${p.y}`).join(' ')
  const gradId = `radar-grad-${rawId.replace(/:/g, '')}`

  const labels = SPIRIT_KEYS.map((label, i) => {
    const { x, y } = getPoint(i * angleStep, labelRadius)
    const val = scores[label] || 0
    return (
      <g key={label}>
        <text
          x={x} y={y}
          textAnchor="middle"
          dominantBaseline="middle"
          fill="rgba(255,255,255,0.9)"
          fontSize="12"
          fontWeight="600"
        >
          {label}
        </text>
        {animated && (
          <text
            x={x} y={y + 14}
            textAnchor="middle"
            dominantBaseline="middle"
            fill={COLORS[i]}
            fontSize="11"
            fontWeight="700"
          >
            {typeof val === 'number' ? val.toFixed(0) : 0}
          </text>
        )}
      </g>
    )
  })

  const dots = values.map((p, i) => (
    <circle key={i} cx={p.x} cy={p.y} r="4" fill={COLORS[i]} />
  ))

  return (
    <svg width={size} height={size} viewBox={`0 0 ${size} ${size}`}>
      <defs>
        <radialGradient id={gradId} cx="50%" cy="50%" r="50%">
          <stop offset="0%" stopColor="rgba(59,130,246,0.3)" />
          <stop offset="100%" stopColor="rgba(59,130,246,0.05)" />
        </radialGradient>
      </defs>
      {gridLevels}
      {axes}
      <polygon
        points={areaPts}
        fill={`url(#${gradId})`}
        stroke="rgba(255,255,255,0.5)"
        strokeWidth="2"
        strokeLinejoin="round"
      />
      {dots}
      {labels}
    </svg>
  )
}

export { SPIRIT_KEYS, COLORS }
