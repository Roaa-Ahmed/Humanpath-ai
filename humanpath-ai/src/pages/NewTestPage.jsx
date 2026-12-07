import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { motion } from 'framer-motion'
import Icon from '../components/Icon.jsx'
import RobotMascot from '../components/RobotMascot.jsx'
import { useI18n } from '../i18n/LanguageContext.jsx'
import { useContent } from '../data/content.js'
import { createRun } from '../api/client.js'
import { normalizeUrl, useSite } from '../app/SiteContext.jsx'
import './app.css'

/** اختيار الهدف + اللينك قبل ما الاختبار يبدأ */
export default function NewTestPage() {
  const navigate = useNavigate()
  const { t } = useI18n()
  const { personas } = useContent()
  const site = useSite()

  const goals = [
    { id: 'signup', label: t('newTest.goalSignup') },
    { id: 'cart', label: t('newTest.goalCart') },
    { id: 'checkout', label: t('newTest.goalCheckout') },
    { id: 'custom', label: t('newTest.goalCustom') },
  ]

  const [url, setUrl] = useState(site.url)
  const [goal, setGoal] = useState('signup')
  const [ownership, setOwnership] = useState(true)
  const [starting, setStarting] = useState(false)
  const [error, setError] = useState('')

  const startTest = async () => {
    const clean = normalizeUrl(url)
    if (!clean) {
      setError(t('newTest.urlError'))
      return
    }
    setError('')
    setStarting(true)
    try {
      await createRun({
        url: clean,
        goal,
        scenario_id: `scenario_${goal}`,
        personas: personas.map((persona) => persona.id),
        confirm_ownership: ownership,
      })
      site.submit(clean)
      navigate('/testing')
    } finally {
      setStarting(false)
    }
  }

  return (
    <div className="newtest">
      <header className="page-head">
        <div>
          <h1>{t('newTest.title')}</h1>
          <p className="muted tiny">{t('newTest.sub')}</p>
        </div>
      </header>

      <div className="newtest-grid">
        <motion.section
          className="panel"
          initial={{ opacity: 0, y: 16 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.5 }}
        >
          <label className="newtest-label" htmlFor="site-url">
            {t('newTest.urlLabel')}
          </label>
          <div className={`field newtest-field ${error ? 'has-error' : ''}`}>
            <Icon name="globe" size={16} />
            <input
              id="site-url"
              value={url}
              dir="ltr"
              onFocus={(event) => event.target.select()}
              onChange={(event) => {
                setUrl(event.target.value)
                setError('')
              }}
              placeholder="https://your-website.com"
            />
          </div>
          {error && <p className="field-error">{error}</p>}

          <label className="newtest-label">{t('newTest.goalLabel')}</label>
          <div className="goal-chips">
            {goals.map((item) => (
              <button
                type="button"
                key={item.id}
                className={`goal-chip ${goal === item.id ? 'is-active' : ''}`}
                onClick={() => setGoal(item.id)}
              >
                {goal === item.id && <Icon name="check" size={12} />} {item.label}
              </button>
            ))}
          </div>

          <label className="newtest-label">{t('newTest.agentsLabel')}</label>
          <div className="agent-pick">
            {personas.map((persona) => (
              <span key={persona.id} className="agent-pick-item">
                <i aria-hidden="true" className={`tone-${persona.tone}`}>
                  <Icon name={persona.icon} size={16} />
                </i>
                <b>{persona.name}</b>
                {persona.role !== persona.name && <small>{persona.role}</small>}
              </span>
            ))}
          </div>

          <label className="own-check">
            <input
              type="checkbox"
              checked={ownership}
              onChange={(event) => setOwnership(event.target.checked)}
            />
            <span>{t('newTest.confirmOwnership')}</span>
          </label>

          <button
            type="button"
            className="btn btn-grad newtest-start"
            onClick={startTest}
            disabled={starting}
          >
            <Icon name="rocket" size={15} /> {starting ? t('newTest.starting') : t('newTest.start')}
          </button>
          <p className="tiny muted newtest-note">{t('newTest.note')}</p>
        </motion.section>

        <motion.aside
          className="panel newtest-side"
          initial={{ opacity: 0, y: 16 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.5, delay: 0.1 }}
        >
          <RobotMascot size={150} />
          <h3>{t('newTest.sideTitle')}</h3>
          <ol>
            <li>{t('newTest.side1')}</li>
            <li>{t('newTest.side2')}</li>
            <li>{t('newTest.side3')}</li>
            <li>{t('newTest.side4')}</li>
          </ol>
        </motion.aside>
      </div>
    </div>
  )
}
