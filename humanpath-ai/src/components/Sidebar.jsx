import { NavLink } from 'react-router-dom'
import Icon from './Icon.jsx'
import Logo from './Logo.jsx'
import RobotMascot from './RobotMascot.jsx'
import { useI18n } from '../i18n/LanguageContext.jsx'
import { useContent } from '../data/content.js'

const NAV = [
  { to: '/dashboard', key: 'overview', icon: 'overview' },
  { to: '/projects', key: 'projects', icon: 'projects' },
  { to: '/new-test', key: 'newTest', icon: 'plus' },
  { to: '/report', key: 'testRuns', icon: 'runs' },
  { to: '/comparison', key: 'comparisons', icon: 'compare' },
]

const NAV_BOTTOM = [
  { to: '/settings', key: 'settings', icon: 'settings' },
  { to: '/how-it-works', key: 'help', icon: 'help' },
]

/** القائمة الجانبية — موجودة في كل شاشات التطبيق */
export default function Sidebar() {
  const { t } = useI18n()
  const { user } = useContent()

  return (
    <aside className="sidebar">
      <NavLink to="/dashboard" className="sidebar-logo">
        <Logo size={38} showTag />
      </NavLink>

      <nav className="sidebar-nav">
        {NAV.map((item) => (
          <NavLink
            key={item.to}
            to={item.to}
            className={({ isActive }) => `nav-item ${isActive ? 'is-active' : ''}`}
          >
            <Icon name={item.icon} size={18} />
            <span>{t(`nav.${item.key}`)}</span>
          </NavLink>
        ))}
      </nav>

      <div className="sidebar-sep" />

      <nav className="sidebar-nav">
        {NAV_BOTTOM.map((item) => (
          <NavLink
            key={item.to}
            to={item.to}
            className={({ isActive }) => `nav-item ${isActive ? 'is-active' : ''}`}
          >
            <Icon name={item.icon} size={18} />
            <span>{t(`nav.${item.key}`)}</span>
          </NavLink>
        ))}
      </nav>

      <div className="sidebar-promo">
        <RobotMascot size={92} />
        <p>{t('nav.promo')}</p>
      </div>

      <div className="sidebar-user">
        <span className="avatar">{user.initial}</span>
        <div>
          <b>{user.name}</b>
          <small>{user.plan}</small>
        </div>
        <Icon name="chevron" size={15} className="flip-rtl" />
      </div>
    </aside>
  )
}
