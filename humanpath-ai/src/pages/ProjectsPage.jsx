import { useNavigate } from 'react-router-dom'
import Icon from '../components/Icon.jsx'
import { useI18n } from '../i18n/LanguageContext.jsx'
import { useContent } from '../data/content.js'
import './app.css'

/** كل المشاريع */
export default function ProjectsPage() {
  const navigate = useNavigate()
  const { t } = useI18n()
  const { projects } = useContent().dashboard

  return (
    <div className="dash">
      <header className="page-head">
        <div>
          <h1>{t('projects.title')}</h1>
          <p className="muted tiny">{t('projects.sub')}</p>
        </div>
        <button type="button" className="btn btn-grad btn-sm" onClick={() => navigate('/new-test')}>
          <Icon name="plus" size={14} /> {t('projects.newSite')}
        </button>
      </header>

      <div className="proj-grid is-wide">
        {projects.map((project) => (
          <article className="proj-card is-big" key={project.id}>
            <div className={`proj-art is-${project.art}`} aria-hidden="true">
              <Icon name={project.icon} size={26} />
            </div>
            <h4>{project.name}</h4>
            <p className="tiny muted en">{project.domain}</p>
            <p className="tiny muted">{project.lastTest}</p>
            <div className="proj-foot">
              <span className={`proj-score ${project.score >= 85 ? 'is-good' : 'is-warn'}`}>
                <Icon name="check" size={12} /> {project.score}/100
              </span>
              <button type="button" className="btn btn-soft btn-sm" onClick={() => navigate('/report')}>
                {t('projects.report')}
              </button>
            </div>
          </article>
        ))}
      </div>
    </div>
  )
}
