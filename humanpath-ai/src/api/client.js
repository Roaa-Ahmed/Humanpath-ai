/**
 * عميل الـ API
 * ----------------
 * - من غير VITE_API_BASE: كل الدوال بترجّع الـ mock الجاهز (src/data/mock/api.json).
 * - مع VITE_API_BASE: بيكلّم الـ backend الحقيقي، ولو أي request فشل بيرجع للـ mock
 *   عشان الديمو ما يقفش في نص العرض.
 *
 * شكل الردود مطابق لعقد الـ backend بالحرف:
 *   POST /api/runs                     -> {run_id, run_number, status}
 *   GET  /api/runs/{id}                -> التشغيل، والملخص جواه في summary
 *   GET  /api/runs/{id}/agents         -> [{id, persona, status, current_step, current_action, progress}]
 *   GET  /api/runs/{id}/issues         -> [{code, severity, category, title, found_by, ...}]
 *   GET  /api/runs/{id}/events         -> SSE: run_status, agent_update, step, issue_found, run_completed
 *   POST /api/runs/{id}/retest         -> {run_id, run_number, parent_run_id}
 *   GET  /api/compare?base=&target=    -> {base, target, delta, issues, persona_delta}
 *
 * كل حاجة بتيجي من الـ backend بتتظبط هنا قبل ما توصل للصفحات:
 *   - الملخص بيتفك من run.summary
 *   - كل مشكلة بتاخد id (الـ backend بيرجّع code بس)
 *   - المقارنة بتتحوّل لشكل الصفحة (base.ux_score بدل base.summary.ux_score)
 */
import mockAr from '../data/mock/api.json'
import mockEn from '../data/mock/api.en.json'

const RAW_BASE = import.meta.env.VITE_API_BASE || ''
export const API_BASE = RAW_BASE.replace(/\/+$/, '')
export const isLive = API_BASE.length > 0

const RUN_KEY = 'humanpath.run'
const COMPARE_KEY = 'humanpath.compare'
const TIMEOUT_MS = 8000
const MOCK_DELAY_MS = 220

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms))
const currentLang = () =>
  typeof document !== 'undefined' && document.documentElement.lang === 'en' ? 'en' : 'ar'

/** الـ mock بلغة الواجهة الحالية */
export const getMock = () => (currentLang() === 'en' ? mockEn : mockAr)

/* ------------------------- التشغيل الحالي ------------------------- */

const readStorage = (key) => {
  try {
    return window.localStorage.getItem(key)
  } catch {
    return null
  }
}

const writeStorage = (key, value) => {
  try {
    window.localStorage.setItem(key, value)
  } catch {
    /* التخزين مقفول — بنكمل بالذاكرة */
  }
}

export function getCurrentRunId() {
  return readStorage(RUN_KEY) || getMock().run.run_id
}

/** بيانات التشغيل (اللينك، الوقت، المدة) اللي الواجهة محتاجاها في الهيدر */
export function getRunMeta() {
  const saved = readStorage(`${RUN_KEY}.meta`)
  if (saved) {
    try {
      return JSON.parse(saved)
    } catch {
      /* بنرجع للـ mock */
    }
  }
  return getMock().run
}

function rememberRun(meta) {
  writeStorage(RUN_KEY, meta.run_id)
  writeStorage(`${RUN_KEY}.meta`, JSON.stringify(meta))
}

/* ------------------------- نداء الـ backend ------------------------- */

async function request(path, { method = 'GET', body } = {}) {
  const controller = new AbortController()
  const timer = setTimeout(() => controller.abort(), TIMEOUT_MS)
  try {
    const response = await fetch(`${API_BASE}${path}`, {
      method,
      signal: controller.signal,
      headers: body ? { 'Content-Type': 'application/json' } : undefined,
      body: body ? JSON.stringify(body) : undefined,
    })
    if (!response.ok) throw new Error(`${response.status} ${response.statusText}`)
    return await response.json()
  } finally {
    clearTimeout(timer)
  }
}

const fallback = (name, error) => {
  console.warn(`[api] ${name} فشل، هنشتغل على الـ mock:`, error)
}

