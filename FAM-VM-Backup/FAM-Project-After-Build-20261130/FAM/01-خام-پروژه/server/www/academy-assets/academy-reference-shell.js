(() => {
  'use strict';
  const $ = (id) => document.getElementById(id);
  const root = $('app-root');
  if (!root || document.querySelector('.app-shell')) return;
  const normSearch = s => String(s || '').replace(/[\u200c\u0640]/g, '').replace(/ي/g, 'ی').replace(/ك/g, 'ک').replace(/[إأآ]/g, 'ا').replace(/ة/g, 'ه').toLowerCase().trim();
  const isOfflineMode = () => Boolean(window.FamAcademyBridge?.offline || location.protocol === 'file:');

  const oldHeader = document.querySelector('.fa-topbar');
  const oldButtons = ['btn-paths', 'btn-blueprint', 'btn-coverage', 'btn-back-paths']
    .map($).filter(Boolean);
  const stageBar = $('fam-stage4-bar');
  const searchWrap = $('s4-search-wrap');
  const planner = $('fam-stage4-panel');
  const offlineNote = document.querySelector('body > [role="note"]');
  const accountTools = $('academy-account-tools');

  function el(tag, cls, text) {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  const skip = el('a', 'skip-link', 'پرش به محتوا');
  skip.href = '#app-root';
  const backdrop = el('div', 'fam-campus-backdrop');
  backdrop.setAttribute('aria-hidden', 'true');
  document.body.insertBefore(backdrop, document.body.firstChild);
  document.body.insertBefore(skip, backdrop);

  const iconPaths = {
    home: 'M3 10.5 12 3l9 7.5M5.5 9.5V20h13V9.5M10 20v-6h4v6',
    route: 'M6 19a2 2 0 1 0 0-4 2 2 0 0 0 0 4ZM18 9a2 2 0 1 0 0-4 2 2 0 0 0 0 4ZM8 17h6.5a3.5 3.5 0 0 0 0-7h-5a3.5 3.5 0 0 1 0-7H16',
    lab: 'M9 3h6M10 3v6L4.5 19a2 2 0 0 0 1.8 3h11.4a2 2 0 0 0 1.8-3L14 9V3M7.5 15h9',
    book: 'M4 5.5A2.5 2.5 0 0 1 6.5 3H20v15H6.5A2.5 2.5 0 0 0 4 20.5v-15ZM4 20.5A2.5 2.5 0 0 1 6.5 23H20M9 7.5h7M9 11h5',
    chart: 'M4 20V10M10 20V4M16 20v-8M21 20H3',
    glossary: 'M4 5.5A2.5 2.5 0 0 1 6.5 3H20v15H6.5A2.5 2.5 0 0 0 4 20.5v-15ZM9 7h7M9 11h7M9 15h4',
    search: 'M11 18a7 7 0 1 0 0-14 7 7 0 0 0 0 14ZM20 20l-4-4',
    menu: 'M4 7h16M4 12h16M4 17h16',
    sun: 'M12 16a4 4 0 1 0 0-8 4 4 0 0 0 0 8ZM12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4',
    moon: 'M20 14.5A8 8 0 0 1 9.5 4 8 8 0 1 0 20 14.5Z',
    user: 'M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8ZM4.5 20.5a7.5 7.5 0 0 1 15 0',
    help: 'M9.1 9a3 3 0 1 1 5.8 1c-.7 1.2-2.9 1.6-2.9 3.5M12 17.5h.01M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0Z',
    portal: 'M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z',
    palette: 'M12 3a9 9 0 0 0 0 18h1.5a2.5 2.5 0 0 0 0-5H13a1.5 1.5 0 0 1 0-3h3.5A4.5 4.5 0 0 0 21 8.5C21 5.4 17 3 12 3ZM7.5 11.5h.01M10 8h.01M14.5 8h.01M17 11h.01'
  };

  function icon(name, size = 18) {
    const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
    svg.setAttribute('viewBox', '0 0 24 24');
    svg.setAttribute('width', String(size));
    svg.setAttribute('height', String(size));
    svg.setAttribute('fill', 'none');
    svg.setAttribute('stroke', 'currentColor');
    svg.setAttribute('stroke-width', '1.8');
    svg.setAttribute('stroke-linecap', 'round');
    svg.setAttribute('stroke-linejoin', 'round');
    svg.setAttribute('aria-hidden', 'true');
    const p = document.createElementNS('http://www.w3.org/2000/svg', 'path');
    p.setAttribute('d', iconPaths[name] || iconPaths.book);
    svg.appendChild(p);
    return svg;
  }

  function hexBrandSvg() {
    const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
    svg.setAttribute('viewBox', '0 0 40 40');
    svg.setAttribute('width', '28');
    svg.setAttribute('height', '28');
    svg.setAttribute('aria-hidden', 'true');
    svg.innerHTML =
      '<defs><linearGradient id="famHexG" x1="0" y1="0" x2="1" y2="1"><stop stop-color="#00d4ff"/><stop offset="1" stop-color="#3b82f6"/></linearGradient></defs>' +
      '<path d="M20 3 L34.7 11.5 V28.5 L20 37 L5.3 28.5 V11.5 Z" fill="none" stroke="url(#famHexG)" stroke-width="2.4"/>' +
      '<path d="M20 13 L13 26 M20 13 L27 26 M13 26 L27 26" stroke="#7dd3fc" stroke-width="1.5" opacity=".85"/>' +
      '<circle cx="20" cy="13" r="3.2" fill="#00d4ff"/>' +
      '<circle cx="13" cy="26" r="2.6" fill="#3b82f6"/>' +
      '<circle cx="27" cy="26" r="2.6" fill="#34d399"/>';
    return svg;
  }

  const shell = el('div', 'app-shell');
  const sidebar = el('aside', 'sidebar');
  sidebar.id = 'academy-sidebar';

  const brand = el('a', 'brand');
  brand.href = '#/dashboard';
  brand.dataset.action = 'home';
  brand.setAttribute('aria-label', 'FAM Academy — خانه');
  const logo = el('span', 'brand-logo');
  logo.append(hexBrandSvg());
  const brandCopy = el('span', 'brand-copy');
  const brandName = el('b', 'ltr');
  brandName.innerHTML = 'FAM<em>Academy</em>';
  const brandSub = el('small', 'ltr', 'NETWORK ENGINEERING');
  brandCopy.append(brandName, brandSub);
  brand.append(logo, brandCopy);

  const nav = el('nav', 'side-nav');
  nav.setAttribute('aria-label', 'ناوبری اصلی');
  const simCmdTotal = Number(window.FamAcademySimulator?.commandCount || 0) + 10;
  const navItems = [
    ['home', 'خانه و داشبورد', 'home', 'home', ''],
    ['paths', 'مسیرها و ۱۲۷ درس', 'route', 'paths', '۱۲۷'],
    ['lab', 'آزمایشگاه و شبیه‌ساز CLI', 'lab', 'lab', (simCmdTotal > 10 ? simCmdTotal : 134).toLocaleString('fa-IR')],
    ['progress', 'پیشرفت و آمار من', 'chart', 'progress', ''],
    ['planner', 'برنامه مطالعه و نقشه راه', 'book', 'planner', ''],
    ['glossary', 'واژه‌نامه جامع شبکه', 'glossary', 'glossary', ''],
    ['coverage', 'پوشش فرمان‌های IOS', 'book', 'coverage', '']
  ];
  const navLinks = new Map();
  let lessonsPill = null;
  const routeHrefMap = {
    home: '#/dashboard',
    paths: '#/paths',
    lab: '#/lab',
    progress: '#/progress',
    planner: '#fam-stage4-panel',
    glossary: '#s4-glossary-card',
    coverage: '#/coverage'
  };
  for (const [id, label, ico, act, pillText] of navItems) {
    const a = el('a', 'side-link');
    a.href = routeHrefMap[act] || '#/dashboard';
    a.dataset.action = act;
    const i = el('span', 'side-icon');
    i.append(icon(ico, 19));
    const copy = el('span', 'side-copy');
    copy.append(el('span', 'side-label', label));
    a.append(i, copy);
    if (pillText) {
      const pill = el('span', 'side-pill', pillText);
      pill.setAttribute('aria-hidden', 'true');
      if (id === 'paths') lessonsPill = pill;
      a.append(pill);
    }
    nav.append(a);
    navLinks.set(id, a);
  }

  // Study Focus Timer widget (inspired by 641d02e)
  const timerBox = el('div', 'side-timer');
  const timerHead = el('div', 'side-timer-head');
  timerHead.append(el('span', '', 'تایمر مطالعه متمرکز'));
  const timerPreset = el('button', 'side-timer-btn', '۴۵ دقیقه');
  timerPreset.type = 'button';
  timerPreset.title = 'تغییر مدت (۲۵ / ۴۵ / ۶۰ دقیقه)';
  timerHead.append(timerPreset);
  const timerDisplay = el('div', 'side-timer-display', '45:00');
  const timerControls = el('div', 'side-timer-controls');
  const timerStart = el('button', 'side-timer-btn primary', 'شروع');
  timerStart.type = 'button';
  const timerReset = el('button', 'side-timer-btn', 'ریست');
  timerReset.type = 'button';
  timerControls.append(timerStart, timerReset);
  const timerMeta = el('div', 'side-timer-meta', 'مطالعه امروز: ۰ دقیقه');
  timerBox.append(timerHead, timerDisplay, timerControls, timerMeta);

  const TIMER_KEY = 'fam.academy.timer.v1.' + (window.FamAcademyBridge?.user?.username || 'guest');
  const presets = [25, 45, 60];
  let presetIdx = 1;
  let remainingSec = presets[presetIdx] * 60;
  let timerHandle = null;
  const todayKey = () => {
    const d = new Date();
    return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
  };
  const loadTodayMins = () => {
    try {
      const raw = JSON.parse(localStorage.getItem(TIMER_KEY) || '{}');
      return raw.day === todayKey() ? Math.max(0, Number(raw.minutes) || 0) : 0;
    } catch (_) { return 0; }
  };
  let todayMinutes = loadTodayMins();
  const renderTimer = () => {
    const m = Math.floor(remainingSec / 60);
    const s = remainingSec % 60;
    timerDisplay.textContent = `${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`;
    timerPreset.textContent = `${presets[presetIdx].toLocaleString('fa-IR')} دقیقه`;
    timerMeta.textContent = `مطالعه امروز: ${todayMinutes.toLocaleString('fa-IR')} دقیقه`;
    timerStart.textContent = timerHandle ? 'توقف' : 'شروع';
  };
  let secAccum = 0;
  timerStart.addEventListener('click', () => {
    if (timerHandle) {
      clearInterval(timerHandle);
      timerHandle = null;
      renderTimer();
      return;
    }
    timerHandle = setInterval(() => {
      if (remainingSec > 0) {
        remainingSec -= 1;
        secAccum += 1;
        if (secAccum >= 60) {
          secAccum = 0;
          todayMinutes += 1;
          try { localStorage.setItem(TIMER_KEY, JSON.stringify({ day: todayKey(), minutes: todayMinutes })); } catch (_) {}
        }
      } else {
        clearInterval(timerHandle);
        timerHandle = null;
      }
      renderTimer();
    }, 1000);
    renderTimer();
  });
  timerReset.addEventListener('click', () => {
    if (timerHandle) { clearInterval(timerHandle); timerHandle = null; }
    remainingSec = presets[presetIdx] * 60;
    secAccum = 0;
    renderTimer();
  });
  timerPreset.addEventListener('click', () => {
    if (timerHandle) { clearInterval(timerHandle); timerHandle = null; }
    presetIdx = (presetIdx + 1) % presets.length;
    remainingSec = presets[presetIdx] * 60;
    secAccum = 0;
    renderTimer();
  });
  renderTimer();

  // Sidebar Progress Card
  const pathCard = el('div', 'side-path');
  pathCard.append(el('div', 'side-path-head', 'پیشرفت کل آکادمی'), el('div', 'side-path-name', 'Curriculum 5.0 + Automation'));
  const pathMeter = el('div', 'meter');
  const pathFill = el('i');
  pathMeter.append(pathFill);
  const pathMeta = el('div', 'side-path-meta', '');
  pathCard.append(pathMeter, pathMeta);

  let totalCatalogLessons = 127;
  let quickSearchLessons = [];
  const syncSidebarProgress = () => {
    const done = window.FamAcademyCatalog?.getCompletedSet ? window.FamAcademyCatalog.getCompletedSet().size : 0;
    const pct = totalCatalogLessons ? Math.round((done * 100) / totalCatalogLessons) : 0;
    pathFill.style.width = `${pct}%`;
    pathMeta.textContent = `${done.toLocaleString('fa-IR')} از ${totalCatalogLessons.toLocaleString('fa-IR')} درس (${pct.toLocaleString('fa-IR')}٪)`;
  };
  const loadCatalogForShell = () => (
    window.FamAcademyBridge && typeof window.FamAcademyBridge.fetchCatalog === 'function'
      ? window.FamAcademyBridge.fetchCatalog()
      : fetch('/academy-assets/curriculum-catalog.json', { cache: 'no-store' })
          .then(response => { if (!response.ok) throw new Error('catalog unavailable'); return response.json(); })
  );
  loadCatalogForShell()
    .then(catalog => {
      quickSearchLessons = (catalog.paths || []).flatMap(path =>
        (path.courses || []).flatMap(course =>
          (course.lessons || []).map(l => ({
            id: l.id,
            title: l.title || l.id,
            titleEn: l.titleEn || '',
            summary: l.summary || l.description || '',
            course: course.title || '',
            path: path.title || '',
            hay: normSearch([l.title, l.titleEn, l.id, l.summary, l.description, course.title, ...(Array.isArray(l.keywords) ? l.keywords : [])].filter(Boolean).join(' '))
          }))
        )
      );
      totalCatalogLessons = quickSearchLessons.length;
      if (lessonsPill) lessonsPill.textContent = totalCatalogLessons.toLocaleString('fa-IR');
      syncSidebarProgress();
    })
    .catch(() => { pathMeta.textContent = 'فهرست درس‌ها در دسترس نیست'; });

  const portalNav = el('nav', 'side-nav');
  portalNav.setAttribute('aria-label', 'دسترسی به پنل FAM');
  const styleNavBtn = el('button', 'side-link');
  styleNavBtn.type = 'button';
  styleNavBtn.id = 'fam-side-style-btn';
  const styleNavIcon = el('span', 'side-icon');
  styleNavIcon.append(icon('palette', 18));
  const styleNavCopy = el('span', 'side-copy');
  styleNavCopy.append(el('span', 'side-label', 'سبک ظاهری آکادمی'));
  const styleNavPill = el('span', 'side-pill', '۱۰ طرح');
  styleNavPill.setAttribute('aria-hidden', 'true');
  styleNavBtn.append(styleNavIcon, styleNavCopy, styleNavPill);
  portalNav.append(styleNavBtn);

  const backFam = el('a', 'side-link');
  const offline = isOfflineMode();
  backFam.href = offline ? '#/dashboard' : '/app';
  if (offline) backFam.dataset.action = 'home';
  const backIcon = el('span', 'side-icon');
  backIcon.append(icon('portal', 18));
  backFam.append(backIcon, el('span', 'side-label', offline ? 'نسخه آفلاین آکادمی' : 'بازگشت به پنل اصلی FAM'));
  portalNav.append(backFam);

  const sideFoot = el('div', 'side-foot');
  sideFoot.append(el('span', 'live-dot'), el('span', '', 'محتوای آموزشی و شبیه‌ساز محلی'));

  sidebar.append(
    brand,
    el('div', 'side-sep', 'مسیر آموزش'),
    nav,
    el('div', 'side-sep', 'تمرکز و پیشرفت'),
    timerBox,
    pathCard,
    el('div', 'side-sep', 'دسترسی‌ها'),
    portalNav,
    sideFoot
  );

  // Main Area & Sticky Glass Topbar
  const appMain = el('div', 'app-main');
  const topbar = el('header', 'topbar');
  const menuButton = el('button', 'icon-btn academy-menu-toggle');
  menuButton.type = 'button';
  menuButton.setAttribute('aria-controls', 'academy-sidebar');
  menuButton.setAttribute('aria-expanded', 'true');
  menuButton.setAttribute('aria-label', 'باز و بسته کردن منو');
  menuButton.title = 'باز و بسته کردن منو';
  menuButton.append(icon('menu', 18));

  const topTitle = el('div', 'academy-top-title');
  topTitle.append(el('b', '', 'آکادمی فام'), el('small', 'ltr', 'FAM ACADEMY · LIVE TOPOLOGY UI'));

  const crumbs = el('nav', 'crumbs academy-route-crumbs');
  crumbs.setAttribute('aria-label', 'مسیر صفحه');

  const topActions = el('div', 'top-actions');
  const search = el('button', 'search-trigger');
  search.type = 'button';
  search.setAttribute('aria-label', 'جست‌وجو');
  search.append(icon('search', 16), el('span', '', 'جست‌وجو در ۱۲۷ درس'), el('kbd', '', 'Ctrl K'));

  const labQuick = el('a', 'top-chip');
  labQuick.href = '#/lab';
  labQuick.dataset.action = 'lab';
  labQuick.append(el('span', '', 'آزمایشگاه CLI'));

  const styleTrigger = el('button', 'top-chip style-picker-trigger');
  styleTrigger.type = 'button';
  styleTrigger.id = 'fam-style-picker-btn';
  styleTrigger.setAttribute('aria-label', 'انتخاب یا تغییر سبک ظاهری آکادمی');
  styleTrigger.title = 'انتخاب یا تغییر سبک ظاهری (۱۰ طرح)';
  const styleTriggerLabel = el('span', 'style-trigger-label', 'سبک نمایش');
  styleTrigger.append(icon('palette', 15), styleTriggerLabel);

  const theme = el('button', 'icon-btn theme-toggle');
  theme.type = 'button';
  const help = el('button', 'icon-btn');
  help.type = 'button';
  help.setAttribute('aria-label', 'راهنمای آکادمی');
  help.title = 'راهنمای آکادمی';
  help.append(icon('help', 18));

  const progressBtn = el('a', 'icon-btn');
  progressBtn.href = '#/progress';
  progressBtn.dataset.action = 'progress';
  progressBtn.setAttribute('aria-label', 'پیشرفت من');
  progressBtn.title = 'پیشرفت من';
  progressBtn.append(icon('user', 18));

  topActions.append(search, labQuick, styleTrigger, theme, help, progressBtn);
  topbar.append(menuButton, topTitle, crumbs, topActions);

  const hiddenTools = el('div', 'sr-only');
  hiddenTools.hidden = true;
  for (const button of oldButtons) hiddenTools.append(button);

  const offlineHost = el('div', 'offline-banner-host');
  if (offlineNote) offlineHost.append(offlineNote);

  root.className = 'page';
  root.removeAttribute('style');
  appMain.append(topbar);
  if (offlineNote) appMain.append(offlineHost);
  if (accountTools && window.FamAcademyBridge?.sharedProgressLocked) {
    accountTools.classList.add('is-locked');
    appMain.append(accountTools);
  }
  appMain.append(root, hiddenTools);
  if (accountTools && !window.FamAcademyBridge?.sharedProgressLocked) appMain.append(accountTools);
  for (const node of [searchWrap, stageBar, planner]) if (node) appMain.append(node);

  // Mobile Bottom Nav
  const bottom = el('nav', 'bottom-nav');
  bottom.setAttribute('aria-label', 'ناوبری اصلی موبایل');
  const bottomActions = [
    ['home', 'خانه', 'home'],
    ['paths', 'مسیرها', 'route'],
    ['lab', 'آزمایشگاه', 'lab'],
    ['progress', 'پیشرفت', 'chart'],
    ['planner', 'برنامه', 'book']
  ];
  for (const [act, label, ico] of bottomActions) {
    const a = el('a', '');
    a.href = routeHrefMap[act] || '#/dashboard';
    a.dataset.action = act;
    a.append(icon(ico, 20), el('span', '', label));
    bottom.append(a);
  }

  shell.append(sidebar, appMain, bottom);
  document.body.insertBefore(shell, oldHeader || document.body.firstChild);
  oldHeader?.remove();

  function setActive(act) {
    const group = navLinks.has(act) ? act : 'home';
    for (const [id, a] of navLinks) {
      const active = id === group;
      a.classList.toggle('active', active);
      if (active) a.setAttribute('aria-current', 'page');
      else a.removeAttribute('aria-current');
    }
    bottom.querySelectorAll('a').forEach(a => a.classList.toggle('active', a.dataset.action === group));
    const labels = {
      home: 'خانه و داشبورد',
      paths: 'مسیرهای یادگیری',
      lab: 'آزمایشگاه و شبیه‌ساز CLI',
      progress: 'پیشرفت من',
      planner: 'برنامه مطالعه',
      glossary: 'واژه‌نامه جامع',
      coverage: 'پوشش فرمان‌های IOS'
    };
    crumbs.replaceChildren(el('span', 'crumb current', labels[group] || 'آکادمی'));
    document.title = (labels[group] || 'آکادمی') + ' — FAM Academy';
    syncSidebarProgress();
  }

  function clickExisting(id) {
    const b = $(id);
    if (b) b.click();
  }
  function showPlanner(target) {
    if (planner) {
      planner.classList.add('open');
      planner.scrollIntoView({ behavior: 'smooth', block: 'start' });
    }
    if (target) {
      const node = $(target);
      if (node) node.scrollIntoView({ behavior: 'smooth', block: 'center' });
    }
  }

  function action(act) {
    setActive(act);
    if (act === 'paths') {
      if (location.hash !== '#/paths') location.hash = '#/paths';
      else { location.hash = '#/dashboard'; location.hash = '#/paths'; }
      root.scrollIntoView({ behavior: 'smooth', block: 'start' });
    } else if (act === 'lab') {
      if (location.hash !== '#/lab') location.hash = '#/lab';
      else window.FamAcademyCatalog?.renderLabWorkbench && window.dispatchEvent(new CustomEvent('fam-open-lab'));
      root.scrollIntoView({ behavior: 'smooth', block: 'start' });
    } else if (act === 'home' || act === 'lessons') {
      if (location.hash !== '#/dashboard') location.hash = '#/dashboard';
      else clickExisting('btn-paths');
      root.scrollIntoView({ behavior: 'smooth', block: 'start' });
    } else if (act === 'progress') {
      if (location.hash !== '#/progress') location.hash = '#/progress';
      else window.FamJourney?.renderProgress();
      root.scrollIntoView({ behavior: 'smooth', block: 'start' });
    } else if (act === 'coverage') {
      if (location.hash !== '#/coverage') location.hash = '#/coverage';
      else window.dispatchEvent(new CustomEvent('fam-open-coverage'));
      root.scrollIntoView({ behavior: 'smooth', block: 'start' });
    } else if (act === 'sample') {
      clickExisting('btn-blueprint');
      root.scrollIntoView({ behavior: 'smooth', block: 'start' });
    } else if (act === 'planner') {
      clickExisting('s4-toggle-btn');
      showPlanner();
    } else if (act === 'glossary') {
      showPlanner('s4-glossary-card');
    }
  }

  shell.addEventListener('click', (event) => {
    const a = event.target.closest('[data-action]');
    if (!a) return;
    event.preventDefault();
    action(a.dataset.action);
    if (shell.classList.contains('academy-menu-mobile-open')) {
      shell.classList.remove('academy-menu-mobile-open');
      syncMenu(false);
    }
  });

  function syncMenu(open) {
    menuButton.setAttribute('aria-expanded', String(open));
    menuButton.classList.toggle('is-collapsed', !open);
    sidebar.inert = !open;
    sidebar.setAttribute('aria-hidden', String(!open));
  }
  const mqMobile = window.matchMedia('(max-width: 860px)');
  syncMenu(!mqMobile.matches);
  const handleViewportChange = (e) => {
    if (!e.matches) {
      shell.classList.remove('academy-menu-mobile-open');
      syncMenu(!shell.classList.contains('academy-menu-collapsed'));
    } else {
      syncMenu(shell.classList.contains('academy-menu-mobile-open'));
    }
  };
  if (typeof mqMobile.addEventListener === 'function') mqMobile.addEventListener('change', handleViewportChange);
  else if (typeof mqMobile.addListener === 'function') mqMobile.addListener(handleViewportChange);

  backdrop.addEventListener('click', () => {
    if (shell.classList.contains('academy-menu-mobile-open')) {
      shell.classList.remove('academy-menu-mobile-open');
      syncMenu(false);
    }
  });
  menuButton.addEventListener('click', () => {
    if (mqMobile.matches) {
      const open = shell.classList.toggle('academy-menu-mobile-open');
      syncMenu(open);
    } else {
      const collapsed = shell.classList.toggle('academy-menu-collapsed');
      syncMenu(!collapsed);
    }
  });

  function openQuickSearch() {
    let dialog = $('fam-qsearch-dialog');
    if (!dialog) {
      dialog = document.createElement('dialog');
      dialog.id = 'fam-qsearch-dialog';
      dialog.className = 'fam-qsearch-dialog';
      dialog.setAttribute('aria-label', 'جست‌وجوی سریع درس‌ها');
      const head = el('div', 'fam-qsearch-head');
      const qInput = document.createElement('input');
      qInput.type = 'search';
      qInput.className = 'fam-qsearch-input';
      qInput.placeholder = 'نام درس، پروتکل یا موضوع را بنویسید (مثلاً OSPF، VLAN، BGP، Terraform)…';
      const closeBtn = el('button', 'btn', 'بستن');
      closeBtn.type = 'button';
      closeBtn.addEventListener('click', () => dialog.close());
      head.append(qInput, closeBtn);
      const list = el('div', 'fam-qsearch-list');
      list.setAttribute('role', 'listbox');
      list.setAttribute('aria-label', 'نتایج جست‌وجو');
      dialog.append(head, list);
      let activeIdx = -1;
      const syncActiveHit = (nextIdx) => {
        const hits = [...list.querySelectorAll('.fam-qsearch-hit')];
        if (!hits.length) { activeIdx = -1; return; }
        activeIdx = ((nextIdx % hits.length) + hits.length) % hits.length;
        hits.forEach((btn, idx) => {
          const isAct = idx === activeIdx;
          btn.classList.toggle('is-active', isAct);
          btn.setAttribute('aria-selected', String(isAct));
          if (isAct && typeof btn.scrollIntoView === 'function') {
            btn.scrollIntoView({ block: 'nearest' });
          }
        });
      };
      const renderHits = (query) => {
        const q = normSearch(query);
        const allMatches = q
          ? quickSearchLessons.filter(item => item.hay.includes(q))
          : quickSearchLessons;
        const limit = q ? 30 : 12;
        const matches = allMatches.slice(0, limit);
        list.replaceChildren();
        activeIdx = -1;
        if (!matches.length) {
          list.append(el('div', 'journey-empty', 'درسی با این عبارت پیدا نشد.'));
          return;
        }
        if (q && allMatches.length > matches.length) {
          const info = el('div', 'fam-qsearch-count', `نمایش ${matches.length.toLocaleString('fa-IR')} مورد اول از ${allMatches.length.toLocaleString('fa-IR')} نتیجه`);
          info.style.cssText = 'font-size:12px;color:var(--muted);padding:4px 8px 6px;';
          list.append(info);
        }
        matches.forEach((item, idx) => {
          const btn = document.createElement('button');
          btn.type = 'button';
          btn.className = 'fam-qsearch-hit';
          btn.setAttribute('role', 'option');
          btn.setAttribute('aria-selected', 'false');
          const title = el('strong', '', item.title);
          const meta = el('small', '', `${item.path} · ${item.course}`);
          btn.append(title, meta);
          btn.addEventListener('mouseenter', () => syncActiveHit(idx));
          btn.addEventListener('click', () => {
            dialog.close();
            location.hash = '#' + encodeURIComponent(item.id);
          });
          list.append(btn);
        });
        syncActiveHit(0);
      };
      qInput.addEventListener('input', () => renderHits(qInput.value));
      qInput.addEventListener('keydown', (e) => {
        if (e.key === 'ArrowDown') {
          e.preventDefault();
          syncActiveHit(activeIdx + 1);
        } else if (e.key === 'ArrowUp') {
          e.preventDefault();
          syncActiveHit(activeIdx - 1);
        } else if (e.key === 'Enter') {
          const hits = [...list.querySelectorAll('.fam-qsearch-hit')];
          if (hits.length) {
            e.preventDefault();
            (hits[activeIdx >= 0 ? activeIdx : 0]).click();
          }
        }
      });
      dialog.addEventListener('click', e => { if (e.target === dialog) dialog.close(); });
      dialog._renderHits = renderHits;
      dialog._input = qInput;
      document.body.append(dialog);
    }
    if (typeof dialog.showModal === 'function') {
      if (!dialog.open) dialog.showModal();
      dialog._renderHits(dialog._input.value);
      dialog._input.focus();
      dialog._input.select();
    } else {
      const input = $('s4-search');
      if (input) input.focus();
    }
  }

  search.addEventListener('click', openQuickSearch);
  document.addEventListener('keydown', (event) => {
    if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'k') {
      event.preventDefault();
      openQuickSearch();
    }
  });

  function syncTheme() {
    const light = document.documentElement.dataset.theme === 'light';
    theme.replaceChildren(icon(light ? 'moon' : 'sun', 18));
    theme.setAttribute('aria-label', light ? 'تغییر به تم تیره' : 'تغییر به تم روشن');
    theme.title = light ? 'تغییر به تم تیره' : 'تغییر به تم روشن';
    theme.setAttribute('aria-pressed', String(light));
  }
  syncTheme();
  theme.addEventListener('click', () => {
    const next = document.documentElement.dataset.theme === 'light' ? 'dark' : 'light';
    document.documentElement.dataset.theme = next;
    try {
      localStorage.setItem('fam.academy.theme', next);
      localStorage.setItem('fam.ui.theme', next === 'light' ? 'light' : 'original');
    } catch (_) {}
    syncTheme();
  });

  help.addEventListener('click', () => {
    let dialog = $('academy-help-dialog');
    if (!dialog) {
      dialog = el('dialog', 'card');
      dialog.id = 'academy-help-dialog';
      const close = el('button', 'btn primary', 'بستن');
      close.type = 'button';
      close.addEventListener('click', () => dialog.close());
      dialog.append(
        el('h2', '', 'راهنمای سریع آکادمی فام'),
        el('p', '', 'از منوی راست می‌توانید بین داشبورد، مسیرهای یادگیری (۱۲۷ درس)، آزمایشگاه مستقل CLI، آمار پیشرفت و واژه‌نامه جابه‌جا شوید. داخل هر درس فهرست بخش‌ها (TOC)، یادداشت شخصی، شبیه‌ساز CLI و آزمون ۱۲سؤالی در دسترس است. با کلید Ctrl+K سریع در تمام درس‌ها جست‌وجو کنید.'),
        close
      );
      dialog.addEventListener('click', e => { if (e.target === dialog) dialog.close(); });
      document.body.append(dialog);
    }
    if (!dialog.open) dialog.showModal();
  });

  document.addEventListener('keydown', (event) => {
    if (event.key === 'Escape' && shell.classList.contains('academy-menu-mobile-open')) {
      shell.classList.remove('academy-menu-mobile-open');
      syncMenu(false);
    }
  });

  const syncHashState = () => {
    if (location.hash === '#/progress') setActive('progress');
    else if (location.hash === '#/paths') setActive('paths');
    else if (location.hash === '#/lab') setActive('lab');
    else if (location.hash === '#/coverage') setActive('coverage');
    else setActive('home');
  };
  window.addEventListener('hashchange', syncHashState);
  window.addEventListener('fam-view-changed', e => {
    const view = e?.detail?.view;
    if (view) setActive(view);
  });
  window.addEventListener('fam-academy-progress-updated', syncSidebarProgress);
  syncHashState();

  /* ==================== 10-STYLE VISUAL ENGINE & GALLERY PICKER ==================== */
  const STYLE_STORAGE_KEY = 'fam.academy.style.v1';
  const VISUAL_STYLES = [
    {
      id: 'islands',
      num: '۱',
      title: 'داشبورد جزیره‌ای سه‌بعدی',
      shortTitle: 'جزیره‌ای ۳بعدی',
      badge: 'روشن · سه‌بعدی تعاملی',
      desc: 'مسیر یادگیری به شکل جزیره‌های سه‌بعدی متصل با جاده‌های نورانی، کارت ماژول فعال و حس زنده و پرانرژی.',
      defaultTheme: 'light',
      thumb: '/academy-assets/themes/thumb-islands.webp',
      swatches: ['#f4f6fc', '#4f63ff', '#16c79a']
    },
    {
      id: 'neon-lab',
      num: '۲',
      title: 'آزمایشگاه و درس زنده',
      shortTitle: 'آزمایشگاه نئونی',
      badge: 'تیره · نئونی شیشه‌ای',
      desc: 'روترهای سه‌بعدی با فیبر نوری درخشان، اسلایدر زنده MTU، پنل‌های شیشه‌ای و آزمون بصری رنگی.',
      defaultTheme: 'dark',
      thumb: '/academy-assets/themes/thumb-neon-lab.webp',
      swatches: ['#070a16', '#38e8ff', '#a06cff']
    },
    {
      id: 'cinematic-noc',
      num: '۳',
      title: 'سینمایی اتاق عملیات (NOC)',
      shortTitle: 'سینمایی NOC',
      badge: 'سینمایی · اتاق عملیات',
      desc: 'پس‌زمینه واقعی اتاق مانیتورینگ NOC، کنتراست آبی الکتریکی و طلایی با حس صحنه‌محور و عملیاتی.',
      defaultTheme: 'dark',
      thumb: '/academy-assets/themes/thumb-cinematic-noc.webp',
      swatches: ['#070b12', '#67a6ff', '#f5bd62']
    },
    {
      id: 'aurora-depth',
      num: '۴',
      title: 'نور، عمق، حرکت (Aurora)',
      shortTitle: 'نور و عمق',
      badge: 'تیره · عمق و گرادیان',
      desc: 'راهروی دیتاسنتر با نورپردازی فیروزه‌ای و کهربایی، کارت‌های شیشه‌ای عمیق و نوار پیشرفت ۵ایستگاهی.',
      defaultTheme: 'dark',
      thumb: '/academy-assets/themes/thumb-aurora-depth.webp',
      swatches: ['#050a18', '#22d3ee', '#8b5cf6']
    },
    {
      id: 'hardware-pro',
      num: '۵',
      title: 'از مشاهده تا مهارت (سخت‌افزار)',
      shortTitle: 'استودیو سخت‌افزار',
      badge: 'مهندسی · تمرکز و دقت',
      desc: 'نمای کلوزآپ سوئیچ و فیبر نوری، خطوط دقیق مهندسی، فیروزه‌ای یخی و کهربایی برای مطالعه طولانی.',
      defaultTheme: 'dark',
      thumb: '/academy-assets/themes/thumb-hardware-pro.webp',
      swatches: ['#050a12', '#63e2eb', '#ffd07b']
    },
    {
      id: 'noc-studio',
      num: '۶',
      title: 'استودیو NOC کلاسیک (سینمایی)',
      shortTitle: 'استودیو NOC',
      badge: 'سینمایی · فیروزه‌ای و کهربایی',
      desc: 'اتاق عملیات سینمایی با نوار ۴سلولی آمار فنی، کارت جلسه بعدی ۱۶قطعه‌ای و پنل وضعیت زنده موتور CLI.',
      defaultTheme: 'dark',
      thumb: '/academy-assets/themes/thumb-noc-studio.webp',
      swatches: ['#05070d', '#2dd4bf', '#f59e0b']
    },
    {
      id: 'quest-map',
      num: '۷',
      title: 'مسیر گیمیفای (FAM Quest)',
      shortTitle: 'مسیر گیمیفای',
      badge: 'گیمیفای · XP و رشته',
      desc: 'رشته پیوسته مطالعه، حلقه پیشرفت هفتگی، نقشه افقی ۷ایستگاهی مسیر و مأموریت‌های روزانه با امتیاز XP.',
      defaultTheme: 'dark',
      thumb: '/academy-assets/themes/thumb-quest-map.webp',
      swatches: ['#05070d', '#f59e0b', '#2dd4bf']
    },
    {
      id: 'deep-library',
      num: '۸',
      title: 'کتابخانه مطالعه عمیق (Library)',
      shortTitle: 'کتابخانه عمیق',
      badge: 'تحریریه‌ای · مطالعه کتابی',
      desc: 'کارت جلد کتاب سه‌بعدی، فهرست مجلدات با اعداد رومی و خط‌چین راهنما و صفحه درس کتابی با حاشیه‌نویسی.',
      defaultTheme: 'light',
      thumb: '/academy-assets/themes/thumb-deep-library.webp',
      swatches: ['#f6f2ea', '#0d9488', '#b45309']
    },
    {
      id: 'split-workbench',
      num: '۹',
      title: 'ایستگاه دوپنجره‌ای (Workbench)',
      shortTitle: 'ایستگاه دوپنجره‌ای',
      badge: 'عملی · متن + CLI هم‌زمان',
      desc: 'صف جلسه‌ها با پیش‌نمایش ترمینال و نمای واقعی دوپنجره‌ای داخل درس: متن درس کنار ترمینال زنده CLI و یادداشت.',
      defaultTheme: 'dark',
      thumb: '/academy-assets/themes/thumb-split-workbench.webp',
      swatches: ['#05070d', '#2dd4bf', '#38bdf8']
    },
    {
      id: 'coach-session',
      num: '۱۰',
      title: 'جلسه‌محور مربی (FAM Coach)',
      shortTitle: 'جلسه‌محور مربی',
      badge: 'مربی هوشمند · زمان‌بندی',
      desc: 'نوار حضور هفتگی، پیام مربی، برنامه سه‌بازه‌ای امروز با تایمر تمرکز و ریل ۴گامه راهنما در صفحه درس.',
      defaultTheme: 'dark',
      thumb: '/academy-assets/themes/thumb-coach-session.webp',
      swatches: ['#05070d', '#34d399', '#2dd4bf']
    }
  ];
  const validStyleIds = new Set(VISUAL_STYLES.map(s => s.id));
  const findStyle = id => VISUAL_STYLES.find(s => s.id === id) || VISUAL_STYLES[0];
  function readSavedStyle() {
    try {
      const s = localStorage.getItem(STYLE_STORAGE_KEY);
      return validStyleIds.has(s) ? s : null;
    } catch (_) { return null; }
  }
  function getActiveStyleId() {
    const cur = document.documentElement.dataset.style;
    if (validStyleIds.has(cur)) return cur;
    return readSavedStyle() || 'islands';
  }
  function syncStyleUi(styleId) {
    const meta = findStyle(styleId);
    styleTriggerLabel.textContent = `سبک: ${meta.shortTitle}`;
    styleNavPill.textContent = meta.num + ' / ۱۰';
  }
  function setVisualStyle(styleId, { applyDefaultTheme = true, persist = true } = {}) {
    if (!validStyleIds.has(styleId)) return;
    const meta = findStyle(styleId);
    document.documentElement.dataset.style = styleId;
    if (applyDefaultTheme && (meta.defaultTheme === 'light' || meta.defaultTheme === 'dark')) {
      document.documentElement.dataset.theme = meta.defaultTheme;
      try {
        localStorage.setItem('fam.academy.theme', meta.defaultTheme);
        localStorage.setItem('fam.ui.theme', meta.defaultTheme === 'light' ? 'light' : 'original');
      } catch (_) {}
      syncTheme();
    }
    if (persist) {
      try { localStorage.setItem(STYLE_STORAGE_KEY, styleId); } catch (_) {}
    }
    syncStyleUi(styleId);
    window.dispatchEvent(new CustomEvent('fam-style-changed', { detail: { style: styleId, meta } }));
  }

  function openStylePicker({ firstLaunch = false } = {}) {
    let dialog = $('fam-style-picker-dialog');
    const prevStyle = document.documentElement.dataset.style || readSavedStyle() || 'islands';
    const prevTheme = document.documentElement.dataset.theme || '';
    let selectedId = readSavedStyle() || prevStyle;
    let committed = false;

    if (!dialog) {
      dialog = document.createElement('dialog');
      dialog.id = 'fam-style-picker-dialog';
      dialog.className = 'fam-style-dialog';
      dialog.setAttribute('aria-labelledby', 'fam-style-dialog-title');
      document.body.append(dialog);
    }

    dialog.innerHTML = '';
    const wrap = el('div', 'fam-style-dialog-inner');
    const head = el('div', 'fam-style-dialog-head');
    const headText = el('div', 'fam-style-head-copy');
    const kicker = el('span', 'fam-style-kicker', firstLaunch ? 'خوش آمدید به FAM Academy' : 'شخصی‌سازی ظاهر آکادمی');
    const title = el('h2', '', 'سبک ظاهری دلخواهت را انتخاب کن');
    title.id = 'fam-style-dialog-title';
    const lead = el('p', '', 'پیش‌نمایش هر ۱۰ سبک طراحی (۵ سبک پایه + ۵ سبک سینمایی جدید) را ببین و هرکدام را می‌پسندی انتخاب کن؛ هر زمان بخواهی از دکمه «سبک نمایش» در نوار بالا قابل تغییر است.');
    headText.append(kicker, title, lead);

    const closeX = el('button', 'fam-style-close', '×');
    closeX.type = 'button';
    closeX.setAttribute('aria-label', 'بستن پنجره انتخاب سبک');
    head.append(headText, closeX);

    const grid = el('div', 'fam-style-grid');
    grid.setAttribute('role', 'radiogroup');
    grid.setAttribute('aria-label', 'فهرست ۱۰ سبک ظاهری');

    const closeDialog = () => {
      if (typeof dialog.close === 'function') {
        if (dialog.open) dialog.close();
      } else {
        dialog.removeAttribute('open');
        if (typeof dialog.onclose === 'function') dialog.onclose();
      }
    };

    const cardEls = new Map();
    const highlightSelected = (id) => {
      selectedId = id;
      for (const [cid, card] of cardEls) {
        const isSel = cid === id;
        card.classList.toggle('is-selected', isSel);
        card.setAttribute('aria-checked', String(isSel));
      }
      const meta = findStyle(id);
      confirmBtn.textContent = `ادامه با سبک «${meta.shortTitle}» ←`;
    };

    for (const s of VISUAL_STYLES) {
      const card = document.createElement('button');
      card.type = 'button';
      card.className = 'fam-style-card';
      card.dataset.styleOption = s.id;
      card.setAttribute('role', 'radio');
      card.setAttribute('aria-checked', String(s.id === selectedId));

      const thumbWrap = el('div', 'fam-style-thumb-wrap');
      const img = document.createElement('img');
      img.className = 'fam-style-thumb';
      img.src = s.thumb;
      img.alt = `پیش‌نمایش سبک ${s.title}`;
      img.loading = 'eager';
      const numBadge = el('span', 'fam-style-num', s.num);
      const activeBadge = el('span', 'fam-style-check', '✓ انتخاب‌شده');
      const typeTag = el('span', 'fam-style-tag', s.badge);
      thumbWrap.append(img, numBadge, activeBadge, typeTag);

      const body = el('div', 'fam-style-card-body');
      const row = el('div', 'fam-style-card-top');
      row.append(el('strong', '', s.title));
      const dots = el('span', 'fam-style-swatches');
      dots.setAttribute('aria-hidden', 'true');
      for (const hex of s.swatches) {
        const dot = el('i');
        dot.style.background = hex;
        dots.append(dot);
      }
      row.append(dots);
      body.append(row, el('p', '', s.desc));
      card.append(thumbWrap, body);

      card.addEventListener('click', () => {
        highlightSelected(s.id);
        setVisualStyle(s.id, { applyDefaultTheme: true, persist: false });
      });
      card.addEventListener('dblclick', () => {
        committed = true;
        setVisualStyle(s.id, { applyDefaultTheme: true, persist: true });
        closeDialog();
      });
      grid.append(card);
      cardEls.set(s.id, card);
    }

    const foot = el('div', 'fam-style-dialog-foot');
    const note = el('span', 'fam-style-foot-note', 'نکته: تمام ۱۲۷ درس، شبیه‌ساز CLI و آزمون‌ها در هر ۱۰ سبک به‌صورت کامل در دسترس هستند.');
    const footActions = el('div', 'fam-style-foot-actions');
    const confirmBtn = el('button', 'fam-style-confirm', 'تأیید و ورود ←');
    confirmBtn.type = 'button';
    confirmBtn.addEventListener('click', () => {
      committed = true;
      setVisualStyle(selectedId, { applyDefaultTheme: true, persist: true });
      closeDialog();
    });
    footActions.append(confirmBtn);
    foot.append(note, footActions);

    closeX.addEventListener('click', () => {
      if (firstLaunch && !committed) {
        committed = true;
        setVisualStyle(selectedId, { applyDefaultTheme: true, persist: true });
      }
      closeDialog();
    });

    dialog.onclose = () => {
      if (!committed && !firstLaunch) {
        if (validStyleIds.has(prevStyle)) document.documentElement.dataset.style = prevStyle;
        if (prevTheme) document.documentElement.dataset.theme = prevTheme;
        syncTheme();
        syncStyleUi(getActiveStyleId());
        window.dispatchEvent(new CustomEvent('fam-style-changed', { detail: { style: getActiveStyleId() } }));
      } else if (firstLaunch && !committed) {
        setVisualStyle(selectedId, { applyDefaultTheme: true, persist: true });
      }
    };
    dialog.onclick = (e) => {
      if (e.target === dialog && !firstLaunch) closeDialog();
    };

    wrap.append(head, grid, foot);
    dialog.append(wrap);
    highlightSelected(selectedId);

    if (typeof dialog.showModal === 'function') {
      if (!dialog.open) dialog.showModal();
    } else {
      dialog.setAttribute('open', 'open');
    }
  }

  styleTrigger.addEventListener('click', () => openStylePicker({ firstLaunch: false }));
  styleNavBtn.addEventListener('click', () => {
    if (shell.classList.contains('academy-menu-mobile-open')) {
      shell.classList.remove('academy-menu-mobile-open');
      syncMenu(false);
    }
    openStylePicker({ firstLaunch: false });
  });

  const initialSaved = readSavedStyle();
  if (initialSaved) {
    document.documentElement.dataset.style = initialSaved;
    syncStyleUi(initialSaved);
  } else {
    syncStyleUi('islands');
    // Auto-present visual style picker on first launch in real browsers (dialog.showModal supported)
    if (typeof HTMLDialogElement !== 'undefined' && typeof HTMLDialogElement.prototype?.showModal === 'function') {
      setTimeout(() => {
        if (!readSavedStyle() && !document.querySelector('dialog[open]')) {
          openStylePicker({ firstLaunch: true });
        }
      }, 120);
    }
  }

  /* ==================== STYLE-AWARE LESSON PAGE ENHANCERS (STYLES 6-10) ==================== */
  let coachTimerId = null;
  function clearLessonEnhancers() {
    if (coachTimerId) { clearInterval(coachTimerId); coachTimerId = null; }
    const unit = root.querySelector('.lesson-reference-unit');
    if (!unit) return;
    unit.querySelectorAll('.fam-style-enhancer').forEach(n => n.remove());
    const rail = unit.querySelector('.lesson-side-rail');
    if (rail) {
      rail.classList.remove('is-workbench-mode');
      rail.querySelectorAll('.lesson-rail-card').forEach(c => { c.hidden = false; });
    }
  }

  function enhanceLessonForStyle() {
    const unit = root.querySelector('.lesson-reference-unit');
    if (!unit) return;
    const styleId = getActiveStyleId();
    clearLessonEnhancers();

    const sections = [...unit.querySelectorAll('.le-stage-card')];
    const rail = unit.querySelector('.lesson-side-rail');
    const head = unit.querySelector('.lesson-unit-head');
    const readingBar = unit.querySelector('.lesson-reading-bar');
    const bp = window.__famLastBp || {};

    if (styleId === 'noc-studio' && head) {
      const banner = el('div', 'fam-style-enhancer fam-m1-lbanner');
      banner.innerHTML = `<img src="/academy-assets/themes/cinema-dc.webp" alt=""><div class="fam-cv-shade"></div><div class="fam-m1-lbanner-copy"><span class="fam-cv-badge teal">NOC STUDIO · ACTIVE LESSON</span><strong>${(bp.title || 'درس فعال آکادمی').replace(/[<>&]/g, '')}</strong><small>${sections.length.toLocaleString('fa-IR')} بخش آموزشی · شبیه‌ساز CLI و آزمون ۱۲سؤالی آماده اجرا</small></div>`;
      head.append(banner);
    }

    if (styleId === 'quest-map' && readingBar) {
      const strip = el('div', 'fam-style-enhancer fam-m2-lesson-dots');
      const totalDots = Math.min(16, Math.max(4, sections.length));
      strip.innerHTML = `<div class="fam-m2-dots-row" aria-label="پیشرفت گیمیفای بخش‌ها">${Array.from({ length: totalDots }, (_, i) => `<button type="button" class="fam-m2-dot ${i === 0 ? 'cur' : ''}" data-dot-idx="${i}" title="بخش ${(i + 1).toLocaleString('fa-IR')}"></button>`).join('')}</div><span class="fam-m2-xp-pill">⚡ +۲۰ XP تکمیل درس · +۲۵ XP آزمون</span>`;
      strip.addEventListener('click', (e) => {
        const dot = e.target.closest('[data-dot-idx]');
        if (!dot) return;
        const idx = Number(dot.dataset.dotIdx);
        strip.querySelectorAll('.fam-m2-dot').forEach((d, i) => {
          d.classList.toggle('done', i < idx);
          d.classList.toggle('cur', i === idx);
        });
        const targetSec = sections[idx];
        if (targetSec && typeof targetSec.scrollIntoView === 'function') targetSec.scrollIntoView({ behavior: 'smooth', block: 'start' });
      });
      readingBar.append(strip);
    }

    if (styleId === 'deep-library' && head) {
      const ornament = el('div', 'fam-style-enhancer fam-m3-ornament');
      ornament.setAttribute('aria-hidden', 'true');
      ornament.textContent = '❦';
      head.append(ornament);
    }

    if (styleId === 'split-workbench' && rail) {
      const railCards = [...rail.querySelectorAll('.lesson-rail-card')];
      const tocCard = railCards[0] || null;
      const notesCard = railCards[1] || null;
      rail.classList.add('is-workbench-mode');

      const tabBar = el('div', 'fam-style-enhancer fam-m4-btabs');
      tabBar.setAttribute('role', 'tablist');
      tabBar.innerHTML = `
        <button type="button" role="tab" class="on" data-m4-tab="cli">⌁ ترمینال CLI</button>
        <button type="button" role="tab" data-m4-tab="toc">◈ فهرست (${sections.length.toLocaleString('fa-IR')})</button>
        <button type="button" role="tab" data-m4-tab="notes">✎ یادداشت</button>`;

      const cliPane = el('section', 'fam-style-enhancer lesson-rail-card fam-m4-cli-pane');
      const cliMount = el('div', 'fam-m4-cli-mount');
      const syncLine = el('div', 'fam-m4-sync-line');
      syncLine.innerHTML = '<i class="dot"></i><span>ایستگاه کار دوپنجره‌ای فعال — اجرای فرمان‌ها در مأموریت روزانه ثبت می‌شود</span>';
      cliPane.append(cliMount, syncLine);

      rail.insertBefore(cliPane, rail.firstChild);
      rail.insertBefore(tabBar, rail.firstChild);

      if (window.FamAcademySimulator && typeof window.FamAcademySimulator.mount === 'function') {
        try {
          window.FamAcademySimulator.mount(cliMount, {
            lessonId: bp.lessonId || '',
            scenarioId: bp.lessonId || '',
            compact: true
          });
        } catch (_) {
          cliMount.innerHTML = '<p style="font-size:12px;color:var(--muted)">شبیه‌ساز CLI آماده است — از دکمه آزمایشگاه در نوار بالا استفاده کنید.</p>';
        }
      } else {
        cliMount.innerHTML = '<p style="font-size:12px;color:var(--muted)">شبیه‌ساز CLI در این نشست در دسترس نیست.</p>';
      }

      const switchTab = (tab) => {
        tabBar.querySelectorAll('[data-m4-tab]').forEach(b => b.classList.toggle('on', b.dataset.m4Tab === tab));
        cliPane.hidden = tab !== 'cli';
        if (tocCard) tocCard.hidden = tab !== 'toc';
        if (notesCard) notesCard.hidden = tab !== 'notes';
      };
      tabBar.addEventListener('click', (e) => {
        const b = e.target.closest('[data-m4-tab]');
        if (b) switchTab(b.dataset.m4Tab);
      });
      switchTab('cli');
    }

    if (styleId === 'coach-session' && rail) {
      const coachCard = el('section', 'fam-style-enhancer lesson-rail-card fam-m5-coach-rail');
      let remain = 20 * 60;
      let running = false;
      const fmt = s => `${String(Math.floor(s / 60)).padStart(2, '0')}:${String(s % 60).padStart(2, '0')}`;
      coachCard.innerHTML = `
        <div class="fam-m5-rail-head">
          <span>🧑‍🏫 گام‌های جلسه امروز</span>
          <button type="button" class="fam-m5-timer-btn" id="fam-m5-lesson-timer" title="شروع / توقف تایمر جلسه">⏱ ${fmt(remain)}</button>
        </div>
        <div class="fam-m5-steps">
          <button type="button" class="fam-m5-step done" data-m5-jump="0"><b>۱</b><span>گرم‌کردن و هدف درس</span></button>
          <button type="button" class="fam-m5-step cur" data-m5-jump="${Math.min(1, Math.max(0, sections.length - 1))}"><b>۲</b><span>مفهوم و سناریوی عملی</span></button>
          <button type="button" class="fam-m5-step" data-m5-jump="lab"><b>۳</b><span>تمرین در شبیه‌ساز CLI</span></button>
          <button type="button" class="fam-m5-step" data-m5-jump="quiz"><b>۴</b><span>سنجش و آزمون ۱۲سؤالی</span></button>
        </div>`;
      const timerBtn = coachCard.querySelector('#fam-m5-lesson-timer');
      if (timerBtn) {
        timerBtn.addEventListener('click', () => {
          running = !running;
          if (running) {
            coachTimerId = setInterval(() => {
              if (remain > 0) remain -= 1;
              else { clearInterval(coachTimerId); coachTimerId = null; running = false; }
              timerBtn.textContent = (running ? '⏸ ' : '⏱ ') + fmt(remain);
            }, 1000);
          } else if (coachTimerId) {
            clearInterval(coachTimerId);
            coachTimerId = null;
          }
          timerBtn.textContent = (running ? '⏸ ' : '⏱ ') + fmt(remain);
        });
      }
      coachCard.addEventListener('click', (e) => {
        const st = e.target.closest('[data-m5-jump]');
        if (!st) return;
        coachCard.querySelectorAll('.fam-m5-step').forEach(x => x.classList.remove('cur'));
        st.classList.add('cur');
        const target = st.dataset.m5Jump;
        let node = null;
        if (target === 'lab') node = unit.querySelector('[data-cli-host], #sec-lab, #sec-practice') || sections[Math.floor(sections.length * 0.6)];
        else if (target === 'quiz') node = unit.querySelector('[data-lesson-quiz], #sec-quiz') || sections[sections.length - 1];
        else node = sections[Number(target)] || sections[0];
        if (node && typeof node.scrollIntoView === 'function') node.scrollIntoView({ behavior: 'smooth', block: 'start' });
      });
      rail.insertBefore(coachCard, rail.firstChild);
    }
  }

  window.addEventListener('fam-lesson-opened', () => setTimeout(enhanceLessonForStyle, 30));
  window.addEventListener('fam-style-changed', () => setTimeout(enhanceLessonForStyle, 30));
  if (typeof MutationObserver === 'function') {
    let lastLessonMarker = null;
    const lessonObs = new MutationObserver(() => {
      const unit = root.querySelector('.lesson-reference-unit');
      if (unit && unit !== lastLessonMarker) {
        lastLessonMarker = unit;
        enhanceLessonForStyle();
      } else if (!unit) {
        lastLessonMarker = null;
        if (coachTimerId) { clearInterval(coachTimerId); coachTimerId = null; }
      }
    });
    lessonObs.observe(root, { childList: true });
  }

  window.FamAcademyStyles = {
    STYLES: VISUAL_STYLES,
    getStyle: readSavedStyle,
    getActiveStyle: getActiveStyleId,
    setStyle: setVisualStyle,
    openPicker: openStylePicker
  };
})();
