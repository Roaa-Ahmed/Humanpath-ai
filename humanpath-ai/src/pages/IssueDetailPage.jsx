import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { motion } from 'framer-motion'
import BrowserMockup from '../components/BrowserMockup.jsx'
import SeverityChip from '../components/SeverityChip.jsx'
import Icon from '../components/Icon.jsx'
import { useI18n } from '../i18n/LanguageContext.jsx'
import { useContent } from '../data/content.js'
import { getIssues, getRunMeta } from '../api/client.js'
import { useSite } from '../app/SiteContext.jsx'
import { categoryLabel, formatDateTime, personaLabel } from '../lib/format.js'
import './app.css'

const GAUGE_POSITION = { low: 0.18, medium: 0.48, high: 0.78, critical: 0.94 }

/** مقياس الخطورة نصف الدائري */
function SeverityGauge({ level }) {
  const { t } = useI18n()
  const angle = -90 + 180 * (GAUGE_POSITION[level] ?? 0.5)

  return (
    <div className="gauge-wrap">
      <b className="gauge-level">{t(`severity.${level}`)}</b>
      <svg viewBox="0 0 160 96" className="gauge" aria-hidden="true">
        <defs>
          <linearGradient id="gaugeGrad" x1="0" y1="0" x2="1" y2="0">
            <stop offset="0%" stopColor="#34d399" />
            <stop offset="55%" stopColor="#fbbf24" />
            <stop offset="100%" stopColor="#ef4444" />
          </linearGradient>
        </defs>
        <path
          d="M16 82a64 64 0 0 1 128 0"
          fill="none"
          stroke="url(#gaugeGrad)"
          strokeWidth="13"
          strokeLinecap="round"
          opacity="0.9"
        />
        <g transform={`rotate(${angle} 80 82)`}>
          <line x1="80" y1="82" x2="80" y2="34" stroke="#2b2550" strokeWidth="4" strokeLinecap="round" />
          <circle cx="80" cy="82" r="5" fill="#2b2550" />
        </g>
      </svg>
      <div className="gauge-labels">
        <span>{t('issue.gaugeLow')}</span>
        <span>{t('issue.gaugeHigh')}</span>
      </div>
    </div>
  )
}

/**
 * تفاصيل مشكلة واحدة.
 * المشكلة نفسها بتيجي من /api/runs/{id}/issues،
 * والشرح الإضافي (ليه مهمة + خطوات التكرار) من src/data/mock-data.json.
 */
