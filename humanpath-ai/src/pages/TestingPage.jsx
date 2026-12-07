import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { motion } from 'framer-motion'
import Donut from '../components/Donut.jsx'
import AgentCard from '../components/AgentCard.jsx'
import ProgressSteps from '../components/ProgressSteps.jsx'
import RobotMascot from '../components/RobotMascot.jsx'
import Icon from '../components/Icon.jsx'
import { useI18n } from '../i18n/LanguageContext.jsx'
import { useContent } from '../data/content.js'
import { getAgents, getCurrentRunId, isLive, subscribeToRun } from '../api/client.js'
import { useSite } from '../app/SiteContext.jsx'
import './app.css'

const TOTAL_MS = 6400
const clamp = (value, min, max) => Math.min(max, Math.max(min, value))
const isCompleted = (status) => /done|complete/i.test(status || '')
const isWaiting = (status) => /pend|wait|queue/i.test(status || '')

/**
 * شاشة الاختبار الجاري.
 * في وضع الـ mock بنمثّل تقدّم الوكلاء بأنيميشن محلي،
 * ولو الـ backend شغّال بنسأل /api/runs/{id}/agents كل ثانيتين.
 */
export default function TestingPage() {
  const navigate = useNavigate()
  const { t } = useI18n()
  const { personas, liveSteps } = useContent()
  const site = useSite()

  const [elapsed, setElapsed] = useState(0)
  const [liveAgents, setLiveAgents] = useState(null)

  useEffect(() => {
    let alive = true
    const load = () =>
      getAgents()
        .then((list) => {
          if (alive && Array.isArray(list)) setLiveAgents(list)
        })
        .catch(() => {})

    load()

    // اللايف ستريم: الوكلاء بيتحدّثوا لحظة بلحظة بدل ما نسأل كل شوية
    const stopStream = subscribeToRun(getCurrentRunId(), {
      onAgentUpdate: (event) => {
        if (!alive) return
        setLiveAgents((previous) => {
          const list = Array.isArray(previous) ? [...previous] : []
          const index = list.findIndex((item) => item.id === event.id || item.persona === event.persona)
          const { type, ts, ...agent } = event
          const next = { ...(index >= 0 ? list[index] : {}), ...agent }
          if (index >= 0) list[index] = next
          else list.push(next)
          return list
        })
      },
      onCompleted: () => {
        if (alive) load()
      },
    })

    // شبكة أمان: لو الستريم اتقطع، بنسأل الـ backend كل ٦ ثواني
    const timer = isLive ? window.setInterval(load, 6000) : 0
    return () => {
      alive = false
      stopStream()
      if (timer) window.clearInterval(timer)
    }
  }, [])

  useEffect(() => {
    const start = performance.now()
    let frame = 0
    const tick = (now) => {
      const value = now - start
      setElapsed(value)
      if (value < TOTAL_MS + 400) frame = requestAnimationFrame(tick)
    }
    frame = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(frame)
  }, [])

  const agents = personas.map((persona) => ({
    ...persona,
    live: (liveAgents || []).find((item) => item.persona === persona.id) || null,
  }))

  const agentState = (agent) => {
    if (isLive && agent.live) {
      const status = isCompleted(agent.live.status)
        ? 'done'
        : isWaiting(agent.live.status)
          ? 'waiting'
          : 'running'
      return {
        status,
        progress: agent.live.progress ?? (status === 'done' ? 100 : 0),
        step: agent.live.current_action || '',
      }
    }
    if (elapsed < agent.startDelayMs) {
      return { status: 'waiting', progress: 0, step: t('testing.waiting') }
    }
    const raw = (elapsed - agent.startDelayMs) / agent.durationMs
    const status = raw >= 1 ? 'done' : 'running'
    const index = Math.min(agent.steps.length - 1, Math.floor(raw * agent.steps.length))
    return {
      status,
      progress: clamp(raw, 0, 1) * 100,
      step: status === 'done' ? t('testing.agentDone') : agent.steps[index],
    }
  }

  const states = agents.map(agentState)
  const allDone = agents.length > 0 && states.every((state) => state.status === 'done')
  const isDone = isLive ? allDone : elapsed >= TOTAL_MS

  const progress = isLive
    ? Math.round(states.reduce((sum, state) => sum + state.progress, 0) / (states.length || 1))
    : Math.min(100, Math.round((elapsed / TOTAL_MS) * 100))

  useEffect(() => {
    if (!isDone) return
    const timer = window.setTimeout(() => navigate('/report'), 1500)
    return () => window.clearTimeout(timer)
  }, [isDone, navigate])

  // في الوضع الحقيقي الخطوات بتتحرك مع تقدّم الوكلاء، مش مع مؤقت محلي
  const stepState = (index) => {
    if (isLive) {
      const marks = [12, 34, 72, 92]
      if (progress > marks[index]) return 'done'
      return progress > (marks[index - 1] ?? -1) ? 'active' : 'pending'
    }
    if (index === 0) return elapsed > 400 ? 'done' : 'active'
    if (index === 1) return elapsed > 1000 ? 'done' : elapsed > 400 ? 'active' : 'pending'
    if (index === 2) return elapsed > TOTAL_MS - 1200 ? 'done' : elapsed > 1000 ? 'active' : 'pending'
    return elapsed > TOTAL_MS - 1200 ? 'active' : 'pending'
  }

  const steps = liveSteps.map((step, index) => {
    const state = stepState(index)
    return {
      label: step.label,
      state,
      hint:
        state === 'done'
          ? t('testing.hintDone')
          : state === 'active'
            ? t('testing.hintActive')
            : t('testing.hintPending'),
    }
  })

  return (
    <div className="testing">
      <header className="page-head">
        <div>
          <Link className="back-link" to="/dashboard">
            <Icon name="arrowRight" size={14} className="flip-rtl" /> {t('testing.back')}
          </Link>
          <h1>{t('testing.title')}</h1>
          <p className="muted tiny">
            <span className="en">{site.url}</span> · {agents.length}
          </p>
        </div>
        <span className={`sev ${isDone ? 'sev-good' : 'sev-low'}`}>
          {isDone ? t('testing.statusDone') : t('testing.statusRunning')}
        </span>
      </header>

      <div className="testing-top">
        <section className="panel testing-hero">
          <RobotMascot size={150} />
          <div className="testing-hero-copy">
            <h2>{t('testing.heroTitle')}</h2>
            <p className="tiny muted">{t('testing.heroSub')}</p>
          </div>
          <Donut value={progress} size={132} stroke={12} gradientId="liveGrad">
            <b className="donut-num">{progress}%</b>
            <small className="donut-cap">{t('testing.donutCap')}</small>
          </Donut>
        </section>

        <aside className="panel whats">
          <h3 className="panel-title">
            <Icon name="bulb" size={16} /> {t('testing.whats')}
          </h3>
          <ul className="whats-list">
            {agents.map((agent, index) => {
              const state = states[index]
              return (
                <li key={agent.id} className={`is-${state.status}`}>
                  <i className="whats-dot" aria-hidden="true" />
                  <span className={`whats-emoji tone-${agent.tone}`} aria-hidden="true">
                    <Icon name={agent.icon} size={14} />
                  </span>
                  <div>
                    <b>{agent.name}</b>
                    <small>{state.step}</small>
                  </div>
                </li>
              )
            })}
          </ul>
          <p className="tiny muted whats-note">{t('testing.whatsNote')}</p>
        </aside>
      </div>

      <section className="panel">
        <div className="panel-head">
          <h3 className="panel-title">
            <Icon name="runs" size={16} /> {t('testing.live')}
          </h3>
          <span className="tiny muted">{progress}%</span>
        </div>
        <ProgressSteps steps={steps} />
      </section>

      <div className="agent-grid">
        {agents.map((agent, index) => (
          <AgentCard
            key={agent.id}
            agent={agent}
            index={index}
            progress={states[index].progress}
            status={states[index].status}
          />
        ))}
      </div>

      {isDone && (
        <motion.div
          className="testing-done"
          initial={{ opacity: 0, y: 12 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.4 }}
        >
          <p>{t('testing.doneText')}</p>
          <button type="button" className="btn btn-grad" onClick={() => navigate('/report')}>
            {t('testing.viewReport')} <Icon name="arrowLeft" size={15} className="flip-rtl" />
          </button>
        </motion.div>
      )}
    </div>
  )
}
