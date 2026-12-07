import Icon from '../components/Icon.jsx'
import { useI18n } from './LanguageContext.jsx'

/** زرار تبديل اللغة (عربي / English) */
export default function LanguageToggle({ className = '' }) {
  const { lang, toggleLang, t } = useI18n()

  return (
    <button
      type="button"
      className={`lang-toggle ${className}`}
      onClick={toggleLang}
      aria-label={t('lang.aria')}
      title={t('lang.aria')}
    >
      <Icon name="globe" size={14} />
      <span>{t('lang.switch')}</span>
      <b className="lang-code">{lang.toUpperCase()}</b>
    </button>
  )
}
