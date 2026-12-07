import ar from './mock-data.json'
import en from './mock-data.en.json'
import { useI18n } from '../i18n/LanguageContext.jsx'

/** المحتوى الوهمي حسب اللغة (نفس الشكل في الملفين) */
export function getContent(lang) {
  return lang === 'en' ? en : ar
}

export function useContent() {
  const { lang } = useI18n()
  return getContent(lang)
}