/** مدة التشغيل بالثواني من وقت البداية والنهاية */
const durationOf = (run) => {
  if (!run || !run.created_at || !run.completed_at) return undefined
  const ms = new Date(run.completed_at).getTime() - new Date(run.created_at).getTime()
  return Number.isFinite(ms) && ms > 0 ? Math.round(ms / 1000) : undefined
}

/* ------------------------------ الدوال ------------------------------ */

/** إنشاء اختبار جديد */
export async function createRun({
  url,
  goal = 'signup',
  scenario_id = 'scenario_signup',
  personas = [],
  confirm_ownership = true,
}) {
  const payload = { url, goal, scenario_id, personas, confirm_ownership }

  if (isLive) {
    try {
      const created = await request('/api/runs', { method: 'POST', body: payload })
      rememberRun({
        ...getMock().run,
        ...created,
        ...payload,
        duration_seconds: 0,
        started_at: new Date().toISOString(),
      })
      return created
    } catch (error) {
      fallback('createRun', error)
    }
  }

  await sleep(MOCK_DELAY_MS)
  const base = getMock().run
  const created = {
    run_id: base.run_id,
    run_number: base.run_number,
    status: 'running',
  }
  rememberRun({ ...base, ...created, ...payload, started_at: base.started_at })
  return created
}

/** كل التشغيلات — مستخدمة في المقارنة عشان نلاقي آخر تشغيلين */
export async function getRuns() {
  if (isLive) {
    try {
      const data = await request('/api/runs')
      return data.runs || []
    } catch (error) {
      fallback('getRuns', error)
    }
  }
  await sleep(MOCK_DELAY_MS)
  return []
}

/**
 * ملخص التشغيل: الدرجة، المهام، المشاكل، توزيع الخطورة.
 * الـ backend بيرجّع التشغيل كله والملخص جواه في summary، والصفحات بتقرا الملخص على طول.
 */
export async function getRun(runId = getCurrentRunId()) {
  if (isLive) {
    try {
      const run = await request(`/api/runs/${runId}`)
      if (run && run.summary) {
        const duration = durationOf(run)
        rememberRun({
          ...getRunMeta(),
          run_id: run.run_id || runId,
          url: run.url,
          personas: run.personas,
          status: run.status,
          ...(duration ? { duration_seconds: duration } : {}),
        })
        return {
          ...run.summary,
          run_id: run.run_id || runId,
          url: run.url,
          personas: run.personas,
          status: run.status,
          duration_seconds: duration,
        }
      }
      // لو رجع ملخص جاهز على طول
      if (run && typeof run.ux_score === 'number') return run
    } catch (error) {
      fallback('getRun', error)
    }
  }
  await sleep(MOCK_DELAY_MS)
  return getMock().summary
}

/** حالة الوكلاء لحظة بلحظة */
export async function getAgents(runId = getCurrentRunId()) {
  if (isLive) {
    try {
      return await request(`/api/runs/${runId}/agents`)
    } catch (error) {
      fallback('getAgents', error)
    }
  }
  await sleep(MOCK_DELAY_MS)
  return getMock().agents
}

/** المشاكل المرصودة — بنضمن إن كل مشكلة ليها id للروابط و لمفاتيح React */
export async function getIssues(runId = getCurrentRunId()) {
  if (isLive) {
    try {
      const data = await request(`/api/runs/${runId}/issues`)
      const list = Array.isArray(data) ? data : data.issues || []
      return list.map((issue) => ({ ...issue, id: issue.id || issue.code }))
    } catch (error) {
      fallback('getIssues', error)
    }
  }
  await sleep(MOCK_DELAY_MS)
  return getMock().issues
}

/** تشغيل تاني بعد الإصلاحات — بيرجّع التشغيل الجديد ويحفظ المقارنة */
export async function retest(runId = getCurrentRunId()) {
  if (isLive) {
    try {
      const created = await request(`/api/runs/${runId}/retest`, { method: 'POST' })
      writeStorage(COMPARE_KEY, JSON.stringify({ base: runId, target: created.run_id }))
      rememberRun({
        ...getRunMeta(),
        run_id: created.run_id,
        status: 'running',
        duration_seconds: 0,
        started_at: new Date().toISOString(),
      })
      return created
    } catch (error) {
      fallback('retest', error)
    }
  }
  await sleep(MOCK_DELAY_MS)
  return { run_id: runId, status: 'running' }
}

