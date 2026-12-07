import { useNavigate } from 'react-router-dom'
import { motion } from 'framer-motion'
import PublicNav from '../components/PublicNav.jsx'
import RobotMascot from '../components/RobotMascot.jsx'
import Icon from '../components/Icon.jsx'
import { useI18n } from '../i18n/LanguageContext.jsx'
import { useContent } from '../data/content.js'
import './public.css'

const ease = [0.16, 1, 0.3, 1]
const up = (delay = 0) => ({
  initial: { opacity: 0, y: 20 },
  animate: { opacity: 1, y: 0 },
  transition: { delay, duration: 0.6, ease },
})

/** الصفحة التعريفية */
export default function AboutPage() {
  const navigate = useNavigate()
  const { t } = useI18n()
  const { features } = useContent()

  return (
    <div className="pub">
      <div className="bg-blobs" aria-hidden="true">
        <i />
        <i />
        <i />
      </div>

      <div className="pub-inner">
        <PublicNav />

        <section className="pub-hero">
          <div className="pub-hero-text">
            <motion.span className="eyebrow" {...up(0)}>
              <Icon name="sparkle" size={13} /> {t('about.eyebrow')}
            </motion.span>

            <motion.h1 {...up(0.08)}>
              {t('about.titleA')}
              <br />
              {t('about.titleB')} <span className="grad-text">{t('about.titleC')}</span>
            </motion.h1>

            <motion.p className="pub-lead" {...up(0.16)}>
              {t('about.lead')}
            </motion.p>

            <motion.div className="pub-cta" {...up(0.24)}>
              <button type="button" className="btn btn-grad" onClick={() => navigate('/new-test')}>
                {t('about.cta1')} <Icon name="arrowLeft" size={15} className="flip-rtl" />
              </button>
              <button type="button" className="btn btn-white" onClick={() => navigate('/how-it-works')}>
                {t('about.cta2')}
              </button>
            </motion.div>
          </div>

          <motion.div className="pub-hero-art" {...up(0.18)}>
            <RobotMascot size={320} />
            <div className="float-card is-check">
              <span>
                <Icon name="check" size={12} /> {t('about.check1')}
              </span>
              <span>
                <Icon name="check" size={12} /> {t('about.check2')}
              </span>
              <span>
                <Icon name="check" size={12} /> {t('about.check3')}
              </span>
            </div>
            <div className="float-card is-chart" aria-hidden="true">
              <i style={{ height: '38%' }} />
              <i style={{ height: '62%' }} />
              <i style={{ height: '84%' }} />
            </div>
          </motion.div>
        </section>

        <section className="mission">
          <div className="mission-head">
            <span className="mission-ornament" aria-hidden="true">
              ✦
            </span>
            <h2>{t('about.mission')}</h2>
            <span className="mission-ornament" aria-hidden="true">
              ✦
            </span>
          </div>
          <p className="mission-sub">{t('about.missionSub')}</p>

          <div className="feature-grid" id="features">
            {features.map((feature, index) => (
              <motion.article className="feature-card" key={feature.title} {...up(0.05 * index)}>
                <span className="feature-icon">
                  <Icon name={feature.icon} size={20} />
                </span>
                <h3>{feature.title}</h3>
                <p>{feature.text}</p>
              </motion.article>
            ))}
          </div>
        </section>

        <section className="contact-strip" id="faq">
          <span className="contact-plane" aria-hidden="true">
            <Icon name="rocket" size={22} />
          </span>
          <div className="contact-copy">
            <h3>{t('about.contactTitle')}</h3>
            <p>{t('about.contactSub')}</p>
          </div>
          <div className="contact-actions">
            <a className="contact-btn" href="mailto:hello@humanpath.ai">
              <Icon name="mail" size={15} />
              <span>
                <b>{t('about.contactEmail')}</b>
                <small className="en">hello@humanpath.ai</small>
              </span>
            </a>
            <a className="contact-btn" href="https://www.linkedin.com" target="_blank" rel="noreferrer">
              <Icon name="users" size={15} />
              <span>
                <b>{t('about.contactLinkedin')}</b>
                <small className="en">HumanPath AI</small>
              </span>
            </a>
            <a className="contact-btn" href="https://github.com" target="_blank" rel="noreferrer">
              <Icon name="projects" size={15} />
              <span>
                <b>{t('about.contactGithub')}</b>
                <small className="en">github.com/HumanPath-AI</small>
              </span>
            </a>
          </div>
        </section>
      </div>
    </div>
  )
}
