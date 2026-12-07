import { createContext, useCallback, useContext, useMemo, useState } from 'react'

const STORAGE_KEY = 'humanpath.site'
const SiteContext = createContext(null)

/** بيحوّل اللي المستخدم كتبه لرابط نضيف، وبيرجّع '' لو مش صالح */
export function normalizeUrl(input) {
  const raw = String(input || '').trim()
  if (!raw) return ''
  // مدخلات غلط: مسافات جوه اللينك، أو أكتر من بروتوكول واحد
  if (/\s/.test(raw)) return ''
  if (raw.split('://').length > 2) return ''
  const withProtocol = /^https?:\/\//i.test(raw) ? raw : `https://${raw}`
  try {
    const parsed = new URL(withProtocol)
    if (!parsed.hostname.includes('.')) return ''
    const path = parsed.pathname === '/' ? '' : parsed.pathname
    return `${parsed.origin}${path}`
  } catch {
    return ''
  }
}

/**
 * اللينك اللي المستخدم دخّله بيعيش هنا، وبيتخزّن في localStorage
 * عشان الريفريش واللينك المباشر ما يضربوش. لو مفيش لينك، بنرجع للـ mock.
 */
export function SiteProvider({ children, fallbackUrl }) {
  const [stored, setStored] = useState(() => {
    try {
      return window.localStorage.getItem(STORAGE_KEY) || ''
    } catch {
      return ''
    }
  })

  const url = normalizeUrl(stored) || fallbackUrl

  const submit = useCallback((input) => {
    const clean = normalizeUrl(input)
    if (!clean) return false
    setStored(clean)
    try {
      window.localStorage.setItem(STORAGE_KEY, clean)
    } catch {
      /* التخزين مقفول — بنكمل بالحالة في الذاكرة */
    }
    return true
  }, [])

  const reset = useCallback(() => {
    setStored('')
    try {
      window.localStorage.removeItem(STORAGE_KEY)
    } catch {
      /* ignore */
    }
  }, [])

  const value = useMemo(() => {
    let host = ''
    try {
      host = new URL(url).hostname.replace(/^www\./i, '')
    } catch {
      host = ''
    }
    const firstLabel = host.split('.')[0] || ''
    return {
      url,
      host,
      siteName: firstLabel ? firstLabel.charAt(0).toUpperCase() + firstLabel.slice(1) : '',
      submit,
      reset,
      isCustom: Boolean(normalizeUrl(stored)),
    }
  }, [url, stored, submit, reset])

  return <SiteContext.Provider value={value}>{children}</SiteContext.Provider>
}

export function useSite() {
  const ctx = useContext(SiteContext)
  if (!ctx) throw new Error('useSite must be used inside <SiteProvider>')
  return ctx
}
