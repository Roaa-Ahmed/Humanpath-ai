/** أدوات تنسيق صغيرة: التاريخ، المدة، النِسب، وأسماء الـ persona */

export const formatDateTime = (iso, lang) => {
  if (!iso) return ''
  try {
    return new Intl.DateTimeFormat(lang === 'en' ? 'en-US' : 'ar-EG', {
      day: 'numeric',
      month: 'long',
      year: 'numeric',
      hour: 'numeric',
      minute: '2-digit',
      numberingSystem: 'latn',
    }).format(new Date(iso))
  } catch {
    return ''
  }
}

export const formatDuration = (seconds) => ({
  m: Math.floor((seconds || 0) / 60),
  s: Math.round((seconds || 0) % 60),
})

export const percent = (part, whole) => (whole ? Math.round((part / whole) * 100) : 0)

/** +20 / -3 / 0 */
export const signed = (value) => {
  const number = Number(value) || 0
  return number > 0 ? `+${number}` : `${number}`
}

/** اسم الـ persona اللي جاي من الـ API، ولو مش معروف بنعرضه زي ما هو */
export const personaLabel = (t, id) => {
  if (!id) return ''
  const key = `persona.${id}`
  const value = t(key)
  return value === key ? String(id).replace(/_/g, ' ') : value
}

export const categoryLabel = (t, id) => {
  if (!id) return ''
  const key = `category.${id}`
  const value = t(key)
  return value === key ? String(id) : value
}
