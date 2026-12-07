import { motion } from 'framer-motion'

/** دايرة تقدّم متدرجة: <Donut value={72}><b>72</b></Donut> */
export default function Donut({
  value = 0,
  size = 120,
  stroke = 11,
  from = '#8b5cf6',
  to = '#3b82f6',
  track = 'rgba(109, 40, 217, 0.12)',
  children,
  gradientId = 'donutGrad',
}) {
  const r = (size - stroke) / 2
  const c = 2 * Math.PI * r

  return (
    <div className="donut" style={{ width: size, height: size }}>
      <svg width={size} height={size} viewBox={`0 0 ${size} ${size}`} aria-hidden="true">
        <defs>
          <linearGradient id={gradientId} x1="0" y1="0" x2="1" y2="1">
            <stop offset="0%" stopColor={from} />
            <stop offset="100%" stopColor={to} />
          </linearGradient>
        </defs>
        <circle cx={size / 2} cy={size / 2} r={r} fill="none" stroke={track} strokeWidth={stroke} />
        <motion.circle
          cx={size / 2}
          cy={size / 2}
          r={r}
          fill="none"
          stroke={`url(#${gradientId})`}
          strokeWidth={stroke}
          strokeLinecap="round"
          strokeDasharray={c}
          transform={`rotate(-90 ${size / 2} ${size / 2})`}
          initial={{ strokeDashoffset: c }}
          animate={{ strokeDashoffset: c * (1 - Math.min(value, 100) / 100) }}
          transition={{ duration: 1.4, ease: [0.16, 1, 0.3, 1] }}
        />
      </svg>
      <div className="donut-center">{children}</div>
    </div>
  )
}
