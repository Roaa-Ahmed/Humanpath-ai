import { Outlet, useNavigate } from 'react-router-dom'
import Sidebar from './Sidebar.jsx'
import Icon from './Icon.jsx'
import LanguageToggle from '../i18n/LanguageToggle.jsx'
import { useI18n } from '../i18n/LanguageContext.jsx'
import { useContent } from '../data/content.js'
import { isLive } from '../api/client.js'

/** الهيكل: سايدبار + شريط علوي + محتوى الصفحة */
export default function AppShell() {
  const navigate = useNavigate()
  const { t, lang } = useI18n()
  const { user } = useContent()

  return (
    <div className="shell">
      <div className="bg-blobs" aria-hidden="true">
        <i />
        <i />
        <i />
      </div>

      <Sidebar />

      <div className="shell-main">
        <header className="topbar">
          <LanguageToggle />
          <button type="button" className="topbar-icon" aria-label={t('nav.notifications')}>
            <Icon name="bell" size={19} />
            <span className="dot" />
          </button>
          <button
            type="button"
            className="avatar avatar-btn"
            onClick={() => navigate('/settings')}
            aria-label={t('nav.account')}
          >
            {user.initial}
          </button>
        </header>

        <main className="page">
          <Outlet />
        </main>

        <footer className="app-foot">
          {isLive
            ? lang === 'en'
              ? 'HumanPath AI — demo build · results come from the local FastAPI backend'
              : 'HumanPath AI — نسخة تجريبية · النتائج جاية من الباك إند المحلي'
            : t('common.footer')}
        </footer>
      </div>
    </div>
  )
}
