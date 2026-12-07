import { useI18n } from '../i18n/LanguageContext.jsx'

/** شريحة الخطورة: critical | high | medium | low */
export default function SeverityChip({ level = 'medium' }) {
  const { t } = useI18n()
  return <span className={`sev sev-${level}`}>{t(`severity.${level}`)}</span>
}
