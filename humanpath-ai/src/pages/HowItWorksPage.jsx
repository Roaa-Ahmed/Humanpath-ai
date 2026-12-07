import { useNavigate } from 'react-router-dom'
import { motion } from 'framer-motion'
import PublicNav from '../components/PublicNav.jsx'
import RobotMascot from '../components/RobotMascot.jsx'
import Icon from '../components/Icon.jsx'
import SeverityChip from '../components/SeverityChip.jsx'
import { useI18n } from '../i18n/LanguageContext.jsx'
import { useContent } from '../data/content.js'
import './public.css'

const ease = [0.16, 1, 0.3, 1]

/** الشاشة التوضيحية: 5 خطوات */
export default function HowItWorksPage() {
  const navigate = useNavigate()
  const { t } = useI18n()
  const { howItWorks, personas } = useContent()
  const { steps, why } = howItWorks

  return (
    <div className="pub">
      <div className="bg-blobs" aria-hidden="true">
        <i />
        <i />
        <i />
      </div>

      <div className="pub-inner">
        <PublicNav />

        <section className="hiw-head">
          <div>
            <motion.span
              className="eyebrow"
              initial={{ opacity: 0, y: 14 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.5, ease }}
            >
              <Icon name="sparkle" size={13} /> {t('how.eyebrow')}
            </motion.span>
            <motion.h1
              initial={{ opacity: 0, y: 16 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.55, delay: 0.06, ease }}
            >
              {t('how.titleA')} <span className="grad-text">{t('how.titleB')}</span>
              {t('how.titleC')}
            </motion.h1>
            <motion.p
              className="pub-lead"
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              transition={{ duration: 0.6, delay: 0.12 }}
            >
              {t('how.lead')}
            </motion.p>
          </div>

          <motion.div
            className="hiw-robot"
            initial={{ opacity: 0, scale: 0.94 }}
            animate={{ opacity: 1, scale: 1 }}
            transition={{ duration: 0.7, delay: 0.1, ease }}
          >
            <RobotMascot size={230} />
            <span className="bubble">{t('how.bubble')}</span>
          </motion.div>
        </section>

        <ol className="hiw-steps">
          {steps.map((step, index) => (
            <motion.li
              className="hiw-step"
              key={step.n}
              initial={{ opacity: 0, y: 24 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.5, delay: 0.08 * index, ease }}
            >
              <span className="hiw-num">{t('how.step', { n: step.n })}</span>
              <h3>{step.title}</h3>
              <p>{step.text}</p>

              <div className="hiw-art">
                {index === 0 && (
                  <div className="mini-field">
                    <Icon name="globe" size={13} />
                    <span className="en">https://example.com</span>
                  </div>
                )}
                {index === 1 && (
                  <ul className="mini-goals">
                    <li>{t('how.goalsPick')}</li>
                    <li className="is-picked">{t('how.goalSignup')}</li>
                    <li>{t('how.goalCart')}</li>
                    <li>{t('how.goalCheckout')}</li>
                  </ul>
                )}
                {index === 2 && (
                  <div className="mini-agents">
                    {personas.map((agent) => (
                      <span key={agent.id} title={agent.name}>
                        <Icon name={agent.icon} size={14} />
                      </span>
                    ))}
                  </div>
                )}
                {index === 3 && (
                  <div className="mini-report">
                    <b>72%</b>
                    <div>
                      <SeverityChip level="critical" />
                      <SeverityChip level="high" />
                      <SeverityChip level="medium" />
                    </div>
                  </div>
                )}
                {index === 4 && (
                  <div className="mini-compare">
                    <span className="is-before">{t('how.before')}</span>
                    <Icon name="arrowLeft" size={14} className="flip-rtl" />
                    <span className="is-after">{t('how.after')}</span>
                  </div>
                )}
              </div>
            </motion.li>
          ))}
        </ol>

        <section className="why-strip">
          <div className="why-title">
            <Icon name="sparkle" size={15} />
            {t('how.why')}
          </div>
          <ul>
            {why.map((item) => (
              <li key={item.text}>
                <Icon name={item.icon} size={16} /> {item.text}
              </li>
            ))}
          </ul>
          <button type="button" className="btn btn-grad" onClick={() => navigate('/new-test')}>
            {t('how.cta')} <Icon name="arrowLeft" size={15} className="flip-rtl" />
          </button>
        </section>
      </div>
    </div>
  )
}
