/* HumanPath in-page observer. Injected on every navigation via add_init_script.
 * It only READS the page (apart from tagging elements with data-hp-id, and a
 * temporary outline while a screenshot is taken). Python calls window.__hp.*.
 */
(() => {
  if (window.__hp) return;

  const INTERACTIVE =
    'a[href], button, input:not([type=hidden]), select, textarea, summary, ' +
    '[role=button], [role=link], [role=tab], [role=menuitem], [role=checkbox], [role=switch], ' +
    '[role=radio], [role=combobox], [role=searchbox], [tabindex]:not([tabindex="-1"]), [onclick]';
  const GENERIC_LABEL = /^(click here|here|read more|learn more|more|more info|details|go|submit|continue|link|يلا|المزيد)$/i;

  const state = { n: 0, sigs: {}, mut: 0, mo: null, added: new Set() };

  const clean = (s) => (s || '').replace(/\s+/g, ' ').trim();
  const textOf = (el) => clean(el.innerText || el.textContent || '');

  function isVisible(el) {
    const cs = getComputedStyle(el);
    if (cs.display === 'none' || cs.visibility === 'hidden' || parseFloat(cs.opacity) < 0.02) return false;
    const r = el.getBoundingClientRect();
    return r.width > 0 && r.height > 0;
  }

  function cssPath(el) {
    if (el.id && document.querySelectorAll('#' + CSS.escape(el.id)).length === 1) return '#' + CSS.escape(el.id);
    const parts = [];
    let cur = el;
    while (cur && cur.nodeType === 1 && parts.length < 3 && cur !== document.body) {
      let part = cur.tagName.toLowerCase();
      const cls = (cur.getAttribute('class') || '').split(/\s+/).filter(Boolean)[0];
      if (cls) part += '.' + CSS.escape(cls);
      const parent = cur.parentElement;
      if (parent) {
        const same = [...parent.children].filter((c) => c.tagName === cur.tagName);
        if (same.length > 1) part += ':nth-of-type(' + (same.indexOf(cur) + 1) + ')';
      }
      parts.unshift(part);
      cur = parent;
    }
    return parts.join(' > ');
  }

  function accName(el) {
    const aria = el.getAttribute('aria-label');
    if (aria && aria.trim()) return aria.trim();
    const lb = el.getAttribute('aria-labelledby');
    if (lb) {
      const t = lb.split(/\s+/).map((id) => document.getElementById(id)).filter(Boolean)
        .map((n) => clean(n.textContent)).join(' ').trim();
      if (t) return t;
    }
    if (el.labels && el.labels.length) {
      const t = [...el.labels].map((l) => clean(l.textContent)).join(' ').trim();
      if (t) return t;
    }
    const tag = el.tagName.toLowerCase();
    if (tag === 'input' && ['button', 'submit', 'reset'].includes(el.type)) return clean(el.value);
    if (tag === 'img') return clean(el.getAttribute('alt'));
    const t = textOf(el);
    if (t) return t.slice(0, 120);
    const img = el.querySelector('img[alt]');
    if (img && clean(img.alt)) return clean(img.alt);
    const svgTitle = el.querySelector('svg title');
    if (svgTitle && clean(svgTitle.textContent)) return clean(svgTitle.textContent);
    const title = el.getAttribute('title');
    return title ? clean(title) : '';
  }

  // For form controls "has a label" must not count the placeholder: it vanishes while typing.
  function hasRealLabel(el) {
    if (clean(el.getAttribute('aria-label'))) return true;
    const lb = el.getAttribute('aria-labelledby');
    if (lb && lb.split(/\s+/).some((id) => { const n = document.getElementById(id); return n && clean(n.textContent); })) return true;
    if (el.labels && [...el.labels].some((l) => clean(l.textContent))) return true;
    return !!clean(el.getAttribute('title'));
  }

  function focusSig(el) {
    const cs = getComputedStyle(el);
    return [cs.outlineStyle, cs.outlineWidth, cs.outlineColor, cs.boxShadow, cs.borderTopColor,
      cs.borderTopWidth, cs.backgroundColor, cs.color, cs.textDecorationLine, cs.filter].join('|');
  }

  function elId(el) {
    let id = el.getAttribute('data-hp-id');
    if (!id) {
      id = String(++state.n);
      el.setAttribute('data-hp-id', id);
    }
    if (!(id in state.sigs) && el !== document.activeElement) state.sigs[id] = focusSig(el);
    return id;
  }

  function snapshot(max) {
    max = max || 160;
    const vw = window.innerWidth, vh = window.innerHeight;
    const sx = window.scrollX, sy = window.scrollY;
    const forms = [...document.querySelectorAll('form')];
    const formInfo = forms.map((f, i) => ({
      index: i, action: f.getAttribute('action') || '', method: (f.method || 'get').toLowerCase(),
      novalidate: f.noValidate, fields: [], submit: null, hasPassword: false, hasPayment: false,
      visible: isVisible(f),
    }));

    const els = [];
    const seen = new Set();
    let hidden = 0;
    for (const el of document.querySelectorAll(INTERACTIVE)) {
      if (seen.has(el)) continue;
      seen.add(el);
      if (els.length >= max) break;
      if (!isVisible(el)) { hidden++; continue; }
      const r = el.getBoundingClientRect();
      const tag = el.tagName.toLowerCase();
      const type = tag === 'input' ? (el.type || 'text').toLowerCase() : null;
      const form = el.closest('form');
      const formIndex = form ? forms.indexOf(form) : -1;
      const cx = r.left + r.width / 2, cy = r.top + r.height / 2;
      const inView = cx >= 0 && cx <= vw && cy >= 0 && cy <= vh;
      const isField = ['input', 'select', 'textarea'].includes(tag) && !['button', 'submit', 'reset', 'image'].includes(type);
      const ac = (el.getAttribute('autocomplete') || '').toLowerCase();
      const blob = (ac + ' ' + (el.name || '') + ' ' + (el.id || '') + ' ' + (el.getAttribute('placeholder') || '')).toLowerCase();
      const entry = {
        id: elId(el), tag, type,
        role: el.getAttribute('role') || '',
        name: accName(el),
        text: textOf(el).slice(0, 80),
        href: tag === 'a' ? (el.getAttribute('href') || '') : '',
        target: el.getAttribute('target') || '',
        placeholder: el.getAttribute('placeholder') || '',
        fname: el.getAttribute('name') || '',
        fid: el.id || '',
        autocomplete: ac,
        required: !!el.required || el.getAttribute('aria-required') === 'true',
        disabled: !!el.disabled || el.getAttribute('aria-disabled') === 'true',
        isField,
        hasLabel: isField ? hasRealLabel(el) : true,
        ariaInvalid: el.getAttribute('aria-invalid') === 'true',
        minlength: el.getAttribute('minlength') || '',
        pattern: el.getAttribute('pattern') || '',
        describedBy: !!el.getAttribute('aria-describedby'),
        tabbable: el.tabIndex >= 0 && !el.disabled,
        rect: { x: Math.round(r.left + sx), y: Math.round(r.top + sy), w: Math.round(r.width), h: Math.round(r.height) },
        inView,
        formIndex,
        inline: getComputedStyle(el).display === 'inline',
        cls: (el.getAttribute('class') || '').slice(0, 80),
        sel: cssPath(el),
        isSubmit: (tag === 'button' && (el.type === 'submit' || (!el.getAttribute('type') && !!form))) ||
          (tag === 'input' && ['submit', 'image'].includes(type)),
        payment: /cc-|card|cvv|cvc|iban|expir/.test(blob),
      };
      els.push(entry);
      if (formIndex >= 0) {
        const fi = formInfo[formIndex];
        if (isField) fi.fields.push(entry.id);
        if (entry.isSubmit && !fi.submit) fi.submit = entry.id;
        if (type === 'password') fi.hasPassword = true;
        if (entry.payment) fi.hasPayment = true;
      }
    }

    const imgs = [...document.images].filter(isVisible);
    const broken = imgs.filter((i) => i.complete && i.naturalWidth === 0 && i.currentSrc);
    const noAlt = imgs.filter((i) => !i.hasAttribute('alt') && i.getAttribute('role') !== 'presentation');
    const labelCounts = {};
    for (const e of els) {
      if (e.tag === 'a' && e.name && GENERIC_LABEL.test(e.name)) {
        const k = e.name.toLowerCase();
        labelCounts[k] = (labelCounts[k] || 0) + 1;
      }
    }
    const firstLink = els.find((e) => e.tag === 'a');
    const vp = document.querySelector('meta[name=viewport]');
    const h1s = document.querySelectorAll('h1');
    const doc = document.documentElement;
    const maxY = Math.max(0, Math.max(doc.scrollHeight, document.body ? document.body.scrollHeight : 0) - vh);
    const nav = performance.getEntriesByType('navigation')[0];

    return {
      url: location.href, title: document.title, lang: doc.getAttribute('lang') || '',
      viewport: { w: vw, h: vh },
      scroll: { x: sx, y: sy, maxY },
      docWidth: doc.scrollWidth, clientWidth: doc.clientWidth,
      viewportMeta: vp ? vp.getAttribute('content') || '' : null,
      h1Count: h1s.length,
      headings: [...document.querySelectorAll('h1,h2,h3')].slice(0, 12).map((h) => ({ level: h.tagName, text: textOf(h).slice(0, 80) })),
      textExcerpt: clean(document.body ? document.body.innerText : '').slice(0, 900),
      elements: els, forms: formInfo, hiddenInteractive: hidden,
      images: {
        total: imgs.length, broken: broken.length, noAlt: noAlt.length,
        brokenSamples: broken.slice(0, 3).map((i) => ({ sel: cssPath(i), src: (i.currentSrc || '').slice(0, 120) })),
        noAltSamples: noAlt.slice(0, 3).map((i) => ({ sel: cssPath(i), src: (i.currentSrc || '').slice(0, 120) })),
      },
      genericLinks: Object.entries(labelCounts).map(([name, count]) => ({ name, count })),
      landmarks: {
        main: !!document.querySelector('main,[role=main]'),
        nav: !!document.querySelector('nav,[role=navigation]'),
      },
      hasSkipLink: !!(firstLink && firstLink.href.startsWith('#') && /skip|تخط/i.test(firstLink.name)),
      dialogOpen: !!document.querySelector('dialog[open],[role=dialog]:not([hidden]),[aria-modal=true]'),
      busy: !!document.querySelector('[aria-busy=true],[class*=spinner i],[class*=loading i],[role=progressbar]'),
      load: nav ? { dcl: Math.round(nav.domContentLoadedEventEnd), load: Math.round(nav.loadEventEnd), ttfb: Math.round(nav.responseStart) } : null,
    };
  }

  function watchStart() {
    state.mut = 0;
    state.added = new Set();
    if (!state.mo) {
      state.mo = new MutationObserver((ms) => {
        for (const m of ms) {
          if (m.type === 'attributes' && (m.attributeName === 'data-hp-id' || m.attributeName === 'data-hp-hl')) continue;
          state.mut++;
          if (state.added.size > 40) continue;
          if (m.type === 'childList') {
            for (const n of m.addedNodes) {
              const el = n.nodeType === 1 ? n : n.parentElement;
              if (el && el.tagName !== 'SCRIPT' && el.tagName !== 'STYLE') state.added.add(el);
            }
          } else if (m.type === 'characterData' && m.target.parentElement) {
            state.added.add(m.target.parentElement);
          }
        }
      });
      state.mo.observe(document.documentElement, { subtree: true, childList: true, attributes: true, characterData: true });
    }
    return 0;
  }

  function focusInfo() {
    const el = document.activeElement;
    if (!el || el === document.body || el === document.documentElement) return { none: true };
    const id = el.getAttribute('data-hp-id') || elId(el);
    const cs = getComputedStyle(el);
    const outline = cs.outlineStyle !== 'none' && parseFloat(cs.outlineWidth) > 0 &&
      !/rgba\(\s*\d+,\s*\d+,\s*\d+,\s*0\s*\)|transparent/.test(cs.outlineColor);
    const base = state.sigs[id];
    const changed = base !== undefined && base !== focusSig(el);
    const r = el.getBoundingClientRect();
    return {
      none: false, id, tag: el.tagName.toLowerCase(), name: accName(el).slice(0, 80), sel: cssPath(el),
      indicator: outline || changed,
      rect: { x: Math.round(r.left), y: Math.round(r.top), w: Math.round(r.width), h: Math.round(r.height) },
      inView: r.bottom > 0 && r.top < innerHeight && r.right > 0 && r.left < innerWidth,
      inDialog: !!el.closest('dialog,[role=dialog],[aria-modal=true]'),
    };
  }

  function formFeedback() {
    const visible = (el) => { try { return isVisible(el); } catch (e) { return false; } };
    // :invalid also matches inside <form novalidate>, where the browser shows no message: do not count those.
    const nativeInvalid = [...document.querySelectorAll('input:invalid,select:invalid,textarea:invalid')]
      .filter((f) => visible(f) && !(f.form && f.form.noValidate)).length;
    const errSel = '[role=alert],[aria-live=assertive],[aria-live=polite],[class*=error i],[class*=invalid i],' +
      '[class*=danger i],[id*=error i],.help-block,.field-error,.form-error';
    const errors = [];
    for (const el of document.querySelectorAll(errSel)) {
      if (!visible(el)) continue;
      const t = textOf(el);
      if (!t || t.length > 200) continue;
      if (errors.some((e) => e.text === t)) continue;
      errors.push({
        text: t.slice(0, 120), sel: cssPath(el),
        inLive: !!el.closest('[role=alert],[aria-live=polite],[aria-live=assertive],[role=status]'),
      });
    }
    // Text that appeared after the action even when the site names its error box something unusual.
    const added = [];
    const addedList = [...state.added];
    for (const el of addedList) {
      if (!el.isConnected || !visible(el)) continue;
      const t = textOf(el);
      if (!t || t.length > 200) continue;
      if (addedList.some((o) => o !== el && el.contains(o))) continue;
      if (errors.some((e) => e.text === t) || added.some((a) => a.text === t.slice(0, 120))) continue;
      added.push({
        text: t.slice(0, 120), sel: cssPath(el),
        inLive: !!el.closest('[role=alert],[aria-live=polite],[aria-live=assertive],[role=status]'),
      });
    }
    const fields = [...document.querySelectorAll('input,select,textarea')].filter(visible);
    const ids = new Set(errors.concat(added).map((e) => e.sel));
    const describedByErr = fields.filter((f) => {
      const d = f.getAttribute('aria-describedby');
      return d && d.split(/\s+/).some((i) => { const n = document.getElementById(i); return n && ids.has(cssPath(n)); });
    }).length;
    const active = document.activeElement;
    return {
      nativeInvalid, errors, added,
      ariaInvalid: fields.filter((f) => f.getAttribute('aria-invalid') === 'true').length,
      describedByErr,
      focusOnField: !!active && ['INPUT', 'SELECT', 'TEXTAREA'].includes(active.tagName),
      mutations: state.mut,
    };
  }

  // ---- WCAG contrast -----------------------------------------------------
  const cv = document.createElement('canvas');
  cv.width = cv.height = 1;
  const cx = cv.getContext('2d', { willReadFrequently: true });
  function parseColor(c) {
    const m = /^rgba?\(\s*([\d.]+)[ ,]+([\d.]+)[ ,]+([\d.]+)(?:[ ,/]+([\d.]+%?))?\s*\)$/.exec(c);
    if (m) {
      let a = m[4] === undefined ? 1 : (m[4].endsWith('%') ? parseFloat(m[4]) / 100 : parseFloat(m[4]));
      return [+m[1], +m[2], +m[3], a];
    }
    cx.clearRect(0, 0, 1, 1);
    cx.fillStyle = '#000';
    cx.fillStyle = c;
    cx.fillRect(0, 0, 1, 1);
    const d = cx.getImageData(0, 0, 1, 1).data;
    return [d[0], d[1], d[2], d[3] / 255];
  }
  const over = (fg, bg) => {
    const a = fg[3];
    return [fg[0] * a + bg[0] * (1 - a), fg[1] * a + bg[1] * (1 - a), fg[2] * a + bg[2] * (1 - a), 1];
  };
  const lum = (c) => {
    const f = (v) => { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); };
    return 0.2126 * f(c[0]) + 0.7152 * f(c[1]) + 0.0722 * f(c[2]);
  };
  const ratio = (a, b) => { const l1 = lum(a), l2 = lum(b); return (Math.max(l1, l2) + 0.05) / (Math.min(l1, l2) + 0.05); };

  function contrast() {
    const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    const parents = new Set();
    while (walker.nextNode() && parents.size < 400) {
      const n = walker.currentNode;
      if (clean(n.nodeValue).length >= 2 && n.parentElement) parents.add(n.parentElement);
    }
    const failures = [];
    let checked = 0, uncertain = 0;
    for (const el of parents) {
      if (['SCRIPT', 'STYLE', 'NOSCRIPT', 'OPTION'].includes(el.tagName)) continue;
      if (!isVisible(el) || el.closest('[aria-hidden=true]') || el.closest(':disabled')) continue;
      const cs = getComputedStyle(el);
      let opacity = 1;
      for (let p = el; p && p.nodeType === 1; p = p.parentElement) opacity *= parseFloat(getComputedStyle(p).opacity);
      const layers = [];
      let unsure = false;
      for (let p = el; p && p.nodeType === 1; p = p.parentElement) {
        const s = getComputedStyle(p);
        if (s.backgroundImage !== 'none') { unsure = true; break; }
        const bg = parseColor(s.backgroundColor);
        if (bg[3] > 0) { layers.push(bg); if (bg[3] >= 0.99) break; }
      }
      if (unsure) { uncertain++; continue; }
      let base = [255, 255, 255, 1];
      for (let i = layers.length - 1; i >= 0; i--) base = over(layers[i], base);
      const fgRaw = parseColor(cs.color);
      const fg = over([fgRaw[0], fgRaw[1], fgRaw[2], fgRaw[3] * opacity], base);
      const size = parseFloat(cs.fontSize);
      const large = size >= 24 || (size >= 18.66 && parseInt(cs.fontWeight, 10) >= 700);
      const need = large ? 3 : 4.5;
      const r = ratio(fg, base);
      checked++;
      if (r < need) {
        failures.push({
          sel: cssPath(el), text: textOf(el).slice(0, 60), ratio: Math.round(r * 100) / 100, need,
          fg: 'rgb(' + fg.slice(0, 3).map(Math.round).join(',') + ')',
          bg: 'rgb(' + base.slice(0, 3).map(Math.round).join(',') + ')', size, large,
          id: el.getAttribute('data-hp-id') || (el.closest('[data-hp-id]') || {getAttribute: () => null}).getAttribute('data-hp-id'),
        });
      }
    }
    failures.sort((a, b) => a.ratio - b.ratio);
    return { failures: failures.slice(0, 25), total: failures.length, checked, uncertain };
  }

  function coverCheck(id) {
    const el = document.querySelector('[data-hp-id="' + id + '"]');
    if (!el) return { found: false };
    el.scrollIntoView({ block: 'center', inline: 'nearest' });
    const r = el.getBoundingClientRect();
    const top = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
    if (!top || top === el || el.contains(top)) return { found: true, covered: false };
    const cs = getComputedStyle(top);
    const tr = top.getBoundingClientRect();
    return {
      found: true, covered: true, by: cssPath(top), byPosition: cs.position,
      byText: textOf(top).slice(0, 60),
      overlapPx: Math.round(Math.max(0, Math.min(r.bottom, tr.bottom) - Math.max(r.top, tr.top))),
    };
  }

  function highlight(id, on, scroll) {
    const el = document.querySelector('[data-hp-id="' + id + '"]');
    if (!el) return false;
    if (on) {
      if (scroll) el.scrollIntoView({ block: 'center', inline: 'nearest' });
      el.setAttribute('data-hp-hl', el.style.cssText || '');
      el.style.setProperty('outline', '4px solid #ef4444', 'important');
      el.style.setProperty('outline-offset', '3px', 'important');
    } else if (el.hasAttribute('data-hp-hl')) {
      el.style.cssText = el.getAttribute('data-hp-hl');
      el.removeAttribute('data-hp-hl');
    }
    return true;
  }

  window.__hp = {
    snapshot, watchStart, focusInfo, formFeedback, contrast, coverCheck, highlight,
    mutations: () => state.mut,
  };
})();
