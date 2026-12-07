import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { motion } from 'framer-motion'
import Donut from '../components/Donut.jsx'
import RobotMascot from '../components/RobotMascot.jsx'
import IssueRow from '../components/IssueRow.jsx'
import Icon from '../components/Icon.jsx'
import { useI18n } from '../i18n/LanguageContext.jsx'
import { getIssues, getRun, getRunMeta, isLive, retest } from '../api/client.js'
import { useSite } from '../app/SiteContext.jsx'
import { formatDateTime, formatDuration, percent } from '../lib/format.js'
import './app.css'

const ease = [0.16, 1, 0.3, 1]

/**
 * تقرير الاختبار اللي خلص.
 * البيانات بتيجي من getRun (الملخص) + getIssues (المشاكل).
 */
export default function ReportPage() {
  const navigate = useNavigate()
  const { t, lang } = useI18n()
  const site = useSite()
  const run = getRunMeta()

  const [summary, setSummary] = useState(null)
  const [issues, setIssues] = useState([])
  const [restarting, setRestarting] = useState(false)

  useEffect(() => {
    let alive = true
    Promise.all([getRun(), getIssues()])
      .then(([nextSummary, nextIssues]) => {
        if (!alive) return
        setSummary(nextSummary)
        setIssues(nextIssues)
      })
      .catch(() => {})
    return () => {
      alive = false
    }
  }, [])

  if (!summary) {
    return (
      <div className="report">
        <p className="muted tiny">{t('report.loading')}</p>
      </div>
    )
  }

  const score = summary.ux_score
  const delta = summary.ux_score_delta || 0
  const successRate = percent(summary.tasks_completed, summary.tasks_total)
  const failRate = 100 - successRate
  const severity = summary.issues_by_severity || {}
  const band = score >= 85 ? 'good' : score >= 70 ? 'ok' : 'weak'
  const agentsCount = (run.personas && run.personas.length) || 4
  const when = formatDateTime(run.started_at, lang)
  const duration = formatDuration(summary.duration_seconds ?? run.duration_seconds)

  const insights = [
    t('report.insightScore', { score, n: agentsCount }),
    t('report.insightTasks', {
      failed: failRate,
      done: summary.tasks_completed,
      total: summary.tasks_total,
    }),
    t('report.insightSteps', { avg: summary.avg_steps, expected: summary.expected_steps }),
    t('report.insightFix', { delta: Math.max(1, Math.round(summary.issues_critical * 4)) }),
  ]

  // في الوضع الحقيقي: بنعمل retest على نفس الإعدادات، والمقارنة بتبقى قبل/بعد حقيقية
  const runAgain = async () => {
    if (restarting) return
    setRestarting(true)
    try {
      if (isLive) await retest()
    } catch {
      /* لو الـ retest فشل بنكمّل بالتشغيل الحالي */
    } finally {
      setRestarting(false)
      navigate('/testing')
    }
  }

  return (
    <div className="report">
      <Link className="back-link" to="/dashboard">
        <Icon name="arrowRight" size={14} className="flip-rtl" /> {t('report.back')}
      </Link>

      <motion.section
        className="report-hero glass"
        initial={{ opacity: 0, y: 16 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.55, ease }}
      >
        <div className="report-hero-copy">
          <div className="report-title-row">
            <span className="done-badge" aria-hidden="true">
              <Icon name="check" size={22} strokeWidth={2.6} />
            </span>
            <h1>{t('report.title')}</h1>
          </div>
          <p className="report-sub">
            {t('report.sub', { url: '' })}
            <span className="en">{site.url}</span>
          </p>
          <div className="meta-chips">
            {when && (
              <span>
                <Icon name="clock" size={13} /> {when}
              </span>
            )}
            {run.duration_seconds ? (
              <span>
                <Icon name="runs" size={13} /> {t('report.duration', duration)}
              </span>
            ) : null}
            <span>
              <Icon name="users" size={13} /> {t('report.metaAgents', { n: agentsCount })}
            </span>
          </div>
        </div>
        <div className="report-hero-art">
          <RobotMascot size={168} />
          <span className="scribble">{t('report.scribble')}</span>
        </div>
      </motion.section>

      <div className="kpi-row">
        <motion.div
          className="kpi kpi-score"
          initial={{ opacity: 0, y: 14 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.5, delay: 0.05 }}
        >
          <Donut value={score} size={86} stroke={9} gradientId="scoreGrad">
            <b className="donut-num is-sm">{score}</b>
            <small className="donut-cap">/100</small>
          </Donut>
          <div className="kpi-body">
            <span className="kpi-label">{t('report.kpiScore')}</span>
            <b className="kpi-value is-md">{t(`report.scoreBands.${band}`)}</b>
            <span className="kpi-hint">↑ {t('report.delta', { n: delta })}</span>
          </div>
        </motion.div>

        <motion.div
          className="kpi kpi-good"
          initial={{ opacity: 0, y: 14 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.5, delay: 0.1 }}
        >
          <span className="kpi-mark is-good">
            <Icon name="check" size={18} strokeWidth={2.4} />
          </span>
          <div className="kpi-body">
            <b className="kpi-value">
              {successRate}%<small> {t('report.success')}</small>
            </b>
            <div className="bar is-good kpi-bar">
              <span style={{ width: `${successRate}%` }} />
            </div>
          </div>
        </motion.div>

        <motion.div
          className="kpi kpi-bad"
          initial={{ opacity: 0, y: 14 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.5, delay: 0.15 }}
        >
          <span className="kpi-mark is-bad">
            <Icon name="alert" size={18} />
          </span>
          <div className="kpi-body">
            <b className="kpi-value">
              {failRate}%<small> {t('report.failed')}</small>
            </b>
            <div className="bar is-bad kpi-bar">
              <span style={{ width: `${failRate}%` }} />
            </div>
          </div>
        </motion.div>

        <motion.div
          className="kpi kpi-issues"
          initial={{ opacity: 0, y: 14 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.5, delay: 0.2 }}
        >
          <div className="kpi-body">
            <b className="kpi-value">
              {summary.issues_total} <small>{t('report.issuesUnit')}</small>
            </b>
          </div>
          <div className="sev-counts">
            <span>
              <b>{severity.critical || 0}</b>
              <small className="is-critical">{t('severity.critical')}</small>
            </span>
            <span>
              <b>{severity.high || 0}</b>
              <small className="is-high">{t('severity.high')}</small>
            </span>
            <span>
              <b>{severity.medium || 0}</b>
              <small className="is-medium">{t('severity.medium')}</small>
            </span>
          </div>
        </motion.div>
      </div>

      <div className="report-grid">
        <section className="panel">
          <div className="panel-head">
            <h3 className="panel-title">
              <Icon name="alert" size={16} /> {t('report.issuesTitle')}
            </h3>
            <span className="tiny muted">{t('report.issuesCount', { n: issues.length })}</span>
          </div>
          <div className="issue-list">
            {issues.map((issue) => (
              <IssueRow key={issue.id} issue={issue} />
            ))}
          </div>
        </section>

        <aside className="report-side">
          <section className="panel insights">
            <h3 className="panel-title">
              <Icon name="bulb" size={16} /> {t('report.insights')}
            </h3>
            <ul>
              {insights.map((insight) => (
                <li key={insight}>
                  <span className="insight-check">
                    <Icon name="check" size={12} strokeWidth={2.6} />
                  </span>
                  {insight}
                </li>
              ))}
            </ul>
          </section>

          <button type="button" className="run-again" onClick={runAgain} disabled={restarting}>
            <RobotMascot size={96} float={false} />
            <div>
              <b>{t('report.runAgain')}</b>
              <p>{t('report.runAgainSub')}</p>
            </div>
            <Icon name="rocket" size={18} />
          </button>

          <button
            type="button"
            className="btn btn-white compare-link"
            onClick={() => navigate('/comparison')}
          >
            <Icon name="compare" size={15} /> {t('report.compare')}
          </button>
        </aside>
      </div>
    </div>
  )
}
