import { useNavigate } from 'react-router-dom'
import Icon from './Icon.jsx'
import SeverityChip from './SeverityChip.jsx'
import { useI18n } from '../i18n/LanguageContext.jsx'
import { categoryLabel, personaLabel } from '../lib/format.js'

const THUMB_ICON = { critical: 'alert', high: 'cart', medium: 'layers', low: 'wifi' }

/** صف مشكلة في تقرير الاختبار — الشكل زي ما بيرجع من /api/runs/{id}/issues */
export default function IssueRow({ issue }) {
  const navigate = useNavigate()
  const { t } = useI18n()

  return (
    <article className="issue-row">
      <span className={`issue-thumb is-${issue.severity}`} aria-hidden="true">
        <Icon name={THUMB_ICON[issue.severity] || 'image'} size={19} />
        <i className="issue-thumb-dot">!</i>
      </span>

      <div className="issue-row-body">
        <div className="issue-row-head">
          <SeverityChip level={issue.severity} />
          <span className="issue-cat">{categoryLabel(t, issue.category)}</span>
          <h4>{issue.title}</h4>
        </div>
        <p className="issue-row-desc">{issue.likely_cause}</p>
        <div className="issue-row-meta">
          <span>
            <Icon name="user" size={13} /> {personaLabel(t, (issue.found_by || [])[0])}
          </span>
          <span>
            <Icon name="clock" size={13} /> {t('issueRow.reproduced', { n: issue.found_at_step })}
          </span>
        </div>
      </div>

      <button
        type="button"
        className="btn btn-soft btn-sm issue-row-btn"
        onClick={() => navigate(`/report/${issue.id}`)}
      >
        {t('common.viewDetails')} <Icon name="arrowLeft" size={14} className="flip-rtl" />
      </button>
    </article>
  )
}
