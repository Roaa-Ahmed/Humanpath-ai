import Icon from './Icon.jsx'

/**
 * موك أب لمتصفح: بيستخدم في صفحة المشكلة (مع تعليق توضيحي)
 * وفي صفحة المقارنة (قبل / بعد).
 */
export default function BrowserMockup({
  variant = 'before',
  annotation,
  url = 'example.com',
  siteName = '',
  compact = false,
}) {
  const isAfter = variant === 'after'

  return (
    <div className={`mockup ${compact ? 'is-compact' : ''} ${isAfter ? 'is-after' : 'is-before'}`}>
      <div className="mockup-chrome">
        <span className="dots">
          <i />
          <i />
          <i />
        </span>
        <span className="mockup-url">
          <Icon name="lock" size={11} />
          <span className="en">{url}</span>
        </span>
        <Icon name="chevron" size={12} className="mockup-chev" />
      </div>

      <div className="mockup-nav">
        {siteName ? <span className="mockup-brand">{siteName}</span> : <Icon name="cart" size={15} />}
        <span className="mockup-links">
          <span>Home</span>
          <span>Shop</span>
          <span>About</span>
          <span>Contact</span>
        </span>
        <span className="mockup-nav-end">
          <Icon name="search" size={14} />
          {isAfter ? (
            <span className="mockup-cta">Sign Up</span>
          ) : (
            <span className="mockup-user">
              <Icon name="user" size={14} />
            </span>
          )}
        </span>
      </div>

      <div className="mockup-hero">
        <div className="mockup-copy">
          <h4>Discover Amazing Products</h4>
          <p>Shop smarter. Live better.</p>
          <span className="mockup-btn">Shop Now →</span>
        </div>
        <div className="mockup-art" aria-hidden="true">
          <span className="mockup-tile is-a">
            <Icon name="cart" size={15} />
          </span>
          <span className="mockup-tile is-b">
            <Icon name="star" size={13} />
          </span>
          <span className="mockup-tile is-c">
            <Icon name="layers" size={14} />
          </span>
        </div>
      </div>

      {annotation && (
        <div className={`mockup-note ${isAfter ? 'is-good' : 'is-bad'}`}>
          <Icon name={isAfter ? 'check' : 'alert'} size={13} />
          {annotation}
        </div>
      )}
    </div>
  )
}
