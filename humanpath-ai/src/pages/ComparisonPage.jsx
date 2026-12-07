import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { motion } from 'framer-motion'
import BrowserMockup from '../components/BrowserMockup.jsx'
import RobotMascot from '../components/RobotMascot.jsx'
import Icon from '../components/Icon.jsx'
import { useI18n } from '../i18n/LanguageContext.jsx'
import { useContent } from '../data/content.js'
import { getCompare } from '../api/client.js'
import { useSite } from '../app/SiteContext.jsx'
import { formatDateTime, signed } from '../lib/format.js'
import './app.css'

/**
 * مقارنة قبل وبعد.
 * كل الأرقام بتيجي من getCompare()، والنصوص الإضافية من mock-data.json.
 */
export default function ComparisonPage() {
  const navigate = useNavigate()
  const { t, lang } = useI18n()
  const site = useSite()
  const { extras } = useContent()

  const [compare, setCompare] = useState(null)

  useEffect(() => {
    let alive = true
    getCompare()
      .then((next) => {
        if (alive) setCompare(next)
      })
      .catch(() => {})
    return () => {
      alive = false
    }
  }, [])

  if (!compare) {
    return (
      <div className="comparison">
        <p className="muted tiny">{t('common.loading')}</p>
      </div>
    )
  }

  const beforeScore = compare.base.ux_score
  const afterScore = compare.target.ux_score
  const delta = compare.delta.ux_score
  const tasksDelta = compare.target.tasks_completed - compare.base.tasks_completed
  const notes = (extras && extras.comparison) || {}
  // مع الـ backend بنستخدم بيانات التشغيل الحقيقية، ومن غير backend بنستخدم نص الـ mock
  const live = Boolean(compare.live)
  const whatChanged =
    live && compare.changes && compare.changes.length ? compare.changes : notes.whatChanged || []
  const beforeDate =
    (live && compare.base.created_at && formatDateTime(compare.base.created_at, lang)) || notes.beforeDate
  const afterDate =
    (live && compare.target.created_at && formatDateTime(compare.target.created_at, lang)) || notes.afterDate
  const noteBefore = live ? (compare.changes && compare.changes[0]) || '' : t('comparison.noteBefore')
  const noteAfter = live ? '' : t('comparison.noteAfter')
  const fixedCount = (compare.issues && compare.issues.fixed ? compare.issues.fixed.length : 0) || 0
  const remainingCount =
    (compare.issues && compare.issues.remaining ? compare.issues.remaining.length : 0) || 0

  const improvements = [
    { value: signed(delta), label: t('comparison.uxLabel'), icon: 'star' },
    { value: signed(tasksDelta), label: t('comparison.tasksLabel'), icon: 'users' },
    { value: signed(compare.delta.issues_total), label: t('comparison.issuesLabel'), icon: 'alert' },
    { value: signed(compare.delta.avg_steps), label: t('comparison.stepsLabel'), icon: 'clock' },
  ]

  const downloadReport = () => {
    const lines = [
      t('comparison.fileTitle'),
      t('comparison.fileSite', { url: site.url }),
      t('comparison.fileBefore', { score: beforeScore, date: beforeDate }),
      t('comparison.fileAfter', { score: afterScore, date: afterDate }),
      '',
      t('comparison.fileImpr'),
      ...improvements.map((item) => `- ${item.label}: ${item.value}`),
      '',
      t('comparison.changed'),
      ...whatChanged.map((item) => `- ${item}`),
    ]
    const blob = new Blob([lines.join('\n')], { type: 'text/plain;charset=utf-8' })
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = 'humanpath-comparison.txt'
    link.click()
    URL.revokeObjectURL(url)
  }

  return (
    <div className="comparison">
      <header className="page-head">
        <div>
          <h1>
            {t('comparison.titleA')} <span className="grad-text">{t('comparison.titleB')}</span>
          </h1>
          <p className="muted tiny">{t('comparison.sub')}</p>
          <p className="cmp-site">
            {t('comparison.site')} <b className="en">{site.url}</b>
          </p>
        </div>
        <button type="button" className="btn btn-white btn-sm" onClick={downloadReport}>
          <Icon name="download" size={14} /> {t('comparison.download')}
        </button>
      </header>

      <div className="cmp-row">
        <motion.section
          className="cmp-col is-before"
          initial={{ opacity: 0, x: 18 }}
          animate={{ opacity: 1, x: 0 }}
          transition={{ duration: 0.5 }}
        >
          <header className="cmp-head">
            <span className="cmp-mark is-bad">
              <Icon name="alert" size={16} />
            </span>
            <div>
              <b>{t('comparison.before')}</b>
              <small>{beforeDate}</small>
            </div>
            <span className="cmp-score is-bad">{t('comparison.score', { score: beforeScore })}</span>
          </header>
          <BrowserMockup
            variant="before"
            annotation={noteBefore}
            url={site.host}
            siteName={site.siteName}
            compact
          />
        </motion.section>

        <span className="cmp-arrow" aria-hidden="true">
          <Icon name="arrowLeft" size={18} className="flip-rtl" />
        </span>

        <motion.section
          className="cmp-col is-after"
          initial={{ opacity: 0, x: -18 }}
          animate={{ opacity: 1, x: 0 }}
          transition={{ duration: 0.5, delay: 0.1 }}
        >
          <header className="cmp-head">
            <span className="cmp-mark is-good">
              <Icon name="check" size={16} strokeWidth={2.6} />
            </span>
            <div>
              <b>{t('comparison.after')}</b>
              <small>{afterDate}</small>
            </div>
            <span className="cmp-score is-good">
              {t('comparison.scoreDelta', { score: afterScore, delta: signed(delta) })}
            </span>
          </header>
          <BrowserMockup
            variant="after"
            annotation={noteAfter}
            url={site.host}
            siteName={site.siteName}
            compact
          />
        </motion.section>
      </div>

      <div className="cmp-issues">
        <span className="chip-fixed">
          <Icon name="check" size={13} strokeWidth={2.6} /> {t('comparison.fixed', { n: fixedCount })}
        </span>
        <span className="chip-left">
          <Icon name="clock" size={13} /> {t('comparison.remaining', { n: remainingCount })}
        </span>
      </div>

      <div className="cmp-bottom">
        <section className="panel">
          <h3 className="panel-title">
            <Icon name="chart" size={16} /> {t('comparison.improvements')}
          </h3>
          <div className="imp-grid">
            {improvements.map((item) => (
              <div className="imp" key={item.label}>
                <span className="imp-icon">
                  <Icon name={item.icon} size={16} />
                </span>
                <b className="en" dir="ltr">
                  {item.value}
                </b>
                <small>{item.label}</small>
              </div>
            ))}
          </div>
        </section>

        <section className="panel">
          <h3 className="panel-title">
            <Icon name="bulb" size={16} /> {t('comparison.changed')}
          </h3>
          <ul className="changed">
            {whatChanged.map((item) => (
              <li key={item}>
                <Icon name="check" size={13} strokeWidth={2.6} /> {item}
              </li>
            ))}
          </ul>
        </section>

        <div className="great-card">
          <RobotMascot size={96} float={false} />
          <b>{t('comparison.great')}</b>
          <p>{t('comparison.greatSub')}</p>
          <button type="button" className="btn btn-white btn-sm" onClick={() => navigate('/new-test')}>
            {t('comparison.newTest')}
          </button>
        </div>
      </div>
    </div>
  )
}
