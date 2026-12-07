import { Link, useNavigate } from 'react-router-dom'
import { motion } from 'framer-motion'
import RobotMascot from '../components/RobotMascot.jsx'
import StatCard from '../components/StatCard.jsx'
import Icon from '../components/Icon.jsx'
import { useI18n } from '../i18n/LanguageContext.jsx'
import { useContent } from '../data/content.js'
import './app.css'

/** الرئيسية بعد الدخول */
export default function DashboardPage() {
  const navigate = useNavigate()
  const { t } = useI18n()
  const { dashboard, user } = useContent()

  return (
    <div className="dash">
      <motion.section
        className="dash-hero glass"
        initial={{ opacity: 0, y: 16 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.55, ease: [0.16, 1, 0.3, 1] }}
      >
        <div className="dash-hero-copy">
          <h1>{t('dashboard.greeting', { name: user.name.split(' ')[0] })}</h1>
          <p>{t('dashboard.sub')}</p>
          <div className="dash-actions">
            <button type="button" className="btn btn-grad" onClick={() => navigate('/new-test')}>
              <Icon name="plus" size={15} /> {t('dashboard.addSite')}
            </button>
            <button type="button" className="btn btn-white" onClick={() => navigate('/how-it-works')}>
              <Icon name="play" size={14} /> {t('dashboard.howItWorks')}
            </button>
          </div>
        </div>
        <RobotMascot size={196} className="dash-robot" />
      </motion.section>

      <div className="stat-row">
        <StatCard icon="projects" value={dashboard.stats.totalProjects} label={t('dashboard.statProjects')} tone="brand" />
        <StatCard icon="play" value={dashboard.stats.testsRun} label={t('dashboard.statTests')} tone="good" />
        <StatCard icon="alert" value={dashboard.stats.issuesFound} label={t('dashboard.statIssues')} tone="warn" />
        <StatCard
          icon="star"
          value={dashboard.stats.avgScore}
          suffix="/100"
          label={t('dashboard.statScore')}
          tone="violet"
        />
      </div>

      <div className="dash-grid">
        <section className="panel">
          <div className="panel-head">
            <h3 className="panel-title">
              <Icon name="projects" size={16} /> {t('dashboard.myProjects')}
            </h3>
            <Link className="link-more" to="/projects">
              {t('common.viewAll')} <Icon name="arrowLeft" size={13} className="flip-rtl" />
            </Link>
          </div>

          <div className="proj-grid">
            {dashboard.projects.map((project) => (
              <article className="proj-card" key={project.id}>
                <div className={`proj-art is-${project.art}`} aria-hidden="true">
                  <Icon name={project.icon} size={26} />
                </div>
                <h4>{project.name}</h4>
                <p className="tiny muted">{project.lastTest}</p>
                <span className={`proj-score ${project.score >= 85 ? 'is-good' : 'is-warn'}`}>
                  <Icon name="check" size={12} /> {project.score}/100
                </span>
              </article>
            ))}
          </div>
        </section>

        <section className="panel">
          <div className="panel-head">
            <h3 className="panel-title">
              <Icon name="clock" size={16} /> {t('dashboard.recentRuns')}
            </h3>
            <Link className="link-more" to="/report">
              {t('common.viewAll')} <Icon name="arrowLeft" size={13} className="flip-rtl" />
            </Link>
          </div>

          <ul className="run-list">
            {dashboard.recentRuns.map((run) => (
              <li key={run.id}>
                <span className="run-icon">
                  <Icon name="globe" size={16} />
                </span>
                <div className="run-body">
                  <b className="en">{run.domain}</b>
                  <small>{run.date}</small>
                </div>
                <span className="sev sev-good">{run.status}</span>
                <Icon name="chevron" size={14} className="run-chev flip-rtl" />
              </li>
            ))}
          </ul>
        </section>
      </div>

      <div className="dash-bottom">
        <div className="tip-strip">
          <span className="tip-icon">
            <Icon name="bulb" size={18} />
          </span>
          <div>
            <b>{t('dashboard.tipTitle')}</b>
            <p>{t('dashboard.tipText')}</p>
          </div>
          <button type="button" className="btn btn-grad btn-sm" onClick={() => navigate('/new-test')}>
            {t('dashboard.tipCta')}
          </button>
        </div>

        <div className="progress-card">
          <div className="progress-head">
            <span>
              <Icon name="chart" size={15} /> {t('dashboard.progress')}
            </span>
            <b>{dashboard.progress}%</b>
          </div>
          <p className="tiny muted">{t('dashboard.progressSub')}</p>
          <div className="bar">
            <span style={{ width: `${dashboard.progress}%` }} />
          </div>
        </div>
      </div>
    </div>
  )
}
