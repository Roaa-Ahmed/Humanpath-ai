import { Link, useNavigate } from 'react-router-dom'
import { motion } from 'framer-motion'
import Logo from '../components/Logo.jsx'
import RobotMascot from '../components/RobotMascot.jsx'
import Icon from '../components/Icon.jsx'
import LanguageToggle from '../i18n/LanguageToggle.jsx'
import { useI18n } from '../i18n/LanguageContext.jsx'
import { useContent } from '../data/content.js'
import './auth.css'

/** شاشة الدخول — وزرار "جرّبي الديمو" بينقّل على طول لشاشة الاختبار */
export default function LoginPage() {
  const navigate = useNavigate()
  const { t } = useI18n()
  const { features } = useContent()

  return (
    <div className="auth">
      <div className="bg-blobs" aria-hidden="true">
        <i />
        <i />
        <i />
      </div>

      <div className="lang-float">
        <LanguageToggle />
      </div>

      <div className="auth-inner">
        <motion.section
          className="auth-side"
          initial={{ opacity: 0, x: -18 }}
          animate={{ opacity: 1, x: 0 }}
          transition={{ duration: 0.6, ease: [0.16, 1, 0.3, 1] }}
        >
          <Logo size={44} showTag />

          <h1>
            {t('login.heroTitleA')}
            <br />
            <span className="grad-text">{t('login.heroTitleB')}</span>
          </h1>
          <p className="auth-lead">{t('login.heroLead')}</p>

          <ul className="auth-feats">
            {features.map((feature) => (
              <li key={feature.title}>
                <span className="ico-wrap">
                  <Icon name={feature.icon} size={18} />
                </span>
                {feature.title}
              </li>
            ))}
          </ul>

          <div className="auth-robot">
            <RobotMascot size={290} />
          </div>
        </motion.section>

        <motion.section
          className="auth-card glass"
          initial={{ opacity: 0, y: 22 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.6, delay: 0.1, ease: [0.16, 1, 0.3, 1] }}
        >
          <Logo size={42} />
          <h2>{t('login.title')}</h2>
          <p className="sub">{t('login.subtitle')}</p>

          <form onSubmit={(event) => event.preventDefault()}>
            <label className="field">
              <Icon name="mail" size={16} />
              <input type="email" placeholder={t('login.email')} dir="ltr" />
            </label>

            <label className="field">
              <Icon name="lock" size={16} />
              <input type="password" placeholder={t('login.password')} dir="ltr" />
              <span className="eye">
                <Icon name="eye" size={16} />
              </span>
            </label>

            <div className="auth-row">
              <span className="checkbox">
                <input type="checkbox" defaultChecked />
                {t('login.remember')}
              </span>
              <span className="auth-link">{t('login.forgot')}</span>
            </div>

            <button
              type="submit"
              className="btn btn-grad auth-submit"
              onClick={() => navigate('/dashboard')}
            >
              <Icon name="arrowLeft" size={16} className="flip-rtl" /> {t('login.submit')}
            </button>
          </form>

          <div className="auth-divider">
            <span>{t('login.or')}</span>
          </div>

          <div className="auth-social">
            <button type="button" onClick={() => navigate('/dashboard')}>
              <span className="g-mark">G</span> {t('login.google')}
            </button>
            <button type="button" onClick={() => navigate('/dashboard')}>
              <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                <path d="M9 19c-5 1.5-5-2.5-7-3m14 6v-3.9a3.4 3.4 0 0 0-.9-2.6c3.1-.4 6.4-1.5 6.4-7A5.4 5.4 0 0 0 20 4.8 5 5 0 0 0 19.9 1S18.7.6 16 2.5a13.4 13.4 0 0 0-7 0C6.3.6 5.1 1 5.1 1A5 5 0 0 0 5 4.8 5.4 5.4 0 0 0 3.5 8.6c0 5.4 3.3 6.6 6.4 7a3.4 3.4 0 0 0-.9 2.6V22" />
              </svg>
              {t('login.github')}
            </button>
          </div>

          <button type="button" className="btn btn-white auth-demo" onClick={() => navigate('/testing')}>
            <Icon name="play" size={15} /> {t('login.demo')}
          </button>

          <p className="auth-foot">
            {t('login.noAccount')} <Link to="/signup">{t('login.signupLink')}</Link>
          </p>
          <p className="auth-note">{t('login.note')}</p>
        </motion.section>
      </div>
    </div>
  )
}
