import { useNavigate } from 'react-router-dom'
import Icon from '../components/Icon.jsx'
import { useI18n } from '../i18n/LanguageContext.jsx'
import { useContent } from '../data/content.js'
import './app.css'

/** الإعدادات — بسيطة للديمو */
export default function SettingsPage() {
  const navigate = useNavigate()
  const { t } = useI18n()
  const { user } = useContent()

  return (
    <div className="settings">
      <header className="page-head">
        <div>
          <h1>{t('settings.title')}</h1>
          <p className="muted tiny">{t('settings.sub')}</p>
        </div>
      </header>

      <section className="panel">
        <h3 className="panel-title">
          <Icon name="user" size={16} /> {t('settings.account')}
        </h3>
        <div className="settings-user">
          <span className="avatar is-lg">{user.initial}</span>
          <div>
            <b>{user.name}</b>
            <small className="muted">{user.plan}</small>
          </div>
        </div>

        <div className="settings-fields">
          <label className="field">
            <Icon name="user" size={15} />
            <input defaultValue={user.name} />
          </label>
          <label className="field">
            <Icon name="mail" size={15} />
            <input defaultValue="roaa@example.com" dir="ltr" />
          </label>
        </div>
      </section>

      <section className="panel">
        <h3 className="panel-title">
          <Icon name="bell" size={16} /> {t('settings.notifications')}
        </h3>
        <ul className="toggle-list">
          <li>
            <span>{t('settings.n1')}</span>
            <input type="checkbox" defaultChecked />
          </li>
          <li>
            <span>{t('settings.n2')}</span>
            <input type="checkbox" defaultChecked />
          </li>
          <li>
            <span>{t('settings.n3')}</span>
            <input type="checkbox" />
          </li>
        </ul>
      </section>

      <button type="button" className="btn btn-white" onClick={() => navigate('/')}>
        <Icon name="arrowLeft" size={14} className="flip-rtl" /> {t('settings.logout')}
      </button>
    </div>
  )
}
