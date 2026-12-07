import { NavLink, useNavigate } from 'react-router-dom'
import Logo from './Logo.jsx'
import Icon from './Icon.jsx'
import LanguageToggle from '../i18n/LanguageToggle.jsx'
import { useI18n } from '../i18n/LanguageContext.jsx'

/** شريط التنقل في الصفحات العامة (عن المنصة / إزاي بتشتغل) */
export default function PublicNav() {
  const navigate = useNavigate()
  const { t } = useI18n()

  return (
    <header className="pub-nav">
      <NavLink to="/about" className="pub-logo">
        <Logo size={38} showTag />
      </NavLink>

      <nav className="pub-links">
        <NavLink to="/about">{t('publicNav.about')}</NavLink>
        <NavLink to="/how-it-works">{t('publicNav.how')}</NavLink>
      </nav>

      <div className="pub-nav-end">
        <LanguageToggle />
        <button type="button" className="btn btn-grad btn-sm" onClick={() => navigate('/dashboard')}>
          <Icon name="user" size={14} /> {t('publicNav.account')}
        </button>
      </div>
    </header>
  )
}