export default function IssueDetailPage() {
  const { issueId } = useParams()
  const { t, lang } = useI18n()
  const site = useSite()
  const { extras } = useContent()
  const run = getRunMeta()

  const [issues, setIssues] = useState(null)

  useEffect(() => {
    let alive = true
    getIssues()
      .then((list) => {
        if (alive) setIssues(list)
      })
      .catch(() => {
        if (alive) setIssues([])
      })
    return () => {
      alive = false
    }
  }, [])

  if (!issues) {
    return (
      <div className="issue-page">
        <p className="muted tiny">{t('common.loading')}</p>
      </div>
    )
  }

  const issue = issues.find((item) => item.id === issueId) || issues[0]

  if (!issue) {
    return (
      <div className="issue-page">
        <Link className="back-link" to="/report">
          <Icon name="arrowRight" size={14} className="flip-rtl" /> {t('issue.back')}
        </Link>
        <p className="muted tiny">{t('issue.notFound')}</p>
      </div>
    )
  }

  const index = issues.findIndex((item) => item.id === issue.id) + 1
  const notes = (extras && extras.issues && extras.issues[issue.code]) || {}
  const fixes = String(issue.suggested_fix || '')
    .split('\n')
    .filter(Boolean)
  const whyMatters = notes.whyMatters || []
  const reproduce = notes.reproduce || []
  const when = formatDateTime(run.started_at, lang)
  const foundBy = (issue.found_by || []).map((id) => personaLabel(t, id)).join(' · ')

  return (
    <div className="issue-page">
      <Link className="back-link" to="/report">
        <Icon name="arrowRight" size={14} className="flip-rtl" /> {t('issue.back')}
      </Link>

      <motion.section
        className="issue-hero glass"
        initial={{ opacity: 0, y: 16 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.5, ease: [0.16, 1, 0.3, 1] }}
      >
        <div className="issue-hero-main">
          <div className="issue-hero-top">
            <SeverityChip level={issue.severity} />
            <span className="issue-cat">{categoryLabel(t, issue.category)}</span>
            <span className="tiny muted">{t('issue.counter', { i: index, n: issues.length })}</span>
            <span className="issue-code en">{issue.code}</span>
          </div>
          <h1>{issue.title}</h1>
          <p className="issue-hero-desc">{issue.likely_cause}</p>

          <div className="meta-chips">
            <span>
              <Icon name="globe" size={13} /> <b>{t('issue.website')}</b>{' '}
              <span className="en">{site.url}</span>
            </span>
            <span>
              <Icon name="users" size={13} /> <b>{t('issue.detectedBy')}</b> {foundBy}
            </span>
            <span>
              <Icon name="clock" size={13} /> <b>{t('issue.detectedAt')}</b> {when}
              {issue.found_at_step ? ` · ${t('issue.stepOf', { n: issue.found_at_step })}` : ''}
            </span>
          </div>
        </div>

        <div className="impact-card">
          <span className="impact-icon">
            <Icon name="alert" size={16} />
          </span>
          <b>{t('issue.impact')}</b>
          <p>{issue.impact}</p>
        </div>
      </motion.section>

      <div className="issue-grid">
        <div className="issue-main">
          {issue.screenshot_url ? (
            <section className="panel">
              <h3 className="panel-title">
                <Icon name="image" size={16} /> {t('issue.relShots', { n: 1 })}
              </h3>
              <img
                src={issue.screenshot_url}
                alt={issue.title}
                loading="lazy"
                style={{
                  display: 'block',
                  width: '100%',
                  borderRadius: 14,
                  border: '1px solid rgba(148, 163, 184, 0.28)',
                }}
              />
            </section>
          ) : (
            <BrowserMockup
              variant="before"
              annotation={issue.title}
              url={site.host}
              siteName={site.siteName}
            />
          )}

          {whyMatters.length > 0 && (
            <section className="panel">
              <h3 className="panel-title">
                <Icon name="bulb" size={16} /> {t('issue.why')}
              </h3>
              <ul className="bullets">
                {whyMatters.map((item) => (
                  <li key={item}>{item}</li>
                ))}
              </ul>
            </section>
          )}
        </div>

        <aside className="issue-side">
          <section className="panel fix-panel">
            <h3 className="panel-title">
              <Icon name="sparkle" size={16} /> {t('issue.fix')}
            </h3>
            <p className="tiny muted">{t('issue.fixSub')}</p>
            <ul className="bullets">
              {fixes.map((item) => (
                <li key={item}>{item}</li>
              ))}
            </ul>
            {issue.fix_code && (
              <>
                <span className="code-label">{t('issue.fixCode')}</span>
                <pre className="code-block" dir="ltr">
                  {issue.fix_code}
                </pre>
              </>
            )}
            <button type="button" className="btn btn-grad btn-sm fix-btn">
              {t('issue.fixBtn')} <Icon name="arrowLeft" size={14} className="flip-rtl" />
            </button>
          </section>

          <section className="panel">
            <h3 className="panel-title">
              <Icon name="layers" size={16} /> {t('issue.related')}
            </h3>
            <ul className="related">
              <li>
                <Icon name="users" size={14} /> {t('issue.relAgent', { name: foundBy })}
              </li>
              <li>
                <Icon name="sparkle" size={14} /> {t('issue.category')}:{' '}
                {categoryLabel(t, issue.category)}
              </li>
              {notes.affectedPages && (
                <li>
                  <Icon name="globe" size={14} /> {t('issue.relPages', { name: notes.affectedPages })}
                </li>
              )}
              {notes.where && (
                <li>
                  <Icon name="target" size={14} /> {t('issue.relWhere', { name: notes.where })}
                </li>
              )}
            </ul>
          </section>
        </aside>
      </div>

      <div className="issue-bottom">
        {reproduce.length > 0 && (
          <section className="panel">
            <h3 className="panel-title">
              <Icon name="play" size={16} /> {t('issue.repro')}
            </h3>
            <ol className="repro">
              {reproduce.map((item) => (
                <li key={item}>{item}</li>
              ))}
            </ol>
          </section>
        )}

        <section className="panel">
          <h3 className="panel-title">
            <Icon name="alert" size={16} /> {t('issue.severity')}
          </h3>
          <SeverityGauge level={issue.severity} />
        </section>
      </div>
    </div>
  )
}
