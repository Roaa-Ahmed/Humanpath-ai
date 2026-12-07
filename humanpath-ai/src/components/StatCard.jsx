import Icon from './Icon.jsx'

/** كارت إحصائية في الرئيسية */
export default function StatCard({ icon, value, label, tone = 'brand', suffix }) {
  return (
    <div className="stat">
      <span className={`stat-icon tone-${tone}`}>
        <Icon name={icon} size={20} />
      </span>
      <div>
        <b className="stat-value">
          {value}
          {suffix && <small>{suffix}</small>}
        </b>
        <span className="stat-label">{label}</span>
      </div>
    </div>
  )
}