/** شكل التشغيل اللي صفحة المقارنة بتقراه */
const flattenRun = (run) => {
  const summary = (run && run.summary) || {}
  return {
    run_id: (run && (run.run_id || run.id)) || '',
    ux_score: summary.ux_score ?? (run && run.ux_score) ?? 0,
    issues_total: summary.issues_total ?? (run && run.issues_total) ?? 0,
    tasks_completed: summary.tasks_completed ?? (run && run.tasks_completed) ?? 0,
    tasks_total: summary.tasks_total ?? (run && run.tasks_total) ?? 0,
    created_at: run && run.created_at,
  }
}

/** آخر تشغيلين اتعملوا فعلاً — أساس المقارنة */
async function resolvePair(base, target) {
  if (base && target) return [base, target]

  const saved = readStorage(COMPARE_KEY)
  if (saved) {
    try {
      const pair = JSON.parse(saved)
      if (pair.base && pair.target) return [pair.base, pair.target]
    } catch {
      /* بنكمل */
    }
  }

  const runs = await getRuns()
  const done = runs.filter((run) => run.status === 'completed' && run.summary)
  if (done.length >= 2) {
    const [newest, second] = done
    if (newest.parent_run_id === second.run_id) return [second.run_id, newest.run_id]
    return [second.run_id, newest.run_id]
  }
  if (done.length === 1 && done[0].parent_run_id) {
    const parent = runs.find((run) => run.run_id === done[0].parent_run_id)
    if (parent) return [parent.run_id, done[0].run_id]
  }
  return null
}

/** مقارنة قبل وبعد */
export async function getCompare(base, target) {
  const mock = getMock().compare

  if (isLive) {
    try {
      const pair = await resolvePair(base, target)
      if (pair) {
        const data = await request(
          `/api/compare?base=${encodeURIComponent(pair[0])}&target=${encodeURIComponent(pair[1])}`
        )
        writeStorage(COMPARE_KEY, JSON.stringify({ base: pair[0], target: pair[1] }))
        const fixed = (data.issues && data.issues.fixed) || []
        const baseIssues = (data.base && data.base.issues) || []
        return {
          base: flattenRun(data.base),
          target: flattenRun(data.target),
          delta: data.delta || {},
          issues: data.issues || { fixed: [], remaining: [], new: [] },
          persona_delta: data.persona_delta || {},
          // عناوين المشاكل اللي اتصلحت — بتغذّي "إيه اللي اتغير" في صفحة المقارنة
          changes: baseIssues.filter((issue) => fixed.includes(issue.code)).map((issue) => issue.title),
          live: true,
        }
      }
    } catch (error) {
      fallback('getCompare', error)
    }
  }

  await sleep(MOCK_DELAY_MS)
  return mock
}

/**
 * متابعة التشغيل لحظة بلحظة عن طريق SSE.
 * بيرجّع دالة بتقفل الاتصال. لو الـ SSE مش متاح، الصفحة بتكمل بالـ polling.
 *
 * handlers = { onEvent, onRunStatus, onAgentUpdate, onStep, onIssueFound, onCompleted }
 */
export function subscribeToRun(runId = getCurrentRunId(), handlers = {}) {
  if (!isLive || typeof window === 'undefined' || typeof window.EventSource === 'undefined') {
    return () => {}
  }

  const source = new EventSource(`${API_BASE}/api/runs/${runId}/events`)
  const names = {
    run_status: 'onRunStatus',
    agent_update: 'onAgentUpdate',
    step: 'onStep',
    issue_found: 'onIssueFound',
    run_completed: 'onCompleted',
  }

  const listeners = Object.entries(names).map(([name, handlerName]) => {
    const listener = (event) => {
      let payload
      try {
        payload = JSON.parse(event.data)
      } catch {
        return
      }
      handlers.onEvent?.(payload)
      handlers[handlerName]?.(payload)
      if (name === 'run_completed') source.close()
    }
    source.addEventListener(name, listener)
    return [name, listener]
  })

  return () => {
    listeners.forEach(([name, listener]) => source.removeEventListener(name, listener))
    source.close()
  }
}
