import { useI18n } from '../i18n/LanguageContext.jsx'

/** شعار HumanPath AI: الحرف المموّج + الاسم */
export default function Logo({ size = 40, showTag = false, className = '' }) {
  const { t } = useI18n()

  return (
    <div className={`logo ${className}`}>
      <svg width={size} height={size} viewBox="0 0 64 64" aria-hidden="true" className="logo-mark">
        <defs>
          <linearGradient id="logoGrad" x1="0" y1="0" x2="1" y2="1">
            <stop offset="0%" stopColor="#8B5CF6" />
            <stop offset="55%" stopColor="#6366F1" />
            <stop offset="100%" stopColor="#38BDF8" />
          </linearGradient>
        </defs>
        <path
          d="M14 50V24c0-9 15-9 15 0v2c0 8 6 8 6 0v-2c0-9 15-9 15 0v26"
          fill="none"
          stroke="url(#logoGrad)"
          strokeWidth="9.5"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
      </svg>

      <div className="logo-text">
        <span className="logo-name">
          HumanPath <b>AI</b>
        </span>
        {showTag && <span className="logo-tag">{t('common.brandTag')}</span>}
      </div>
    </div>
  )
}
