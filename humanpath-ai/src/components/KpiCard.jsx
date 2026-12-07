/** كارت مؤشر في تقرير الاختبار */
export default function KpiCard({ label, value, hint, tone = 'brand', bar, children }) {
  return (
    <div className={`kpi kpi-${tone}`}>
      {children}
      <div className="kpi-body">
        <b className="kpi-value">{value}</b>
        <span className="kpi-label">{label}</span>
        {hint && <span className="kpi-hint">{hint}</span>}
        {typeof bar === 'number' && (
          <div
            className={`bar kpi-bar ${tone === 'good' ? 'is-good' : tone === 'bad' ? 'is-bad' : ''}`}
          >
            <span style={{ width: `${bar}%` }} />
          </div>
        )}
      </div>
    </div>
  )
}
