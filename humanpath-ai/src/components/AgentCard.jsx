import { motion } from 'framer-motion'
import Icon from './Icon.jsx'
import { useI18n } from '../i18n/LanguageContext.jsx'

/** كارت وكيل في شاشة الاختبار: أفاتار + شريط تقدّم + شريحة حالة */
export default function AgentCard({ agent, progress = 0, status = 'waiting', index = 0 }) {
  const { t } = useI18n()

  const statusText =
    status === 'waiting'
      ? t('agent.waiting')
      : status === 'running'
        ? t('agent.running')
        : t('agent.found', { n: agent.issues })

  return (
    <motion.article
      className={`agent-card is-${status}`}
      initial={{ opacity: 0, y: 18 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ delay: index * 0.08, duration: 0.45, ease: [0.16, 1, 0.3, 1] }}
    >
      <div className="agent-top">
        <span className={`agent-avatar tone-${agent.tone || 'brand'}`} aria-hidden="true">
          <Icon name={agent.icon || 'user'} size={18} />
        </span>
        <div className="agent-id">
          <b>{agent.name}</b>
          {agent.role !== agent.name && <small>{agent.role}</small>}
        </div>
        <span className={`agent-chip is-${status}`}>
          {status === 'running' && <i className="ping" />}
          {statusText}
        </span>
      </div>

      <div className="bar agent-bar">
        <motion.span
          initial={{ width: 0 }}
          animate={{ width: `${progress}%` }}
          transition={{ duration: 0.4, ease: 'linear' }}
        />
      </div>

      <p className="agent-task">{agent.task}</p>
    </motion.article>
  )
}
