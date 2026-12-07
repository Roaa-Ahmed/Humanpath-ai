import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react'
import { strings } from './strings.js'

const STORAGE_KEY = 'humanpath.lang'
const DEFAULT_LANG = 'en'

const LanguageContext = createContext(null)

const readPath = (dict, path) =>
  path.split('.').reduce((acc, key) => (acc && acc[key] !== undefined ? acc[key] : undefined), dict)

/**
 * بيحفظ اللغة، بيظبط dir و lang على <html>،
 * وبيوفّر t('namespace.key', { متغير }) لكل الشاشات.
 */
export function LanguageProvider({ children }) {
  const [lang, setLang] = useState(() => {
    if (typeof window === 'undefined') return DEFAULT_LANG
    const saved = window.localStorage.getItem(STORAGE_KEY)
    return saved === 'en' || saved === 'ar' ? saved : DEFAULT_LANG
  })

  useEffect(() => {
    const dir = lang === 'ar' ? 'rtl' : 'ltr'
    document.documentElement.lang = lang
    document.documentElement.dir = dir
    document.body?.setAttribute('data-lang', lang)
    document.title = strings[lang]?.meta?.title || document.title
    try {
      window.localStorage.setItem(STORAGE_KEY, lang)
    } catch {
      /* التخزين مقفول في بعض المتصفحات — مش مشكلة */
    }
  }, [lang])

  const t = useCallback(
    (path, vars) => {
      let out = readPath(strings[lang], path)
      if (out === undefined) out = readPath(strings[DEFAULT_LANG], path)
      if (out === undefined) return path
      if (typeof out !== 'string' || !vars) return out
      return Object.entries(vars).reduce(
        (acc, [key, value]) => acc.split(`{${key}}`).join(String(value)),
        out
      )
    },
    [lang]
  )

  const value = useMemo(
    () => ({
      lang,
      dir: lang === 'ar' ? 'rtl' : 'ltr',
      isRTL: lang === 'ar',
      setLang,
      toggleLang: () => setLang((current) => (current === 'ar' ? 'en' : 'ar')),
      t,
    }),
    [lang, t]
  )

  return <LanguageContext.Provider value={value}>{children}</LanguageContext.Provider>
}

export function useI18n() {
  const ctx = useContext(LanguageContext)
  if (!ctx) throw new Error('useI18n must be used inside <LanguageProvider>')
  return ctx
}
