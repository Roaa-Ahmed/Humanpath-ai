import Icon from './Icon.jsx'

/** شريط الخطوات في شاشة الاختبار */
export default function ProgressSteps({ steps }) {
  return (
    <ol className="steps">
      {steps.map((step, index) => (
        <li key={step.label} className={`step is-${step.state}`}>
          <span className="step-dot">
            {step.state === 'done' ? (
              <Icon name="check" size={15} strokeWidth={2.4} />
            ) : step.state === 'active' ? (
              <Icon name="runs" size={15} strokeWidth={2.2} />
            ) : (
              <Icon name="check" size={15} strokeWidth={2.2} />
            )}
          </span>
          <b>{step.label}</b>
          <small>{step.hint}</small>
          {index < steps.length - 1 && <i className="step-line" aria-hidden="true" />}
        </li>
      ))}
    </ol>
  )
}
