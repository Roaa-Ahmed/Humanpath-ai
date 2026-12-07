/**
 * روبو HumanPath — الرسمة اللي بتتكرر في التصميم.
 * SVG بسيط، ألوانه من الـ gradients اللي تحت.
 */
import { useI18n } from '../i18n/LanguageContext.jsx'

export default function RobotMascot({ size = 240, className = '', float = true }) {
  const { t } = useI18n()

  return (
    <svg
      className={`robot ${float ? 'is-float' : ''} ${className}`}
      width={size}
      height={size}
      viewBox="0 0 240 240"
      role="img"
      aria-label={t('common.robotAlt')}
    >
      <defs>
        <linearGradient id="rbBody" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor="#ffffff" />
          <stop offset="100%" stopColor="#e2daff" />
        </linearGradient>
        <linearGradient id="rbVisor" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0%" stopColor="#1a1640" />
          <stop offset="100%" stopColor="#2b2260" />
        </linearGradient>
        <linearGradient id="rbGlow" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0%" stopColor="#8b5cf6" />
          <stop offset="100%" stopColor="#38bdf8" />
        </linearGradient>
        <radialGradient id="rbHalo" cx="0.5" cy="0.5" r="0.5">
          <stop offset="0%" stopColor="#a78bfa" stopOpacity="0.5" />
          <stop offset="100%" stopColor="#a78bfa" stopOpacity="0" />
        </radialGradient>
      </defs>

      <ellipse cx="120" cy="202" rx="94" ry="26" fill="url(#rbHalo)" />

      {/* الرقبة */}
      <rect x="106" y="124" width="28" height="16" rx="8" fill="#ded7ff" />

      {/* الجسم */}
      <rect
        x="74"
        y="134"
        width="92"
        height="64"
        rx="30"
        fill="url(#rbBody)"
        stroke="#d8d1fb"
        strokeWidth="2"
      />
      <path
        d="M103 178v-16c0-7 10-7 10 0v1c0 5 6 5 6 0v-1c0-7 10-7 10 0v16"
        fill="none"
        stroke="url(#rbGlow)"
        strokeWidth="4.6"
        strokeLinecap="round"
        strokeLinejoin="round"
      />

      {/* الرأس */}
      <rect
        x="56"
        y="36"
        width="128"
        height="96"
        rx="38"
        fill="url(#rbBody)"
        stroke="#d8d1fb"
        strokeWidth="2"
      />

      {/* سماعات الأذن */}
      <circle cx="54" cy="86" r="15" fill="#1d1940" />
      <circle cx="54" cy="86" r="15" fill="none" stroke="#60a5fa" strokeWidth="2.5" opacity="0.7" />
      <circle cx="186" cy="86" r="15" fill="#1d1940" />
      <circle cx="186" cy="86" r="15" fill="none" stroke="#60a5fa" strokeWidth="2.5" opacity="0.7" />

      {/* الشاشة */}
      <rect x="72" y="50" width="96" height="66" rx="27" fill="url(#rbVisor)" />

      {/* العيون */}
      <path d="M90 92c5-13 17-13 22 0" fill="none" stroke="#7dd3fc" strokeWidth="6" strokeLinecap="round" />
      <path d="M128 92c5-13 17-13 22 0" fill="none" stroke="#7dd3fc" strokeWidth="6" strokeLinecap="round" />

      {/* لمعة */}
      <circle cx="83" cy="60" r="3" fill="#ffffff" opacity="0.3" />
    </svg>
  )
}
