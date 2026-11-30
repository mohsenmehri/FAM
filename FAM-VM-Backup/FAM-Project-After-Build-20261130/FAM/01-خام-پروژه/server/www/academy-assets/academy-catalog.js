(() => {
  'use strict';
  const STORAGE_KEY = 'fam_academy_progress_v1';
  const MISSION_KEY = 'fam.academy.missions.v1';
  const esc = value => String(value ?? '').replace(/[&<>"']/g, ch => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[ch]));
  const normSearch = s => String(s || '').replace(/[\u200c\u0640]/g, '').replace(/ي/g, 'ی').replace(/ك/g, 'ک').replace(/[إأآ]/g, 'ا').replace(/ة/g, 'ه').toLowerCase().trim();
  const missionStorageKey = () => `${MISSION_KEY}.${window.FamAcademyBridge?.user?.username || 'guest'}`;

  function getCompletedSet() {
    const bridge = window.FamAcademyBridge;
    if (bridge) {
      const server = bridge.progress?.completed;
      return new Set(Array.isArray(server) ? server : []);
    }
    try {
      const raw = localStorage.getItem(STORAGE_KEY);
      const arr = raw ? JSON.parse(raw) : [];
      if (Array.isArray(arr)) return new Set(arr);
    } catch {}
    return new Set();
  }

  function lessonIcon() {
    const d = 'M12 4a3 3 0 1 0 0 6 3 3 0 0 0 0-6ZM5 16a3 3 0 1 0 0 6 3 3 0 0 0 0-6ZM19 16a3 3 0 1 0 0 6 3 3 0 0 0 0-6ZM10 9 7 16 M14 9l3 7 M8 19h8';
    return `<svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${d}"/></svg>`;
  }

  function liveTopologySvg() {
    const simTotal = Number(window.FamAcademySimulator?.commandCount || 0) + 10;
    return `
      <div class="hero-topo-wrap">
        <svg class="hero-topo-svg" viewBox="0 0 640 360" role="img" aria-label="نمودار نمادین ساختار مسیرهای یادگیری شبکه از لایه دسترسی تا هسته">
          <defs>
            <linearGradient id="famLinkG" x1="0" y1="0" x2="1" y2="0">
              <stop stop-color="#00d4ff"/><stop offset="1" stop-color="#3b82f6"/>
            </linearGradient>
            <linearGradient id="famNodeG" x1="0" y1="0" x2="0" y2="1">
              <stop stop-color="#132038"/><stop offset="1" stop-color="#0a1222"/>
            </linearGradient>
          </defs>
          <g fill="none" stroke="url(#famLinkG)" stroke-width="2.2" stroke-linecap="round" opacity="0.88">
            <path id="topoL1" d="M320 68 V130"/>
            <path id="topoL2" d="M292 178 C240 202 195 215 154 232"/>
            <path id="topoL3" d="M348 178 C400 202 445 215 486 232"/>
            <path id="topoL4" d="M132 280 C108 300 92 312 82 325"/>
            <path id="topoL5" d="M174 280 C216 300 264 312 300 325"/>
            <path id="topoL6" d="M466 280 C424 300 376 312 340 325"/>
            <path id="topoL7" d="M508 280 C532 300 548 312 558 325"/>
          </g>
          <g class="topo-packet-layer" aria-hidden="true">
            <circle r="4.5" fill="#7df9ff"><animateMotion dur="2.6s" repeatCount="indefinite"><mpath href="#topoL1"/></animateMotion></circle>
            <circle r="4.2" fill="#34d399"><animateMotion dur="3.2s" repeatCount="indefinite" begin="0.5s"><mpath href="#topoL2"/></animateMotion></circle>
            <circle r="4.2" fill="#fbbf24"><animateMotion dur="3.2s" repeatCount="indefinite" begin="1.4s"><mpath href="#topoL3"/></animateMotion></circle>
            <circle r="3.8" fill="#a78bfa"><animateMotion dur="2.9s" repeatCount="indefinite" begin="0.9s"><mpath href="#topoL5"/></animateMotion></circle>
            <circle r="3.8" fill="#38bdf8"><animateMotion dur="2.9s" repeatCount="indefinite" begin="1.9s"><mpath href="#topoL6"/></animateMotion></circle>
          </g>
          <!-- Core Router -->
          <g transform="translate(242,16)">
            <rect width="156" height="52" rx="12" fill="url(#famNodeG)" stroke="#00d4ff" stroke-width="1.6"/>
            <circle cx="18" cy="26" r="4.5" fill="#34d399"/>
            <text x="86" y="23" text-anchor="middle" fill="#e9f0fb" font-size="12" font-weight="800" font-family="ui-monospace,monospace">CORE-BGP-R1</text>
            <text x="86" y="40" text-anchor="middle" fill="#7dd3fc" font-size="10" font-family="ui-monospace,monospace">AS 65001 · MPLS/SR</text>
          </g>
          <!-- Distribution -->
          <g transform="translate(232,128)">
            <rect width="176" height="52" rx="12" fill="url(#famNodeG)" stroke="#3b82f6" stroke-width="1.6"/>
            <circle cx="18" cy="26" r="4.5" fill="#00d4ff"/>
            <text x="96" y="23" text-anchor="middle" fill="#e9f0fb" font-size="12" font-weight="800" font-family="ui-monospace,monospace">DIST-OSPF-SW0</text>
            <text x="96" y="40" text-anchor="middle" fill="#93c5fd" font-size="10" font-family="ui-monospace,monospace">Area 0 · VRF · HSRP</text>
          </g>
          <!-- Access Left -->
          <g transform="translate(68,230)">
            <rect width="168" height="50" rx="12" fill="url(#famNodeG)" stroke="#34d399" stroke-width="1.4"/>
            <text x="84" y="22" text-anchor="middle" fill="#e9f0fb" font-size="11.5" font-weight="800" font-family="ui-monospace,monospace">ACCESS-L2-SW1</text>
            <text x="84" y="38" text-anchor="middle" fill="#6ee7b7" font-size="10" font-family="ui-monospace,monospace">VLAN 10/20 · RSTP</text>
          </g>
          <!-- Access Right -->
          <g transform="translate(404,230)">
            <rect width="168" height="50" rx="12" fill="url(#famNodeG)" stroke="#a78bfa" stroke-width="1.4"/>
            <text x="84" y="22" text-anchor="middle" fill="#e9f0fb" font-size="11.5" font-weight="800" font-family="ui-monospace,monospace">NETOPS-AUTO-01</text>
            <text x="84" y="38" text-anchor="middle" fill="#c4b5fd" font-size="10" font-family="ui-monospace,monospace">Ansible · Terraform</text>
          </g>
          <!-- Endpoints -->
          <g fill="#0f172a" stroke="#475569" stroke-width="1.2" font-family="ui-monospace,monospace" font-size="10">
            <rect x="24" y="322" width="116" height="28" rx="8"/><text x="82" y="340" text-anchor="middle" fill="#cbd5e1">CCNA · Switching</text>
            <rect x="242" y="322" width="156" height="28" rx="8"/><text x="320" y="340" text-anchor="middle" fill="#cbd5e1">CCNP · Security/SD-WAN</text>
            <rect x="498" y="322" width="118" height="28" rx="8"/><text x="557" y="340" text-anchor="middle" fill="#cbd5e1">CCIE · CCDE</text>
          </g>
        </svg>
        <div class="hero-topo-caption">
          <span>توپولوژی نمادین مسیر یادگیری از مبانی تا معماری شبکه</span>
          <span class="ltr">CLI Sim · ${simTotal > 10 ? simTotal : 134} cmds</span>
        </div>
      </div>`;
  }

  function calcCourseProgress(course, completed) {
    const lessons = course.lessons || [], done = lessons.filter(l => completed.has(l.id)).length;
    return { done, total: lessons.length, pct: lessons.length ? Math.round(done / lessons.length * 100) : 0 };
  }
  function calcPathProgress(path, completed) {
    let done = 0, total = 0;
    (path.courses || []).forEach(course => { const p = calcCourseProgress(course, completed); done += p.done; total += p.total; });
    return { done, total, pct: total ? Math.round(done / total * 100) : 0 };
  }

  function localDateKey() {
    const d = new Date();
    return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
  }
  function loadMissionRecord() {
    const today = localDateKey();
    const bridge = window.FamAcademyBridge;
    const remote = bridge && !bridge.offline ? bridge.progress?.labs?.dailyMissions : null;
    if (remote && remote.day === today && remote.done && typeof remote.done === 'object') {
      const cliCmds = Array.isArray(remote.cliCmds) ? remote.cliCmds.filter(Boolean) : [];
      return { day: today, done: { ...remote.done }, cliCmds, cliCount: Math.max(cliCmds.length, Number(remote.cliCount) || 0) };
    }
    try {
      const raw = JSON.parse(localStorage.getItem(missionStorageKey()) || '{}');
      if (raw.day === today && raw.done && typeof raw.done === 'object') {
        const cliCmds = Array.isArray(raw.cliCmds) ? raw.cliCmds.filter(Boolean) : [];
        return { day: today, done: raw.done, cliCmds, cliCount: Math.max(cliCmds.length, Number(raw.cliCount) || 0) };
      }
    } catch (_) {}
    return { day: today, done: {}, cliCmds: [], cliCount: 0 };
  }
  let missionSyncTimer = null;
  function saveMissionRecord(record) {
    const cliCmds = Array.isArray(record.cliCmds) ? Array.from(new Set(record.cliCmds)).slice(0, 50) : [];
    const payload = {
      day: localDateKey(),
      done: record.done || {},
      cliCmds,
      cliCount: Math.max(cliCmds.length, Number(record.cliCount) || 0)
    };
    try { localStorage.setItem(missionStorageKey(), JSON.stringify(payload)); } catch (_) {}
    const bridge = window.FamAcademyBridge;
    if (bridge && !bridge.offline && !bridge.sharedProgressLocked && typeof bridge.saveProgress === 'function') {
      const cur = bridge.progress && typeof bridge.progress === 'object' ? bridge.progress : { completed: [], labs: {} };
      const next = {
        ...cur,
        completed: Array.isArray(cur.completed) ? cur.completed : [],
        labs: { ...(cur.labs && typeof cur.labs === 'object' ? cur.labs : {}), dailyMissions: payload }
      };
      bridge.progress = next;
      clearTimeout(missionSyncTimer);
      missionSyncTimer = setTimeout(() => {
        bridge.saveProgress(next).catch(() => {});
      }, 450);
    }
  }
  function loadDailyMissions() { return loadMissionRecord().done; }
  function saveDailyMissions(doneMap) {
    const rec = loadMissionRecord();
    rec.done = doneMap;
    saveMissionRecord(rec);
  }
  if (!window.__famMissionsWired && typeof window.addEventListener === 'function') {
    window.__famMissionsWired = true;
    window.addEventListener('fam-lesson-opened', () => {
      const rec = loadMissionRecord();
      rec.done['study-one'] = true;
      saveMissionRecord(rec);
    });
    window.addEventListener('fam-cli-executed', e => {
      const det = e && e.detail ? e.detail : {};
      const cmdKey = String(det.cmd || '').trim().toLowerCase().replace(/\s+/g, ' ');
      if (!cmdKey || det.isHelp || /^(help|\?|clear|cls)$/.test(cmdKey)) return;
      const rec = loadMissionRecord();
      if (!rec.cliCmds.includes(cmdKey)) {
        rec.cliCmds.push(cmdKey);
        rec.cliCount = rec.cliCmds.length;
      }
      if (rec.cliCmds.length >= 3) rec.done['cli-practice'] = true;
      saveMissionRecord(rec);
    });
    window.addEventListener('fam-quiz-graded', e => {
      const det = e && e.detail ? e.detail : {};
      if (Number(det.answered || 0) <= 0) return;
      const rec = loadMissionRecord();
      rec.done['quiz-check'] = true;
      saveMissionRecord(rec);
    });
  }

  let lastDashCtx = null;
  const VALID_STYLE_IDS = [
    'islands', 'neon-lab', 'cinematic-noc', 'aurora-depth', 'hardware-pro',
    'noc-studio', 'quest-map', 'deep-library', 'split-workbench', 'coach-session'
  ];
  function getActiveStyleId() {
    const ds = document.documentElement.dataset.style;
    if (VALID_STYLE_IDS.includes(ds)) return ds;
    try {
      const saved = localStorage.getItem('fam.academy.style.v1');
      if (VALID_STYLE_IDS.includes(saved)) return saved;
    } catch (_) {}
    return 'islands';
  }

  function buildIslandGroups(paths, completed) {
    const c5 = paths.find(p => p.id === 'fam-c5') || paths[0];
    const auto = paths.find(p => p.id === 'fam-automation') || paths[1];
    const c5Courses = c5?.courses || [];
    const byId = id => c5Courses.find(c => c.id === id);
    const collect = list => list.filter(Boolean).flatMap(c => c.lessons || []);
    const makeGroup = (id, title, sub, img, badgeCls, pos, iw, lessons, pathId) => {
      const done = lessons.filter(l => completed.has(l.id)).length;
      const total = lessons.length;
      const pct = total ? Math.round((done * 100) / total) : 0;
      return { id, title, sub, img, badgeCls, pos, iw, lessons, done, total, pct, pathId };
    };
    return [
      makeGroup('foundations', 'مبانی شبکه', 'Stage Zero · شروع از صفر', '/academy-assets/themes/island-foundations.webp', 'badge-done', 'left:82%;top:71%;', 142, collect([byId('c5-stage-zero')]), c5?.id || 'fam-c5'),
      makeGroup('routing', 'CCNA و مسیریابی', 'مسیریابی پویا، OSPF و IP', '/academy-assets/themes/island-routing.webp', 'badge-pct', 'left:63%;top:31%;', 162, collect([byId('c5-ccna-v11-d1')]), c5?.id || 'fam-c5'),
      makeGroup('switching', 'مهندسی پیشرفته', 'سوئیچینگ، BGP و MPLS', '/academy-assets/themes/island-switching.webp', 'badge-mint', 'left:36%;top:39%;', 150, collect([byId('c5-advanced-eng')]), c5?.id || 'fam-c5'),
      makeGroup('services', 'CCNP و تخصص‌ها', 'امنیت، دیتاسنتر و SD-WAN', '/academy-assets/themes/island-services.webp', 'badge-lock', 'left:54%;top:74%;', 132, collect([byId('c5-ccnp-enterprise'), byId('c5-specialties')]), c5?.id || 'fam-c5'),
      makeGroup('automation', 'اتوماسیون و پایتون', 'NetDevOps، API و Ansible', '/academy-assets/themes/island-automation.webp', 'badge-coral', 'left:22%;top:73%;', 146, auto ? collect(auto.courses || []) : [], auto?.id || 'fam-automation'),
      makeGroup('expert', 'قله CCIE و CCDE', 'طراحی معماری کلان شبکه', '/academy-assets/themes/island-expert.webp', 'badge-pct', 'left:14%;top:22%;', 102, collect([byId('c5-ccie-expert'), byId('c5-ccde-design')]), c5?.id || 'fam-c5')
    ];
  }

  function renderStyleHeroHtml(ctx) {
    const { styleId, user, chosen, level, all, next, doneAll, pctTarget, profile, paths, completed } = ctx;
    const simTotal = Number(window.FamAcademySimulator?.commandCount || 0) + 10;
    const simLabel = (simTotal > 10 ? simTotal : 134).toLocaleString('fa-IR');
    const greetPillText = user && !window.FamAcademyBridge?.offline
      ? `خوش آمدی، ${esc(user)} · مسیر مهندسی آماده اجراست`
      : 'FAM Academy · مسیر مهندسی آماده اجراست';
    const sloganSub = `دو مسیر ساختارمند Curriculum 5.0 و اتوماسیون شبکه با ${all.length.toLocaleString('fa-IR')} درس عملی، ${simLabel} فرمان شبیه‌ساز CLI، پیگیری دقیق پیشرفت و آزمون ۱۲سؤالی.`;

    if (styleId === 'islands') {
      const groups = buildIslandGroups(paths, completed);
      const activeGroup = groups.find(g => g.done > 0 && g.done < g.total) || groups[1] || groups[0];
      return `
        <section class="fam-islands-hero" data-style-hero="islands">
          <div class="fam-islands-map-card">
            <div class="fam-islands-top">
              <div>
                <span class="fam-islands-eyebrow">${greetPillText} · روی هر جزیره کلیک کن</span>
                <h1>از صفر تا <em>CCIE</em> و <u>NetDevOps</u>؛ مسیر حرفه‌ای تو از همین‌جاست.</h1>
                <p>${sloganSub}</p>
              </div>
              <div class="fam-islands-chips">
                <span class="fam-island-stat-pill"><b>${doneAll.toLocaleString('fa-IR')}</b> از ${all.length.toLocaleString('fa-IR')} درس</span>
                <button class="fam-style-mini-btn" data-open-style-picker type="button">تغییر سبک (۱۰ طرح)</button>
              </div>
            </div>

            <div class="fam-island-stage">
              <svg class="fam-roads-svg hero-topo-svg" viewBox="0 0 820 460" preserveAspectRatio="none" role="img" aria-label="نقشه مسیرهای جزیره‌ای آکادمی شبکه">
                <defs>
                  <filter id="famSoftGlow" x="-20%" y="-20%" width="140%" height="140%"><feGaussianBlur stdDeviation="4" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter>
                  <linearGradient id="famRoadBlue" x1="0" y1="1" x2="1" y2="0"><stop offset="0%" stop-color="#3570ff"/><stop offset="100%" stop-color="#48b8ff"/></linearGradient>
                  <linearGradient id="famRoadMint" x1="0" y1="0" x2="1" y2="0"><stop offset="0%" stop-color="#48b8ff"/><stop offset="100%" stop-color="#22d3a8"/></linearGradient>
                  <linearGradient id="famRoadAmber" x1="1" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="#22d3a8"/><stop offset="50%" stop-color="#ffb155"/><stop offset="100%" stop-color="#ff934f"/></linearGradient>
                  <linearGradient id="famRoadCoral" x1="0" y1="0" x2="1" y2="0"><stop offset="0%" stop-color="#ff934f"/><stop offset="100%" stop-color="#ff6b6b"/></linearGradient>
                </defs>
                <path class="fam-road-glow" d="M 670 335 C 660 215, 610 160, 520 155" stroke="url(#famRoadBlue)" stroke-width="17" opacity=".88"/>
                <path class="fam-road-dash" d="M 670 335 C 660 215, 610 160, 520 155"/>
                <path class="fam-road-glow" d="M 505 155 C 425 140, 360 155, 290 190" stroke="url(#famRoadMint)" stroke-width="17" opacity=".86"/>
                <path class="fam-road-dash" d="M 505 155 C 425 140, 360 155, 290 190"/>
                <path class="fam-road-glow" d="M 290 215 C 310 295, 425 270, 445 345" stroke="url(#famRoadAmber)" stroke-width="17" opacity=".82"/>
                <path class="fam-road-dash" d="M 290 215 C 310 295, 425 270, 445 345"/>
                <path class="fam-road-glow" d="M 425 365 C 340 340, 265 365, 195 355" stroke="url(#famRoadCoral)" stroke-width="17" opacity=".82"/>
                <path class="fam-road-dash" d="M 425 365 C 340 340, 265 365, 195 355"/>
                <path d="M 235 165 C 185 155, 160 135, 128 112" fill="none" stroke="#99a8cf" stroke-width="3" stroke-dasharray="6 8" stroke-linecap="round"/>
                <circle r="5.5" fill="#fff" filter="url(#famSoftGlow)"><animateMotion dur="4.2s" repeatCount="indefinite" path="M 670 335 C 660 215, 610 160, 520 155"/></circle>
                <circle r="5" fill="#d4fff2" filter="url(#famSoftGlow)"><animateMotion dur="4.8s" repeatCount="indefinite" path="M 505 155 C 425 140, 360 155, 290 190"/></circle>
              </svg>
              ${groups.map((g, idx) => `
                <button class="fam-island-node ${g.id === activeGroup.id ? 'is-selected' : ''}" type="button" data-island-group="${esc(g.id)}" style="${g.pos}--iw:${g.iw}px;--delay:${(idx * 0.65).toFixed(2)}s;">
                  <span class="fam-island-caption">
                    <strong>${esc(g.title)}</strong>
                    <span>${g.pct === 100 ? 'تکمیل‌شده ✓' : `${g.done.toLocaleString('fa-IR')} از ${g.total.toLocaleString('fa-IR')} درس`}</span>
                  </span>
                  <img class="fam-island-img" src="${esc(g.img)}" alt="${esc(g.title)}">
                  <span class="fam-island-badge ${esc(g.badgeCls)}">${g.pct === 100 ? '✓' : `${g.pct.toLocaleString('fa-IR')}٪`}</span>
                </button>`).join('')}
            </div>

            <div class="fam-islands-foot">
              <span><strong>مسیر فعال:</strong> ${esc(chosen?.title || 'Curriculum 5.0')} · ${simLabel} فرمان شبیه‌ساز CLI</span>
              <div class="fam-islands-foot-btns">
                <button class="btn" id="fa-open-lab" type="button">آزمایشگاه CLI</button>
                <button class="journey-text-btn" data-journey-action="profile" type="button">تنظیم هدف و برنامه</button>
              </div>
            </div>
          </div>

          <aside class="fam-active-module-card" id="fam-active-module-card">
            <div class="fam-am-hero">
              <div>
                <span class="fam-am-tag" id="fam-am-tag">ماژول انتخاب‌شده</span>
                <h2 id="fam-am-title">${esc(activeGroup.title)}</h2>
                <p id="fam-am-sub">${esc(activeGroup.sub)}</p>
              </div>
              <div class="fam-am-3d-stage">
                <svg class="fam-am-orbit" viewBox="0 0 300 170" aria-hidden="true">
                  <defs><linearGradient id="famOrbG" x1="0" y1="0" x2="1" y2="1"><stop offset="0%" stop-color="#35e8b5"/><stop offset="50%" stop-color="#4f63ff"/><stop offset="100%" stop-color="#ff8570"/></linearGradient></defs>
                  <ellipse cx="150" cy="92" rx="112" ry="42" fill="none" stroke="url(#famOrbG)" stroke-width="2.5" stroke-dasharray="170 60" opacity=".82">
                    <animateTransform attributeName="transform" type="rotate" from="0 150 92" to="360 150 92" dur="18s" repeatCount="indefinite"/>
                  </ellipse>
                  <ellipse cx="150" cy="92" rx="90" ry="48" fill="none" stroke="#fff" stroke-width="1.4" stroke-dasharray="5 8" opacity=".7"/>
                </svg>
                <img class="fam-am-img" id="fam-am-img" src="/academy-assets/themes/hero-router-light.webp" alt="روتر سه‌بعدی">
              </div>
            </div>
            <div class="fam-am-body">
              <div>
                <div class="fam-am-prog-row"><span>پیشرفت این جزیره</span><span id="fam-am-prog-txt">${activeGroup.done.toLocaleString('fa-IR')} از ${activeGroup.total.toLocaleString('fa-IR')} درس</span></div>
                <div class="fam-am-prog-track"><span id="fam-am-prog-fill" style="width:${activeGroup.pct}%"></span></div>
              </div>
              <div class="fam-am-lessons" id="fam-am-lessons"></div>
              ${next ? '<button class="journey-primary fam-am-cta" id="fa-continue" type="button">ادامه یادگیری ←</button>' : '<button class="journey-primary fam-am-cta" data-journey-path="' + esc(chosen?.id || '') + '" type="button">مشاهده همه درس‌ها ←</button>'}
            </div>
          </aside>
        </section>`;
    }

    if (styleId === 'neon-lab') {
      return `
        <section class="fam-neon-hero" data-style-hero="neon-lab">
          <div class="fam-neon-stage">
            <div class="fam-neon-top">
              <div>
                <span class="fam-neon-kicker">${greetPillText} · INTERACTIVE VISUAL LAB</span>
                <h1>از صفر تا <em>CCIE</em> و <u>NetDevOps</u>؛ مسیر حرفه‌ای تو از همین‌جاست.</h1>
                <p>اسلایدر MTU زیر را جابه‌جا کن و تغییر لحظه‌ای لینک فیبر و وضعیت همسایگی OSPF را ببین — ${sloganSub}</p>
              </div>
              <span class="fam-neon-status err" id="fam-neon-status">تداخل MTU · R1↔R2: EXSTART</span>
            </div>

            <div class="fam-neon-canvas">
              <svg class="fam-neon-svg hero-topo-svg" viewBox="0 0 800 340" role="img" aria-label="حلقه روترهای سه‌بعدی با فیبر نوری زنده">
                <defs><filter id="famNeonGlow" x="-30%" y="-30%" width="160%" height="160%"><feGaussianBlur stdDeviation="5.5" result="blur"/><feMerge><feMergeNode in="blur"/><feMergeNode in="blur"/><feMergeNode in="SourceGraphic"/></feMerge></filter></defs>
                <ellipse cx="400" cy="180" rx="228" ry="108" fill="none" stroke="rgba(120,160,255,.15)" stroke-width="1.4" stroke-dasharray="4 8"/>
                <path d="M 385 72 C 235 84, 172 152, 214 242" fill="none" stroke="#38e8ff" stroke-width="5.2" stroke-linecap="round" filter="url(#famNeonGlow)"/>
                <path d="M 228 250 C 330 302, 470 302, 572 250" fill="none" stroke="#34f5a8" stroke-width="5.2" stroke-linecap="round" filter="url(#famNeonGlow)"/>
                <path id="fam-neon-arc" d="M 415 72 C 565 84, 628 152, 586 242" fill="none" stroke="#ff6e54" stroke-width="6" stroke-linecap="round" filter="url(#famNeonGlow)"/>
                <circle r="4.5" fill="#fff" filter="url(#famNeonGlow)"><animateMotion dur="3.4s" repeatCount="indefinite" path="M 385 72 C 235 84, 172 152, 214 242"/></circle>
                <circle r="4.5" fill="#d4fff0" filter="url(#famNeonGlow)"><animateMotion dur="3.8s" repeatCount="indefinite" path="M 228 250 C 330 302, 470 302, 572 250"/></circle>
                <circle r="5" fill="#ffd4cc" filter="url(#famNeonGlow)"><animateMotion dur="2.6s" repeatCount="indefinite" path="M 415 72 C 565 84, 628 152, 586 242"/></circle>
              </svg>
              <div class="fam-neon-router" style="left:50%;top:22%;"><img src="/academy-assets/themes/hero-router-dark.webp" alt="R1"><span class="fam-nr-lbl">R1</span></div>
              <div class="fam-neon-router" style="left:25%;top:72%;"><img src="/academy-assets/themes/hero-router-dark.webp" alt="R3"><span class="fam-nr-lbl">R3</span></div>
              <div class="fam-neon-router is-focus" style="left:75%;top:72%;"><img src="/academy-assets/themes/hero-router-dark.webp" alt="R2"><span class="fam-nr-lbl">R2</span></div>
              <span class="fam-neon-cap cyan" style="left:24%;top:38%;">MTU 1500</span>
              <span class="fam-neon-cap mint" style="left:50%;top:86%;">FULL ✓</span>
              <span class="fam-neon-cap coral" id="fam-neon-cap" style="left:76%;top:38%;">MTU 1400 ✕</span>
              <span class="fam-neon-cap hello" style="left:50%;top:53%;">HELLO · 224.0.0.5</span>
            </div>

            <div class="fam-neon-controls">
              <div class="fam-neon-slider-row">
                <span class="ltr">R1 MTU: 1500</span>
                <input type="range" id="fam-neon-mtu" min="1300" max="1500" step="10" value="1400" aria-label="تنظیم زنده MTU روتر R2">
                <span class="ltr" id="fam-neon-mtu-val">R2 MTU: 1400</span>
              </div>
              <div class="hero-cta-row">
                ${next ? '<button class="journey-primary" id="fa-continue" type="button">ادامه یادگیری ←</button>' : ''}
                <button class="btn" id="fa-open-lab" type="button">ورود به شبیه‌ساز کامل CLI (${simLabel} فرمان)</button>
                <button class="journey-text-btn" data-open-style-picker type="button">تغییر سبک ظاهری</button>
              </div>
            </div>
          </div>
        </section>`;
    }

    if (styleId === 'cinematic-noc') {
      const c5 = paths.find(p => p.id === 'fam-c5') || paths[0];
      const auto = paths.find(p => p.id === 'fam-automation') || paths[1];
      const c5Lessons = (c5?.courses || []).flatMap(c => c.lessons || []);
      const autoLessons = (auto?.courses || []).flatMap(c => c.lessons || []);
      const c5Done = c5Lessons.filter(l => completed.has(l.id)).length;
      const autoDone = autoLessons.filter(l => completed.has(l.id)).length;
      const c5Pct = c5Lessons.length ? Math.round((c5Done * 100) / c5Lessons.length) : 0;
      const autoPct = autoLessons.length ? Math.round((autoDone * 100) / autoLessons.length) : 0;
      const groups = buildIslandGroups(paths, completed).slice(0, 5);
      const firstNowIdx = Math.max(0, groups.findIndex(g => g.pct < 100));
      const tickerItems = ['OSPF AREA 0', 'BGP EVPN', 'VLAN 802.1Q', 'STP / RSTP', 'MPLS L3VPN', 'VXLAN', 'IPSEC', 'NETCONF / YANG', 'TERRAFORM', 'ANSIBLE', 'CCNA v11', 'CCNP', 'CCIE', 'CCDE'];
      return `
        <section class="fam-c3-wrap" data-style-hero="cinematic-noc">
          <div class="fam-c3-hero">
            <img class="fam-c3-hero-img" src="/academy-assets/themes/hero-noc.webp" alt="">
            <div class="fam-c3-hero-shade"></div>
            <div class="fam-c3-orb o1" aria-hidden="true"></div>
            <div class="fam-c3-orb o2" aria-hidden="true"></div>
            <div class="fam-c3-topbar">
              <span class="fam-greet-pill"><i></i> ${greetPillText}</span>
              <span class="fam-tel-pill ltr">OSPF FULL · ${simLabel} CLI CMDS · ${all.length} LESSONS</span>
            </div>
            <div class="fam-c3-hero-content">
              <span class="fam-c3-kicker">FAM ACADEMY · LIVE COMMAND CENTER · ${esc(chosen?.code || 'Curriculum 5.0')}</span>
              <h1>از صفر تا <em>CCIE</em> و <u>NetDevOps</u>؛ <br><span class="fam-c3-grad-text">مسیر حرفه‌ای تو از همین‌جاست.</span></h1>
              <p>${sloganSub}</p>
              <div class="fam-c3-cta">
                ${next ? '<button class="fam-c3-btn primary" id="fa-continue" type="button">▶ ادامه مأموریت آموزشی</button>' : ''}
                <button class="fam-c3-btn" id="fa-open-lab" type="button">ورود به اتاق عملیات CLI</button>
                <button class="fam-c3-btn ghost" data-journey-action="profile" type="button">تنظیم هدف و برنامه</button>
                <button class="fam-c3-btn ghost" data-open-style-picker type="button">تغییر سبک (۱۰ طرح)</button>
              </div>
            </div>
            <div class="fam-c3-stats">
              <div class="fam-c3-hstat"><b>${all.length.toLocaleString('fa-IR')}</b><span>درس فعال در ۲ مسیر</span></div>
              <div class="fam-c3-hstat"><b>${doneAll.toLocaleString('fa-IR')}</b><span>درس تکمیل‌شده شما</span></div>
              <div class="fam-c3-hstat"><b>${simLabel}</b><span>فرمان زنده شبیه‌ساز CLI</span></div>
              <div class="fam-c3-hstat"><b>${pctTarget.toLocaleString('fa-IR')}٪</b><span>پیشرفت فعلی · ${esc(level)}</span></div>
            </div>
          </div>

          <div class="fam-c3-ticker" aria-hidden="true">
            <div class="fam-c3-ticker-track">
              ${[...tickerItems, ...tickerItems].map(t => `<span><b>◆</b> ${t}</span>`).join('')}
            </div>
          </div>

          <div class="fam-c3-posters">
            <article class="fam-c3-poster" data-journey-path="${esc(c5?.id || 'fam-c5')}">
              <img src="/academy-assets/themes/poster-curriculum.webp" alt="">
              <div class="fam-c3-poster-shade"></div>
              <div class="fam-c3-poster-top">
                <span class="fam-c3-pbadge">مسیر جامع · ${c5Lessons.length.toLocaleString('fa-IR')} درس عملی</span>
                <span class="fam-c3-pcode">CURRICULUM 5.0</span>
              </div>
              <div class="fam-c3-poster-body">
                <span class="fam-c3-peyebrow">از کابل و پکت تا طراحی کلان</span>
                <h3>معمار شبکه شو</h3>
                <p>سفر کامل مهندسی از مبانی صفر و CCNA v11 تا CCNP Enterprise، امنیت، دیتاسنتر و قله CCIE/CCDE.</p>
                <div class="fam-c3-pchips"><span>CCNA v11</span><span>OSPF &amp; BGP</span><span>CCNP</span><span>CCIE / CCDE</span></div>
                <div class="fam-c3-pbar"><i style="width:${c5Pct}%"></i></div>
                <div class="fam-c3-pfoot">
                  <span>${c5Done.toLocaleString('fa-IR')} از ${c5Lessons.length.toLocaleString('fa-IR')} تکمیل (${c5Pct.toLocaleString('fa-IR')}٪)</span>
                  <button class="fam-c3-btn primary sm" type="button" data-journey-path="${esc(c5?.id || 'fam-c5')}">شروع مسیر ←</button>
                </div>
              </div>
            </article>
            <article class="fam-c3-poster is-gold" data-journey-path="${esc(auto?.id || 'fam-automation')}">
              <img src="/academy-assets/themes/poster-netdevops.webp" alt="">
              <div class="fam-c3-poster-shade"></div>
              <div class="fam-c3-poster-top">
                <span class="fam-c3-pbadge warn">مسیر NetDevOps · ${autoLessons.length.toLocaleString('fa-IR')} درس</span>
                <span class="fam-c3-pcode">AUTOMATION LAB</span>
              </div>
              <div class="fam-c3-poster-body">
                <span class="fam-c3-peyebrow">آینده مهندسی شبکه با کد</span>
                <h3>شبکه را با کد بساز</h3>
                <p>خودکارسازی واقعی تجهیزات و زیرساخت با لینوکس، Python، Nornir، REST API، Ansible، Terraform و AIOps.</p>
                <div class="fam-c3-pchips"><span>Python</span><span>REST / YANG</span><span>Ansible</span><span>Terraform</span></div>
                <div class="fam-c3-pbar"><i style="width:${autoPct}%"></i></div>
                <div class="fam-c3-pfoot">
                  <span>${autoDone.toLocaleString('fa-IR')} از ${autoLessons.length.toLocaleString('fa-IR')} تکمیل (${autoPct.toLocaleString('fa-IR')}٪)</span>
                  <button class="fam-c3-btn amber sm" type="button" data-journey-path="${esc(auto?.id || 'fam-automation')}">ورود به اتوماسیون ←</button>
                </div>
              </div>
            </article>
          </div>

          <div class="fam-c3-stage">
            <div class="fam-c3-stage-head">
              <span class="fam-c3-eyebrow"><i></i> LIVE NOC STAGE · TELEMETRY &amp; PATHS</span>
              <h2>صحنه زنده شبکه: <span>پکت، مسیر و تسلط</span></h2>
              <p>توپولوژی زنده را ببین، ایستگاه فعلی خودت را روی خط زمان دنبال کن و مستقیم به درس بعدی بپر.</p>
            </div>
            <div class="fam-c3-topo-live">
              <div class="fam-c3-topo-head">
                <span><i class="fam-c3-live-dot"></i> توپولوژی عملیاتی زنده — هسته شبکه آموزشی FAM</span>
                <small class="ltr">OSPF AREA 0 · BGP AS65001 · FULL</small>
              </div>
              ${liveTopologySvg()}
              <div class="fam-c3-sparkline" aria-hidden="true">
                <span class="ltr">THROUGHPUT · 9.4 Gbps</span>
                <svg viewBox="0 0 360 36" preserveAspectRatio="none">
                  <defs><linearGradient id="c3SparkFill" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="#22d3ee" stop-opacity=".35"/><stop offset="100%" stop-color="#22d3ee" stop-opacity="0"/></linearGradient></defs>
                  <polygon fill="url(#c3SparkFill)" points="0,36 0,24 36,20 72,26 108,14 144,18 180,10 216,15 252,8 288,12 324,6 360,9 360,36"/>
                  <polyline points="0,24 36,20 72,26 108,14 144,18 180,10 216,15 252,8 288,12 324,6 360,9"/>
                  <circle cx="360" cy="9" r="3.5" class="fam-c3-spark-now"/>
                </svg>
                <span class="ltr">0.4ms RTT</span>
              </div>
              <div class="fam-c3-topo-stats">
                <div class="fam-c3-tstat"><b>${doneAll.toLocaleString('fa-IR')} / ${all.length.toLocaleString('fa-IR')}</b><span>درس‌های تکمیل‌شده</span></div>
                <div class="fam-c3-tstat"><b>${simLabel}</b><span>فرمان فعال CLI</span></div>
                <div class="fam-c3-tstat"><b>۹۹.۹۸٪</b><span>پایداری سناریوی شبیه‌ساز</span></div>
              </div>
            </div>

            <div class="fam-c3-strip">
              <div class="fam-c3-strip-card">
                <b>خط زمان سینمایی مسیر مهندسی (۵ ایستگاه)</b>
                <div class="fam-c3-timeline">
                  ${groups.map((g, idx) => {
                    const cls = g.pct === 100 ? 'done' : (idx === firstNowIdx ? 'now' : '');
                    const firstL = g.lessons.find(l => !completed.has(l.id) && l.blueprint) || g.lessons[0];
                    return `<button class="fam-c3-tl-step ${cls}" type="button" ${firstL?.blueprint ? `data-style-open-lesson="${esc(firstL.blueprint)}"` : ''}>
                      <span class="fam-c3-tl-dot"></span>
                      <strong>${esc(g.title)}</strong>
                      <small>${g.pct.toLocaleString('fa-IR')}٪</small>
                    </button>`;
                  }).join('')}
                </div>
              </div>
              <div class="fam-c3-strip-card fam-c3-ring-card">
                <div class="fam-c3-ring" style="--p:${pctTarget}"><span>${pctTarget.toLocaleString('fa-IR')}٪</span></div>
                <div>
                  <b>صحنه بعدی آماده اجراست</b>
                  <p>${esc(next?.title || 'تمام درس‌های مسیر فعلی تکمیل شده‌اند!')}</p>
                  <button class="fam-c3-btn primary sm" type="button" ${next?.blueprint ? `data-style-open-lesson="${esc(next.blueprint)}"` : `data-journey-path="${esc(chosen?.id || 'fam-c5')}"`}>شروع صحنه بعدی ←</button>
                </div>
              </div>
            </div>
          </div>
        </section>`;
    }

    if (styleId === 'aurora-depth') {
      const c5 = paths.find(p => p.id === 'fam-c5') || paths[0];
      const auto = paths.find(p => p.id === 'fam-automation') || paths[1];
      const c5Lessons = (c5?.courses || []).flatMap(c => c.lessons || []);
      const autoLessons = (auto?.courses || []).flatMap(c => c.lessons || []);
      const c5Done = c5Lessons.filter(l => completed.has(l.id)).length;
      const autoDone = autoLessons.filter(l => completed.has(l.id)).length;
      const c5Pct = c5Lessons.length ? Math.round((c5Done * 100) / c5Lessons.length) : 0;
      const autoPct = autoLessons.length ? Math.round((autoDone * 100) / autoLessons.length) : 0;
      const groups = buildIslandGroups(paths, completed).slice(0, 5);
      const firstNowIdx = Math.max(0, groups.findIndex(g => g.pct < 100));
      const quizCount = Object.keys(window.FamAcademyBridge?.progress?.labs?.quizAttempts || {}).length;
      const tickerItems = ['CCNA 200-301', 'OSPF AREA 0', 'VLAN & TRUNK', 'BGP EVPN', 'SD-WAN', 'NETCONF', 'PYTHON NETDEVOPS', 'TERRAFORM', 'CCNP ENCOR', 'CCIE LAB'];
      return `
        <section class="fam-a4-wrap" data-style-hero="aurora-depth">
          <div class="fam-a4-hero fam-a4-hero-prism">
            <img class="fam-a4-bg-full" src="/academy-assets/themes/hero-aurora.webp" alt="">
            <div class="fam-a4-veil"></div>
            <div class="fam-a4-text">
              <div class="fam-a4-kicker"><i></i> ${greetPillText}</div>
              <h1>از صفر تا <em>CCIE</em> و <u>NetDevOps</u>؛ <br><span>مسیر حرفه‌ای تو از همین‌جاست.</span></h1>
              <p>${sloganSub}</p>
              <div class="fam-a4-actions">
                ${next ? '<button class="fam-a4-btn primary" id="fa-continue" type="button">▶ ادامه مسیر یادگیری</button>' : ''}
                <button class="fam-a4-btn ghost" id="fa-open-lab" type="button">◧ آزمایشگاه زنده CLI</button>
                <button class="fam-a4-btn ghost" data-open-style-picker type="button">تغییر سبک (۱۰ طرح)</button>
              </div>
              <div class="fam-a4-trust">
                <div class="fam-a4-avatars" aria-hidden="true"><i>FA</i><i>CC</i><i>NP</i><i>IE</i></div>
                <span>${all.length.toLocaleString('fa-IR')} درس استاندارد • ${simLabel} فرمان CLI • آزمون ۱۲سؤالی</span>
              </div>
              <div class="fam-a4-badges">
                <span>Curriculum 5.0</span><span>NetDevOps</span><span>آفلاین + آنلاین</span><span>${esc(level)}</span>
              </div>
            </div>

            <div class="fam-a4-visual">
              <div class="fam-a4-cards">
                <div class="fam-a4-glass">
                  <div class="fam-a4-gtop"><span>▶ درس فعال بعدی</span><span class="fam-a4-live-pill">LIVE</span></div>
                  <div class="fam-a4-gtitle">${esc(next?.title || 'تمام درس‌های مسیر تکمیل شدند')}</div>
                  <div class="fam-a4-gprog"><i style="width:${Math.max(8, pctTarget)}%"></i></div>
                  <small>${pctTarget.toLocaleString('fa-IR')}٪ پیشرفت در ${esc(chosen?.title || 'مسیر فعلی')}</small>
                </div>

                <div class="fam-a4-glass is-light">
                  <div class="fam-a4-cert-row">
                    <div>
                      <strong>کارنامه و تسلط مهندسی</strong>
                      <small>${doneAll.toLocaleString('fa-IR')} درس تکمیل‌شده · ${quizCount.toLocaleString('fa-IR')} آزمون ثبت‌شده</small>
                      <div class="fam-a4-cert-pills"><span>✓ همگام با سرور</span><span>برنامه ${(Number(profile.minutesPerDay) || 45).toLocaleString('fa-IR')}د</span></div>
                    </div>
                    <div class="fam-a4-cert-ico" aria-hidden="true">◈</div>
                  </div>
                </div>

                <div class="fam-a4-glass fam-a4-mini-lab ltr">
                  <div class="t">R1# show ip ospf neighbor</div>
                  <div><span class="cmd">2.2.2.2</span>  1  <span class="ok">FULL/DR</span>   00:00:36  10.0.12.2  Gi0/0</div>
                  <div><span class="cmd">3.3.3.3</span>  1  <span class="ok">FULL/BDR</span>  00:00:31  10.0.13.3  Gi0/1</div>
                </div>
              </div>
            </div>
          </div>

          <div class="fam-a4-stats">
            <div class="fam-a4-stat"><span class="fam-a4-sico">◈</span><div><b>${all.length.toLocaleString('fa-IR')}</b><span>درس کامل و ساختارمند</span></div></div>
            <div class="fam-a4-stat"><span class="fam-a4-sico">✓</span><div><b>${doneAll.toLocaleString('fa-IR')}</b><span>درس تکمیل‌شده کل</span></div></div>
            <div class="fam-a4-stat"><span class="fam-a4-sico">⌘</span><div><b>${simLabel}</b><span>فرمان شبیه‌ساز CLI</span></div></div>
            <div class="fam-a4-stat"><span class="fam-a4-sico">★</span><div><b>${pctTarget.toLocaleString('fa-IR')}٪</b><span>تسلط فعلی · ${esc(level)}</span></div></div>
          </div>

          <div class="fam-a4-ticker" aria-hidden="true">
            <div class="fam-a4-track">
              ${[...tickerItems, ...tickerItems].map(t => `<span><b>●</b> ${t}</span>`).join('')}
            </div>
          </div>

          <div class="fam-c3-posters fam-a4-posters">
            <article class="fam-c3-poster" data-journey-path="${esc(c5?.id || 'fam-c5')}">
              <img src="/academy-assets/themes/poster-curriculum.webp" alt="">
              <div class="fam-c3-poster-shade"></div>
              <div class="fam-c3-poster-top">
                <span class="fam-c3-pbadge">مسیر جامع · ${c5Lessons.length.toLocaleString('fa-IR')} درس عملی</span>
                <span class="fam-c3-pcode">CURRICULUM 5.0</span>
              </div>
              <div class="fam-c3-poster-body">
                <span class="fam-c3-peyebrow">از کابل و پکت تا طراحی کلان</span>
                <h3>معمار شبکه شو</h3>
                <p>از مبانی صفر و CCNA v11 تا CCNP Enterprise، امنیت، دیتاسنتر و قله CCIE/CCDE.</p>
                <div class="fam-c3-pchips"><span>CCNA v11</span><span>OSPF &amp; BGP</span><span>CCNP</span><span>CCIE / CCDE</span></div>
                <div class="fam-c3-pbar"><i style="width:${c5Pct}%"></i></div>
                <div class="fam-c3-pfoot">
                  <span>${c5Done.toLocaleString('fa-IR')} از ${c5Lessons.length.toLocaleString('fa-IR')} تکمیل (${c5Pct.toLocaleString('fa-IR')}٪)</span>
                  <button class="fam-a4-btn primary" style="padding:7px 15px;font-size:12px" type="button" data-journey-path="${esc(c5?.id || 'fam-c5')}">شروع مسیر ←</button>
                </div>
              </div>
            </article>
            <article class="fam-c3-poster is-gold" data-journey-path="${esc(auto?.id || 'fam-automation')}">
              <img src="/academy-assets/themes/poster-netdevops.webp" alt="">
              <div class="fam-c3-poster-shade"></div>
              <div class="fam-c3-poster-top">
                <span class="fam-c3-pbadge warn">مسیر NetDevOps · ${autoLessons.length.toLocaleString('fa-IR')} درس</span>
                <span class="fam-c3-pcode">AUTOMATION LAB</span>
              </div>
              <div class="fam-c3-poster-body">
                <span class="fam-c3-peyebrow">آینده مهندسی شبکه با کد</span>
                <h3>شبکه را با کد بساز</h3>
                <p>خودکارسازی تجهیزات و زیرساخت با Python، REST API، Ansible، Terraform و AIOps.</p>
                <div class="fam-c3-pchips"><span>Python</span><span>REST / YANG</span><span>Ansible</span><span>Terraform</span></div>
                <div class="fam-c3-pbar"><i style="width:${autoPct}%"></i></div>
                <div class="fam-c3-pfoot">
                  <span>${autoDone.toLocaleString('fa-IR')} از ${autoLessons.length.toLocaleString('fa-IR')} تکمیل (${autoPct.toLocaleString('fa-IR')}٪)</span>
                  <button class="fam-a4-btn primary" style="padding:7px 15px;font-size:12px" type="button" data-journey-path="${esc(auto?.id || 'fam-automation')}">ورود به اتوماسیون ←</button>
                </div>
              </div>
            </article>
          </div>

          <div class="fam-a4-path-sec">
            <div class="fam-a4-sec-head">
              <div>
                <h2>مسیر یادگیری — <span>۵ ایستگاه تا تسلط</span></h2>
                <p>روی هر ایستگاه کلیک کن تا مستقیم وارد درس بعدی همان مرحله شوی.</p>
              </div>
              <button class="journey-link" data-journey-action="paths" type="button">مشاهده همه ۱۲۷ درس ←</button>
            </div>
            <div class="fam-a4-path-grid">
              ${groups.map((g, idx) => {
                const cls = g.pct === 100 ? 'done' : (idx === firstNowIdx ? 'now' : '');
                const numFa = ['۰۱', '۰۲', '۰۳', '۰۴', '۰۵'][idx] || String(idx + 1);
                const targetL = g.lessons.find(l => !completed.has(l.id) && l.blueprint) || g.lessons[0];
                return `<button class="fam-a4-pcard ${cls}" type="button" ${targetL?.blueprint ? `data-style-open-lesson="${esc(targetL.blueprint)}"` : ''}>
                  <div class="fam-a4-pcard-top">
                    <span class="fam-a4-step">${g.pct === 100 ? '✓' : numFa}</span>
                    <span class="fam-a4-chip">${g.total.toLocaleString('fa-IR')} درس</span>
                  </div>
                  <h3>${numFa} — ${esc(g.title)}</h3>
                  <p>${esc(g.sub)}</p>
                  <div class="fam-a4-pbar"><i style="width:${g.pct}%"></i></div>
                </button>`;
              }).join('')}
            </div>
          </div>

          <div class="fam-a4-lab">
            <div class="fam-a4-lab-card">
              <div class="fam-a4-lab-head">
                <span class="fam-a4-lab-title">آزمایشگاه توپولوژی زنده</span>
                <span class="fam-a4-live"><i></i> LIVE TOPOLOGY</span>
              </div>
              <div class="fam-a4-topo-wrap">${liveTopologySvg()}</div>
              <div class="fam-a4-lab-stats">
                <div class="fam-a4-ls"><b>0.4ms</b><span>تاخیر هسته</span></div>
                <div class="fam-a4-ls"><b>FULL</b><span>همسایگی OSPF</span></div>
                <div class="fam-a4-ls"><b>${simLabel}</b><span>فرمان CLI</span></div>
              </div>
            </div>

            <div class="fam-a4-terminal">
              <div class="fam-a4-term-head">
                <span class="fam-a4-dots"><i></i><i></i><i></i></span>
                <span class="ltr">R1-CORE · Interactive Preview</span>
              </div>
              <div class="fam-a4-term-body ltr" id="fam-a4-term-out">
                <div class="log"><span class="t">[00:01]</span> <span class="info">R1#</span> show ip ospf neighbor</div>
                <div class="log"><span class="ok">2.2.2.2  FULL/DR   10.0.12.2  Gi0/0  (0.4ms)</span></div>
                <div class="log"><span class="t">[00:02]</span> <span class="warn">Ready — روی دکمه‌های زیر کلیک کن یا وارد آزمایشگاه کامل شو.</span></div>
              </div>
              <div class="fam-a4-term-actions">
                <button type="button" data-a4-cmd="route">show ip route</button>
                <button type="button" data-a4-cmd="ospf">show ospf</button>
                <button type="button" data-a4-cmd="ping">ping 10.0.0.2</button>
              </div>
            </div>
          </div>
        </section>`;
    }

    if (styleId === 'hardware-pro') {
      const c5 = paths.find(p => p.id === 'fam-c5') || paths[0];
      const auto = paths.find(p => p.id === 'fam-automation') || paths[1];
      const c5Lessons = (c5?.courses || []).flatMap(c => c.lessons || []);
      const autoLessons = (auto?.courses || []).flatMap(c => c.lessons || []);
      const c5Done = c5Lessons.filter(l => completed.has(l.id)).length;
      const autoDone = autoLessons.filter(l => completed.has(l.id)).length;
      const upcoming = all.filter(l => !completed.has(l.id) && l.blueprint).slice(0, 4);
      const timelineLessons = upcoming.length ? upcoming : all.slice(0, 4);
      const tickerItems = ['OSPF', 'BGP', '802.1Q TRUNK', 'STP', 'VXLAN', 'MPLS', 'IPSEC', 'NETCONF', 'TERRAFORM', 'CCNA', 'CCNP', 'CCIE'];
      return `
        <section class="fam-h5-wrap" data-style-hero="hardware-pro">
          <div class="fam-h5-cover">
            <div class="fam-h5-hero-main">
              <div class="fam-h5-copy">
                <span class="fam-greet-pill" style="margin-bottom:12px"><i></i> ${greetPillText}</span>
                <div><span class="fam-h5-kicker">FAM ACADEMY // FIELD LAB // ${esc(chosen?.code || 'Curriculum 5.0')}</span></div>
                <h1>از صفر تا <em>CCIE</em> و <u>NetDevOps</u>؛ <br>مسیر حرفه‌ای تو از همین‌جاست.</h1>
                <p>${sloganSub}</p>
                <div class="fam-h5-btns">
                  ${next ? '<button class="fam-h5-btn primary" id="fa-continue" type="button">ادامه یادگیری ←</button>' : ''}
                  <button class="fam-h5-btn" id="fa-open-lab" type="button">ورود به آزمایشگاه CLI</button>
                  <button class="fam-h5-btn" data-journey-action="profile" type="button">برنامه مطالعه</button>
                  <button class="fam-h5-btn" data-open-style-picker type="button">تغییر سبک</button>
                </div>
                <div class="fam-h5-note"><i></i> تمام ۱۲۷ درس، آزمون‌ها و تاریخچه تمرین بدون تغییر محتوا در این پوسته مهندسی در دسترس هستند.</div>
              </div>

              <div class="fam-h5-ticket" aria-hidden="true">
                <div class="fam-h5-ticket-head"><span>FIBER // TELEMETRY</span><span>10GbE UP</span></div>
                <svg class="fam-h5-wave" viewBox="0 0 200 28" preserveAspectRatio="none">
                  <polyline fill="none" stroke="#63e2eb" stroke-width="2" points="0,18 18,18 28,6 38,24 48,14 68,14 78,4 90,22 102,15 128,15 140,7 152,21 166,14 200,14"/>
                </svg>
                <div class="fam-h5-ticket-foot"><span>RTT 0.4ms</span><span>LOSS 0.0%</span><span>SFP+</span></div>
              </div>
            </div>

            <div class="fam-h5-stats">
              <div class="fam-h5-stat"><strong>${all.length.toLocaleString('fa-IR')}</strong><span>درس فعال<br>کل آکادمی</span></div>
              <div class="fam-h5-stat"><strong>${doneAll.toLocaleString('fa-IR')}</strong><span>تکمیل‌شده<br>تا امروز</span></div>
              <div class="fam-h5-stat"><strong>${pctTarget.toLocaleString('fa-IR')}٪</strong><span>پیشرفت فعلی<br>${esc(level)}</span></div>
              <div class="fam-h5-stat"><strong>${simLabel}</strong><span>فرمان زنده<br>شبیه‌ساز CLI</span></div>
            </div>
          </div>

          <div class="fam-h5-ticker" aria-hidden="true">
            <div class="fam-h5-ticker-inner">
              ${tickerItems.map(t => `<span>${t}</span>`).join('')}
            </div>
          </div>

          <div class="fam-h5-posters">
            <article class="fam-h5-poster main-path">
              <div class="fam-h5-ptop">
                <span class="fam-h5-pbadge">مسیر اصلی · ${c5Lessons.length.toLocaleString('fa-IR')} درس</span>
                <span class="fam-h5-pidx">TRACK 01</span>
              </div>
              <div class="fam-h5-pcontent">
                <h3>معمار شبکه شو · Curriculum 5.0</h3>
                <p>از مبانی صفر و CCNA v11 تا CCNP Enterprise، امنیت، دیتاسنتر و CCIE/CCDE — ${c5Done.toLocaleString('fa-IR')} از ${c5Lessons.length.toLocaleString('fa-IR')} درس تکمیل‌شده.</p>
                <button class="fam-h5-btn primary sm" type="button" data-journey-path="${esc(c5?.id || 'fam-c5')}">مشاهده درس‌های مسیر ←</button>
              </div>
            </article>
            <article class="fam-h5-poster auto-path">
              <div class="fam-h5-ptop">
                <span class="fam-h5-pbadge">اتوماسیون و کد · ${autoLessons.length.toLocaleString('fa-IR')} درس</span>
                <span class="fam-h5-pidx">TRACK 02</span>
              </div>
              <div class="fam-h5-pcontent">
                <h3>شبکه را با کد بساز · NetDevOps</h3>
                <p>Python، REST API، NETCONF/YANG، Ansible، Terraform و AIOps — ${autoDone.toLocaleString('fa-IR')} از ${autoLessons.length.toLocaleString('fa-IR')} درس تکمیل‌شده.</p>
                <button class="fam-h5-btn sm" type="button" data-journey-path="${esc(auto?.id || 'fam-automation')}">مشاهده مسیر اتوماسیون ←</button>
              </div>
            </article>
          </div>

          <div class="fam-h5-ops">
            <div class="fam-h5-ops-head">
              <span class="fam-h5-live-label"><i class="fam-h5-sdot"></i> OPERATIONS LAB · PACKET FLOW</span>
              <h2>جریان واقعی بسته؛ از <em>کلاینت</em> تا <em>سرویس</em></h2>
              <p>مسیر حرکت ترافیک میان لبه، سوئیچ هسته و سرور را ببین و مستقیم وارد گام بعدی مطالعه شو.</p>
            </div>

            <div class="fam-h5-topo-card">
              <div class="fam-h5-topo-head">
                <h3>نقشه سخت‌افزاری مسیر بسته (Edge → Core → Service)</h3>
                <span class="fam-h5-mock-tag">SIMULATOR READY · ${simLabel} CMDS</span>
              </div>

              <div class="fam-h5-netmap" aria-label="مسیر بسته میان R1 و SW1 و SRV">
                <div class="fam-h5-node"><strong>R1-EDGE</strong><small>10.0.10.1/24</small><small>OSPF Area 0</small></div>
                <div class="fam-h5-link"><i class="fam-h5-pkt"></i></div>
                <div class="fam-h5-node"><strong>SW1-CORE</strong><small>802.1Q Trunk</small><small>VLAN 10 / 20</small></div>
                <div class="fam-h5-link to-server"><i class="fam-h5-pkt"></i></div>
                <div class="fam-h5-node server"><strong>SRV-APP</strong><small>10.0.20.10</small><small>HTTPS :443</small></div>
              </div>

              <div class="fam-h5-svg-compact">${liveTopologySvg()}</div>

              <div class="fam-h5-signals">
                <div class="fam-h5-sig"><b>OSPF AREA 0</b><span>همسایگی FULL پایدار</span></div>
                <div class="fam-h5-sig"><b>802.1Q TRUNK</b><span>برچسب‌گذاری بدون خطا</span></div>
                <div class="fam-h5-sig"><b>SLA 99.98%</b><span>پاسخ‌دهی 0.4 میلی‌ثانیه</span></div>
              </div>
            </div>

            <div class="fam-h5-ops-lower">
              <div class="fam-h5-panel">
                <span class="fam-h5-pkicker">NEXT UP // TIMELINE</span>
                <h3>گام‌های بعدی مطالعه شما</h3>
                <p>روی هر درس کلیک کن تا مستقیم باز شود:</p>
                <div class="fam-h5-vtimeline">
                  ${timelineLessons.map((l, idx) => `
                    <button type="button" data-style-open-lesson="${esc(l.blueprint)}">
                      <b>${esc(l.title)}</b>
                      <span>${esc(l.id)} · آماده اجرا در شبیه‌ساز</span>
                      <i>0${idx + 1}</i>
                    </button>`).join('')}
                </div>
              </div>

              <div class="fam-h5-panel">
                <span class="fam-h5-pkicker">READINESS // METER</span>
                <h3>شاخص آمادگی مسیر فعلی</h3>
                <p>${esc(chosen?.title || 'Curriculum 5.0')} · برنامه روزانه ${(Number(profile.minutesPerDay) || 45).toLocaleString('fa-IR')} دقیقه</p>
                <div class="fam-h5-meter"><i style="width:${pctTarget}%"></i></div>
                <div class="fam-h5-mfoot"><span>${doneAll.toLocaleString('fa-IR')} از ${all.length.toLocaleString('fa-IR')} درس تکمیل‌شده</span><strong>${pctTarget.toLocaleString('fa-IR')}٪</strong></div>
                <div class="fam-h5-pactions">
                  <button class="fam-h5-btn primary sm" data-journey-action="progress" type="button">گزارش پیشرفت کامل ←</button>
                  <button class="fam-h5-btn sm" data-journey-action="paths" type="button">فهرست کل درس‌ها</button>
                </div>
              </div>
            </div>
          </div>
        </section>`;
    }

    // Shared real-data helpers for Styles 6–10 (Cinematic 5-Layout Pack)
    const c5Path = paths.find(p => p.id === 'fam-c5') || paths[0];
    const autoPath = paths.find(p => p.id === 'fam-automation') || paths[1];
    const c5Courses = c5Path?.courses || [];
    const c5Lessons = c5Courses.flatMap(c => c.lessons || []);
    const autoLessons = (autoPath?.courses || []).flatMap(c => c.lessons || []);
    const c5Done = c5Lessons.filter(l => completed.has(l.id)).length;
    const autoDone = autoLessons.filter(l => completed.has(l.id)).length;
    const c5Pct = c5Lessons.length ? Math.round((c5Done * 100) / c5Lessons.length) : 0;
    const autoPct = autoLessons.length ? Math.round((autoDone * 100) / autoLessons.length) : 0;
    const missionRec = loadMissionRecord();
    const missionItems = [
      { id: 'study-one', title: 'مطالعه یک درس از مسیر فعال', done: Boolean(missionRec.done['study-one']), xp: '+۲۰ XP' },
      { id: 'cli-practice', title: 'اجرای ۳ فرمان در شبیه‌ساز CLI', done: Boolean(missionRec.done['cli-practice']), xp: '+۱۵ XP' },
      { id: 'quiz-check', title: 'پاسخ به آزمون ۱۲سؤالی یک درس', done: Boolean(missionRec.done['quiz-check']), xp: '+۲۵ XP' }
    ];
    const quizAttempts = window.FamAcademyBridge?.progress?.labs?.quizAttempts || {};
    const quizScores = Object.values(quizAttempts).map(a => Number(a?.bestPct ?? a?.pct ?? 0)).filter(n => !Number.isNaN(n) && n > 0);
    const quizAvg10 = quizScores.length ? (quizScores.reduce((a, b) => a + b, 0) / quizScores.length / 10).toFixed(1) : '—';
    const doneDaysApprox = Math.max(1, Math.min(7, Object.values(missionRec.done).filter(Boolean).length + (doneAll > 0 ? 2 : 0)));
    const streakDays = Math.max(1, Math.min(30, doneAll + Object.values(missionRec.done).filter(Boolean).length));
    const minutesPerDay = Number(profile.minutesPerDay) || 45;
    const daysPerWeek = Number(profile.daysPerWeek) || 5;
    const particlesHtml = '<div class="fam-cv-particles" aria-hidden="true">' + Array.from({ length: 12 }, (_, i) => `<i style="--x:${((i * 8.3 + 5) % 94).toFixed(1)}%;--d:${(9 + (i % 5) * 2.5).toFixed(1)}s;--dl:${((i * 1.1) % 7).toFixed(1)}s;--s:${2 + (i % 3)}px"></i>`).join('') + '</div>';
    const nextCourseObj = c5Courses.find(c => (c.lessons || []).some(l => l.id === next?.id)) || c5Courses[0];
    const nextCourseLessons = nextCourseObj?.lessons || [];
    const nextCourseDone = nextCourseLessons.filter(l => completed.has(l.id)).length;
    const segFilled = Math.max(1, Math.min(16, Math.round((Math.max(1, nextCourseDone) * 16) / Math.max(1, nextCourseLessons.length))));
    const queueLessons = [
      ...all.filter(l => !completed.has(l.id) && l.blueprint).slice(0, 3),
      ...all.filter(l => completed.has(l.id) && l.blueprint).slice(0, 3)
    ].slice(0, 3);

    if (styleId === 'noc-studio') {
      return `
        <section class="fam-cv-wrap fam-m1" data-style-hero="noc-studio">
          <div class="fam-cv-hero">
            <img class="fam-cv-hero-img" src="/academy-assets/themes/cinema-noc.webp" alt="مرکز عملیات شبکه در شب">
            <div class="fam-cv-hero-shade"></div>
            ${particlesHtml}
            <div class="fam-cv-hero-content">
              <span class="fam-cv-kicker">FAM NOC STUDIO · ${esc(chosen?.code || 'CURRICULUM 5.0')}</span>
              <h1>از صفر تا <em>CCIE</em> و <u>NetDevOps</u>؛ مسیر حرفه‌ای تو از همین‌جاست.</h1>
              <p>${sloganSub}</p>
              <div class="fam-cv-cta">
                ${next ? '<button class="fam-cv-btn primary" id="fa-continue" type="button">ادامه یادگیری ←</button>' : ''}
                <button class="fam-cv-btn ghost" id="fa-open-lab" type="button">ورود به آزمایشگاه CLI</button>
                <button class="fam-cv-btn ghost" data-journey-action="profile" type="button">تنظیم هدف و برنامه</button>
                <button class="fam-cv-btn ghost" data-open-style-picker type="button">تغییر سبک (۱۰ طرح)</button>
              </div>
              <div class="fam-cv-hstats">
                <div><b>${esc(next?.id || '۰۱')} · درس فعال</b><span>${esc(next?.title || 'همه درس‌ها تکمیل شدند')}</span></div>
                <div><b>${pctTarget.toLocaleString('fa-IR')}٪</b><span>پیشرفت کل مسیر</span></div>
                <div><b>${quizAvg10 === '—' ? 'آماده' : quizAvg10 + ' از ۱۰'}</b><span>میانگین آزمون‌ها</span></div>
                <div><b>${streakDays.toLocaleString('fa-IR')} روز</b><span>رشته مطالعه</span></div>
              </div>
            </div>
          </div>

          <div class="fam-m1-strip">
            <div class="cell"><small>پوشش شبیه‌ساز</small><b>${simLabel} فرمان + ۱۰ Stateful</b></div>
            <div class="cell"><small>درس‌های فعال</small><b>${doneAll.toLocaleString('fa-IR')} از ${all.length.toLocaleString('fa-IR')} تکمیل</b></div>
            <div class="cell"><small>مسیر فعال</small><b>${esc(chosen?.title || 'Curriculum 5.0')}</b></div>
            <div class="cell"><small>برنامه روزانه</small><b>${minutesPerDay.toLocaleString('fa-IR')} دقیقه · ${daysPerWeek.toLocaleString('fa-IR')} روز</b></div>
          </div>

          <div class="fam-cv-posters">
            <article class="fam-cv-poster" data-journey-path="${esc(c5Path?.id || 'fam-c5')}">
              <img src="/academy-assets/themes/cinema-router.webp" alt="روتر و کابل‌های شبکه">
              <div class="fam-cv-poster-shade"></div>
              <div class="fam-cv-poster-body">
                <span class="fam-cv-badge teal">IN PROGRESS</span>
                <h3>${esc(c5Path?.title || 'Curriculum 5.0')}</h3>
                <p>${c5Done.toLocaleString('fa-IR')} از ${c5Lessons.length.toLocaleString('fa-IR')} درس · تا CCNA، CCNP، CCIE و CCDE</p>
                <div class="fam-cv-bar"><i style="width:${c5Pct}%"></i></div>
              </div>
            </article>
            <article class="fam-cv-poster" data-journey-path="${esc(autoPath?.id || 'fam-automation')}">
              <img src="/academy-assets/themes/cinema-dc.webp" alt="راهروی دیتاسنتر">
              <div class="fam-cv-poster-shade"></div>
              <div class="fam-cv-poster-body">
                <span class="fam-cv-badge">READY · NETDEVOPS</span>
                <h3>${esc(autoPath?.title || 'اتوماسیون زیرساخت — NetDevOps')}</h3>
                <p>${autoDone.toLocaleString('fa-IR')} از ${autoLessons.length.toLocaleString('fa-IR')} درس · Linux، Python، Ansible، Terraform</p>
                <div class="fam-cv-bar"><i style="width:${autoPct}%"></i></div>
              </div>
            </article>
          </div>

          <div class="fam-m1-zone">
            <div class="fam-cv-panel fam-m1-continue">
              <span class="fam-cv-kicker">NEXT SESSION</span>
              <h2>${esc(next?.title || 'تمام درس‌های مسیر تکمیل شدند!')}</h2>
              <span class="ltr fam-cv-mono">${esc(next?.id || 'COMPLETED')}</span>
              <div class="fam-m1-seg" aria-hidden="true">${Array.from({ length: 16 }, (_, i) => `<i class="${i < segFilled ? 'f' : ''}"></i>`).join('')}</div>
              <div class="fam-m1-meta"><span>دوره: ${esc(nextCourseObj?.title || 'Stage Zero')}</span><span>${nextCourseDone.toLocaleString('fa-IR')} از ${nextCourseLessons.length.toLocaleString('fa-IR')} درس</span><span>~${minutesPerDay.toLocaleString('fa-IR')} دقیقه</span></div>
              <div class="fam-cv-cta" style="margin-top:14px">
                ${next?.blueprint ? `<button class="fam-cv-btn primary" type="button" data-style-open-lesson="${esc(next.blueprint)}">شروع درس ←</button>` : ''}
                <button class="fam-cv-btn ghost" type="button" data-journey-action="lab">تمرین CLI همین درس</button>
              </div>
              <div class="fam-cv-topo-mini">${liveTopologySvg()}</div>
            </div>
            <div class="fam-cv-panel fam-m1-railbox">
              <h3><span>مأموریت‌های امروز</span><span class="ltr fam-cv-mono">DAILY</span></h3>
              ${missionItems.map(m => `<button type="button" class="fam-m1-mrow ${m.done ? 'done' : ''}" data-cv-mission="${esc(m.id)}"><span class="bx">${m.done ? '✓' : ''}</span><span>${esc(m.title)}</span><span class="tag">${m.done ? '✓ ثبت شد' : m.xp}</span></button>`).join('')}
              <h3 style="margin-top:10px"><span>وضعیت موتور CLI</span><span class="ltr fam-cv-mono">ENGINE</span></h3>
              <div class="fam-m1-sysrow"><span><i class="dot"></i>CLI ENGINE</span><span class="ltr fam-cv-mono">${simLabel} CMDS</span></div>
              <div class="fam-m1-sysrow"><span>STATEFUL LABS</span><span class="ltr fam-cv-mono">10 READY</span></div>
              <div class="fam-m1-sysrow" style="border:0"><span>CATALOG v5</span><span class="ltr fam-cv-mono">127 OK</span></div>
            </div>
          </div>
        </section>`;
    }

    if (styleId === 'quest-map') {
      const trailStations = c5Courses.slice(0, 7).map((c, idx) => {
        const ls = c.lessons || [];
        const d = ls.filter(l => completed.has(l.id)).length;
        const pct = ls.length ? Math.round((d * 100) / ls.length) : 0;
        const target = ls.find(l => !completed.has(l.id) && l.blueprint) || ls[0];
        return { id: c.id, idx, title: (c.title || c.id).split('—')[0].split('(')[0].trim().slice(0, 22), done: d, total: ls.length, pct, blueprint: target?.blueprint || '' };
      });
      const firstOpenIdx = Math.max(0, trailStations.findIndex(s => s.pct < 100));
      const ringDash = 226;
      const ringOffset = Math.round(ringDash * (1 - Math.min(1, doneDaysApprox / Math.max(1, daysPerWeek))));
      return `
        <section class="fam-cv-wrap fam-m2" data-style-hero="quest-map">
          <div class="fam-cv-hero">
            <img class="fam-cv-hero-img" src="/academy-assets/themes/cinema-router.webp" alt="روتر و کابل‌های شبکه">
            <div class="fam-cv-hero-shade"></div>
            ${particlesHtml}
            <div class="fam-cv-hero-content">
              <div class="fam-m2-herorow">
                <div>
                  <span class="fam-m2-streak">🔥 ${streakDays.toLocaleString('fa-IR')} روز پیوسته · FAM QUEST</span>
                  <h1>از صفر تا <em>CCIE</em> و <u>NetDevOps</u>؛ مسیر حرفه‌ای تو از همین‌جاست.</h1>
                  <p>${next ? `گام بعدی مأموریت: «${esc(next.title)}» — ` : ''}${sloganSub}</p>
                  <div class="fam-cv-cta">
                    ${next ? '<button class="fam-cv-btn primary" id="fa-continue" type="button">▶ ادامه مأموریت (+۲۰ XP)</button>' : ''}
                    <button class="fam-cv-btn ghost" id="fa-open-lab" type="button">آزمایشگاه CLI (+۱۵ XP)</button>
                    <button class="fam-cv-btn ghost" data-open-style-picker type="button">تغییر سبک (۱۰ طرح)</button>
                  </div>
                </div>
                <div class="fam-m2-ring" aria-label="پیشرفت هفتگی">
                  <svg viewBox="0 0 88 88"><circle class="tr" cx="44" cy="44" r="36"/><circle class="fg" cx="44" cy="44" r="36" stroke-dasharray="${ringDash}" stroke-dashoffset="${ringOffset}"/></svg>
                  <div class="fam-m2-ring-txt"><b>${doneDaysApprox.toLocaleString('fa-IR')}/${daysPerWeek.toLocaleString('fa-IR')}</b><small>روز هفته</small></div>
                </div>
              </div>
            </div>
          </div>

          <div class="fam-m2-zone">
            <div class="fam-cv-panel fam-m2-trail">
              <div class="fam-m2-head">
                <div><span class="fam-cv-kicker">QUEST MAP · ۷ ایستگاه اصلی</span><h2>نقشه مراحل Curriculum 5.0</h2></div>
                <span class="fam-cv-badge teal">${c5Done.toLocaleString('fa-IR')} از ${c5Lessons.length.toLocaleString('fa-IR')} درس (${c5Pct.toLocaleString('fa-IR')}٪)</span>
              </div>
              <div class="fam-m2-trailrow">
                ${trailStations.map((st, i) => {
                  const cls = st.pct === 100 ? 'done' : (i === firstOpenIdx ? 'cur' : '');
                  return `<button type="button" class="fam-m2-node ${cls}" ${st.blueprint ? `data-style-open-lesson="${esc(st.blueprint)}"` : `data-journey-path="${esc(c5Path?.id || 'fam-c5')}"`}>
                    <span class="fam-m2-dotnode">${st.pct === 100 ? '✓' : (i + 1).toLocaleString('fa-IR')}</span>
                    <strong>${esc(st.title)}</strong>
                    <small>${st.done.toLocaleString('fa-IR')}/${st.total.toLocaleString('fa-IR')} درس</small>
                  </button>`;
                }).join('')}
              </div>
            </div>

            <div class="fam-m2-missions">
              ${missionItems.map(m => `
                <button type="button" class="fam-cv-panel fam-m2-mcard ${m.done ? 'done' : ''}" data-cv-mission="${esc(m.id)}">
                  <div class="fam-m2-mtop"><span class="fam-cv-badge warn">${m.done ? '✓ دریافت شد' : m.xp}</span><span class="fam-m2-chk">${m.done ? '✓' : '○'}</span></div>
                  <h3>${esc(m.title)}</h3>
                  <small>${m.done ? 'امروز با موفقیت ثبت شد' : 'برای ثبت یا ادامه روی کارت بزن'}</small>
                </button>`).join('')}
            </div>

            <div class="fam-cv-posters">
              <article class="fam-cv-poster" data-journey-path="${esc(c5Path?.id || 'fam-c5')}">
                <img src="/academy-assets/themes/cinema-noc.webp" alt="اتاق عملیات شبکه">
                <div class="fam-cv-poster-shade"></div>
                <div class="fam-cv-poster-body"><span class="fam-cv-badge teal">فصل جاری</span><h3>${esc(nextCourseObj?.title || 'Stage Zero')}</h3><p>${nextCourseDone.toLocaleString('fa-IR')} از ${nextCourseLessons.length.toLocaleString('fa-IR')} درس تکمیل‌شده</p><div class="fam-cv-bar"><i style="width:${c5Pct}%"></i></div></div>
              </article>
              <article class="fam-cv-poster" data-journey-path="${esc(autoPath?.id || 'fam-automation')}">
                <img src="/academy-assets/themes/cinema-dc.webp" alt="دیتاسنتر">
                <div class="fam-cv-poster-shade"></div>
                <div class="fam-cv-poster-body"><span class="fam-cv-badge warn">فصل ویژه NetDevOps</span><h3>اتوماسیون زیرساخت با کد</h3><p>${autoDone.toLocaleString('fa-IR')} از ${autoLessons.length.toLocaleString('fa-IR')} درس · Ansible · Terraform · Python</p><div class="fam-cv-bar"><i style="width:${autoPct}%"></i></div></div>
              </article>
            </div>
            <div class="fam-cv-panel fam-cv-topo-mini">${liveTopologySvg()}</div>
          </div>
        </section>`;
    }

    if (styleId === 'deep-library') {
      const romans = ['I', 'II', 'III', 'IV', 'V', 'VI', 'VII'];
      const volumes = [
        ...c5Courses.slice(0, 7).map((c, i) => {
          const ls = c.lessons || [];
          const d = ls.filter(l => completed.has(l.id)).length;
          const target = ls.find(l => !completed.has(l.id) && l.blueprint) || ls[0];
          return { num: romans[i] || String(i + 1), title: (c.title || c.id).split('(')[0].trim(), done: d, total: ls.length, blueprint: target?.blueprint || '', pathId: c5Path?.id || 'fam-c5' };
        }),
        { num: 'ضمیمه', title: autoPath?.title || 'اتوماسیون و NetDevOps', done: autoDone, total: autoLessons.length, blueprint: autoLessons[0]?.blueprint || '', pathId: autoPath?.id || 'fam-automation' }
      ];
      return `
        <section class="fam-cv-wrap fam-m3" data-style-hero="deep-library">
          <div class="fam-cv-hero fam-m3-hero">
            <img class="fam-cv-hero-img" src="/academy-assets/themes/cinema-dc.webp" alt="کتابخانه فنی مهندسی شبکه">
            <div class="fam-cv-hero-shade"></div>
            <div class="fam-cv-hero-content">
              <span class="fam-cv-kicker">FAM LIBRARY · DEEP READING EDITION</span>
              <h1>از صفر تا <em>CCIE</em> و <u>NetDevOps</u>؛ مسیر حرفه‌ای تو از همین‌جاست.</h1>
              <p>مطالعه عمیق، آرام و کتابی در ${all.length.toLocaleString('fa-IR')} فصل مهندسی همراه با حاشیه‌نویسی شخصی و آزمایشگاه CLI.</p>
              <div class="fam-cv-cta">
                ${next ? '<button class="fam-cv-btn primary" id="fa-continue" type="button">باز کردن صفحه مطالعه ←</button>' : ''}
                <button class="fam-cv-btn ghost" id="fa-open-lab" type="button">میز تمرین CLI</button>
                <button class="fam-cv-btn ghost" data-open-style-picker type="button">تغییر سبک (۱۰ طرح)</button>
              </div>
            </div>
          </div>

          <div class="fam-m3-grid">
            <article class="fam-m3-bookcover">
              <div class="fam-m3-spine" aria-hidden="true"><span>FAM ACADEMY · VOL I–VII</span></div>
              <div class="fam-m3-cover-body">
                <span class="fam-cv-kicker">در حال مطالعه</span>
                <h2>${esc(next?.title || 'مجموعه کامل Curriculum 5.0')}</h2>
                <p class="fam-m3-cover-sub">${esc(nextCourseObj?.title || 'Stage Zero')} · پیشرفت کل: ${pctTarget.toLocaleString('fa-IR')}٪</p>
                <div class="fam-cv-bar"><i style="width:${Math.max(8, pctTarget)}%"></i></div>
                <div class="fam-m3-cover-meta"><span>${doneAll.toLocaleString('fa-IR')} از ${all.length.toLocaleString('fa-IR')} فصل مطالعه شده</span><span>~${minutesPerDay.toLocaleString('fa-IR')} دقیقه</span></div>
                ${next?.blueprint ? `<button class="fam-cv-btn primary" type="button" data-style-open-lesson="${esc(next.blueprint)}">ادامه مطالعه این فصل ←</button>` : ''}
              </div>
            </article>

            <section class="fam-cv-panel fam-m3-index">
              <div class="fam-m3-idxhead">
                <div><span class="fam-cv-kicker">TABLE OF VOLUMES</span><h2>فهرست مجلدات آکادمی</h2></div>
                <span class="fam-cv-mono">${all.length.toLocaleString('fa-IR')} درس</span>
              </div>
              <div class="fam-m3-vols">
                ${volumes.map(v => `
                  <button type="button" class="fam-m3-vol" ${v.blueprint ? `data-style-open-lesson="${esc(v.blueprint)}"` : `data-journey-path="${esc(v.pathId)}"`}>
                    <span class="fam-m3-vnum">${esc(v.num)}</span>
                    <span class="fam-m3-vtitle">${esc(v.title)}</span>
                    <span class="fam-m3-leader" aria-hidden="true"></span>
                    <span class="fam-m3-vstat">${v.done.toLocaleString('fa-IR')} / ${v.total.toLocaleString('fa-IR')}</span>
                  </button>`).join('')}
              </div>
            </section>
          </div>

          <div class="fam-m3-lower">
            <blockquote class="fam-cv-panel fam-m3-quote">
              <span class="fam-m3-qmark" aria-hidden="true">❦</span>
              <p>«مهندس شبکه قبل از نوشتن حتی یک خط پیکربندی، مسیر پکت را در ذهنش می‌بیند — ابتدا دقیق بخوان، سپس در شبیه‌ساز راستی‌آزمایی کن.»</p>
              <footer>— یادداشت راهنمای آکادمی فام · ${simLabel} فرمان شبیه‌ساز فعال</footer>
            </blockquote>
            <div class="fam-cv-panel fam-cv-topo-mini">${liveTopologySvg()}</div>
          </div>
        </section>`;
    }

    if (styleId === 'split-workbench') {
      const sampleSnippets = [
        'SW-LAB1# show ip int brief\nGi0/0  10.10.0.1   up   up',
        'R1# show ip ospf neighbor\n2.2.2.2  FULL/DR  10.0.12.2',
        'R1# show ip route summary\nOSPF: 14 · BGP: 6 · Connected: 4'
      ];
      return `
        <section class="fam-cv-wrap fam-m4" data-style-hero="split-workbench">
          <div class="fam-cv-hero fam-m4-hero">
            <img class="fam-cv-hero-img" src="/academy-assets/themes/cinema-noc.webp" alt="ایستگاه کاری مهندسی شبکه">
            <div class="fam-cv-hero-shade"></div>
            ${particlesHtml}
            <div class="fam-cv-hero-content">
              <span class="fam-cv-kicker">FAM WORKBENCH · SPLIT-SCREEN CLI READY</span>
              <h1>از صفر تا <em>CCIE</em> و <u>NetDevOps</u>؛ مسیر حرفه‌ای تو از همین‌جاست.</h1>
              <p>هر درس یک ایستگاه دوپنجره‌ای واقعی است: متن درس در یک سمت، ترمینال زنده CLI و فهرست و یادداشت در سمت دیگر.</p>
              <div class="fam-cv-cta">
                ${next ? '<button class="fam-cv-btn primary" id="fa-continue" type="button">باز کردن ایستگاه دوپنجره‌ای ←</button>' : ''}
                <button class="fam-cv-btn ghost" id="fa-open-lab" type="button">ترمینال تمام‌صفحه CLI</button>
                <button class="fam-cv-btn ghost" data-open-style-picker type="button">تغییر سبک (۱۰ طرح)</button>
              </div>
              <div class="fam-cv-hstats">
                <div><b>${simLabel} فرمان</b><span>آماده اجرا</span></div>
                <div><b>${all.length.toLocaleString('fa-IR')} درس</b><span>نمای دوپنجره‌ای</span></div>
                <div><b>${quizAvg10 === '—' ? 'آماده' : quizAvg10 + ' از ۱۰'}</b><span>میانگین آزمون</span></div>
                <div><b>${queueLessons.length.toLocaleString('fa-IR')} جلسه</b><span>در صف اجرا</span></div>
              </div>
            </div>
          </div>

          <div class="fam-m4-dash">
            <section class="fam-cv-panel fam-m4-sess">
              <div class="fam-m4-shead"><h2>جلسه‌های در صف اجرا</h2><span class="fam-cv-badge teal">SPLIT MODE ON</span></div>
              ${queueLessons.map((l, idx) => `
                <div class="fam-m4-srow">
                  <div>
                    <b>${esc(l.title)}</b>
                    <small>${esc(l.id)} · ${completed.has(l.id) ? 'تکمیل‌شده — مرور در ایستگاه کار' : 'آماده مطالعه هم‌زمان با CLI'}</small>
                  </div>
                  <pre class="fam-m4-mini ltr">${esc(sampleSnippets[idx % sampleSnippets.length])}</pre>
                  <button class="fam-cv-btn ${idx === 0 ? 'primary' : 'ghost'} sm" type="button" data-style-open-lesson="${esc(l.blueprint)}">${idx === 0 ? 'باز کردن ⟵' : 'شروع'}</button>
                </div>`).join('')}
            </section>

            <aside class="fam-cv-panel fam-m4-queue">
              <h3>پوشش شبیه‌ساز CLI</h3>
              <div class="fam-m4-covrow"><span>Stateful Config</span><div class="fam-cv-bar"><i style="width:100%"></i></div></div>
              <div class="fam-m4-covrow"><span>Switching &amp; L2</span><div class="fam-cv-bar"><i style="width:82%"></i></div></div>
              <div class="fam-m4-covrow"><span>Routing &amp; L3</span><div class="fam-cv-bar"><i style="width:74%"></i></div></div>
              <div class="fam-m4-covrow"><span>Automation &amp; Linux</span><div class="fam-cv-bar"><i style="width:52%"></i></div></div>
              <h3 style="margin-top:12px">مأموریت امروز</h3>
              ${missionItems.map(m => `<button type="button" class="fam-m4-qrow ${m.done ? 'done' : ''}" data-cv-mission="${esc(m.id)}"><span>${esc(m.title)}</span><span>${m.done ? '✓' : '○'}</span></button>`).join('')}
            </aside>
          </div>
          <div class="fam-cv-panel fam-cv-topo-mini">${liveTopologySvg()}</div>
        </section>`;
    }

    if (styleId === 'coach-session') {
      const weekDays = ['ش', 'ی', 'د', 'س', 'چ', 'پ', 'ج'];
      const todayJs = (new Date().getDay() + 1) % 7; // 0=Sat .. 6=Fri
      const coachMsg = doneAll === 0
        ? 'جلسه اول بهترین شروع است: امروز فقط روی یک درس پایه تمرکز کن، ۳ فرمان در CLI بزن و بدون عجله آزمون کوتاه را بررسی کن.'
        : `عالی پیش می‌روی! تا الان ${doneAll.toLocaleString('fa-IR')} درس را کامل کرده‌ای (${pctTarget.toLocaleString('fa-IR')}٪ مسیر). پیشنهاد امروز: ۲۰ دقیقه مطالعه درس بعدی و ۵ دقیقه تثبیت در آزمایشگاه CLI.`;
      return `
        <section class="fam-cv-wrap fam-m5" data-style-hero="coach-session">
          <div class="fam-cv-hero">
            <img class="fam-cv-hero-img" src="/academy-assets/themes/cinema-router.webp" alt="مربی جلسه یادگیری شبکه">
            <div class="fam-cv-hero-shade"></div>
            ${particlesHtml}
            <div class="fam-cv-hero-content">
              <span class="fam-cv-kicker">FAM COACH · GUIDED DAILY SESSION</span>
              <h1>از صفر تا <em>CCIE</em> و <u>NetDevOps</u>؛ مسیر حرفه‌ای تو از همین‌جاست.</h1>
              <p>برنامه هدفمند امروزت آماده است: ${minutesPerDay.toLocaleString('fa-IR')} دقیقه در ۳ گام کوتاه (گرم‌کردن، درس اصلی + CLI، و سنجش نهایی).</p>
              <div class="fam-cv-cta">
                ${next ? '<button class="fam-cv-btn primary" id="fa-continue" type="button">▶ شروع جلسه امروز</button>' : ''}
                <button class="fam-cv-btn ghost" id="fa-open-lab" type="button">تمرین گرم‌کردن CLI</button>
                <button class="fam-cv-btn ghost" data-open-style-picker type="button">تغییر سبک (۱۰ طرح)</button>
              </div>
              <div class="fam-m5-week" aria-label="حضور هفتگی">
                ${weekDays.map((d, i) => `<span class="fam-m5-day ${i < todayJs ? 'done' : (i === todayJs ? 'today' : '')}"><b>${d}</b><small>${i < todayJs ? '✓' : (i === todayJs ? 'امروز' : '·')}</small></span>`).join('')}
              </div>
            </div>
          </div>

          <div class="fam-m5-zone">
            <div class="fam-cv-panel fam-m5-coach">
              <div class="fam-m5-avatar" aria-hidden="true">🧑‍🏫</div>
              <div>
                <span class="fam-cv-kicker">پیام مربی برای جلسه امروز</span>
                <p>${esc(coachMsg)}</p>
              </div>
            </div>

            <div class="fam-m5-tl">
              <div class="fam-cv-panel fam-m5-item ${missionRec.done['cli-practice'] ? 'done' : ''}">
                <span class="fam-m5-tbadge">۵ دقیقه</span>
                <div class="fam-m5-icopy">
                  <b>گام ۱ · گرم‌کردن عملی در CLI</b>
                  <p>اجرای ۳ فرمان نمایشی (مثل show ip interface brief) برای آماده‌سازی ذهن مهندسی.</p>
                </div>
                <button class="fam-cv-btn ghost sm" type="button" data-journey-action="lab">شروع تمرین</button>
              </div>

              <div class="fam-cv-panel fam-m5-item cur">
                <span class="fam-m5-tbadge teal">۲۰ دقیقه</span>
                <div class="fam-m5-icopy">
                  <b>گام ۲ · درس اصلی امروز: ${esc(next?.title || 'مرور مسیر')}</b>
                  <p>مطالعه بخش‌به‌بخش با ریل ۴گامه مربی و تایمر تمرکز داخل صفحه درس.</p>
                </div>
                ${next?.blueprint ? `<button class="fam-cv-btn primary sm" type="button" data-style-open-lesson="${esc(next.blueprint)}">شروع درس ←</button>` : ''}
              </div>

              <div class="fam-cv-panel fam-m5-item ${missionRec.done['quiz-check'] ? 'done' : ''}">
                <span class="fam-m5-tbadge warn">۵ دقیقه</span>
                <div class="fam-m5-icopy">
                  <b>گام ۳ · سنجش و ثبت پیشرفت</b>
                  <p>آزمون ۱۲سؤالی با مرور فقط غلط‌ها و مشاهده گزارش پیشرفت شخصی.</p>
                </div>
                <button class="fam-cv-btn ghost sm" type="button" data-journey-action="progress">گزارش پیشرفت</button>
              </div>
            </div>

            <div class="fam-cv-panel fam-cv-topo-mini">${liveTopologySvg()}</div>
          </div>
        </section>`;
    }

    return `
      <section class="reference-hero">
        <div class="reference-welcome">
          <span class="hero-badge-pill"><i class="kicker-dot"></i> طرح جامع آکادمی شبکه · ${esc(chosen?.code || 'Curriculum 5.0')} · ${esc(level)}</span>
          <h1>${greeting}مسیر مهندسی شبکه، از <em>اولین پکت</em> تا <em>معماری Expert</em></h1>
          <p>آموزش ساختارمند در ${all.length.toLocaleString('fa-IR')} درس فعال همراه با نمودار توپولوژی، شبیه‌ساز تعاملی CLI، یادداشت شخصی، واژه‌نامه و آزمون ۱۲سؤالی.</p>
          <div class="hero-cta-row">
            ${next ? '<button class="journey-primary" id="fa-continue" type="button">ادامه یادگیری ←</button>' : ''}
            <button class="btn" id="fa-open-lab" type="button">ورود به آزمایشگاه CLI</button>
            <button class="journey-text-btn" data-journey-action="profile" type="button">تنظیم هدف و برنامه</button>
          </div>
          <ul class="hero-trust">
            <li><b>${doneAll.toLocaleString('fa-IR')} از ${all.length.toLocaleString('fa-IR')}</b><span>درس تکمیل‌شده کل</span></li>
            <li><b>${(Number(profile.minutesPerDay) || 45).toLocaleString('fa-IR')} دقیقه</b><span>برنامه روزانه شما</span></li>
            <li><b>${pctTarget.toLocaleString('fa-IR')}٪</b><span>پیشرفت مسیر انتخابی</span></li>
          </ul>
        </div>
        ${liveTopologySvg()}
      </section>`;
  }

  function wireStyleHeroInteractions(container, ctx) {
    const { styleId, paths, completed, onOpenLesson } = ctx;
    container.querySelectorAll('[data-open-style-picker]').forEach(b => {
      b.onclick = () => window.FamAcademyStyles?.openPicker({ firstLaunch: false });
    });
    container.querySelectorAll('[data-style-open-lesson]').forEach(b => {
      b.onclick = () => {
        const bp = b.dataset.styleOpenLesson;
        if (bp) onOpenLesson(bp);
      };
    });
    container.querySelectorAll('[data-cv-mission]').forEach(b => {
      b.onclick = () => {
        const id = b.dataset.cvMission;
        if (!id) return;
        const doneMap = loadDailyMissions();
        doneMap[id] = !doneMap[id];
        saveDailyMissions(doneMap);
        const nowDone = Boolean(doneMap[id]);
        b.classList.toggle('done', nowDone);
        const bx = b.querySelector('.bx, .fam-m2-chk');
        if (bx) bx.textContent = nowDone ? '✓' : (bx.classList.contains('fam-m2-chk') ? '○' : '');
        const tag = b.querySelector('.tag');
        if (tag) tag.textContent = nowDone ? '✓ ثبت شد' : '+XP';
      };
    });

    if (styleId === 'aurora-depth') {
      const termOut = container.querySelector('#fam-a4-term-out');
      const outputs = {
        route: [
          '<div class="log"><span class="info">R1#</span> show ip route ospf</div>',
          '<div class="log"><span class="ok">O    10.0.20.0/24 [110/2] via 10.0.12.2, 00:14:08, Gi0/0</span></div>',
          '<div class="log"><span class="ok">O    192.168.50.0/24 [110/3] via 10.0.13.3, 00:09:41, Gi0/1</span></div>'
        ],
        ospf: [
          '<div class="log"><span class="info">R1#</span> show ip ospf neighbor</div>',
          '<div class="log"><span class="ok">2.2.2.2   Pri 1   FULL/DR    00:00:34  10.0.12.2  Gi0/0</span></div>',
          '<div class="log"><span class="ok">3.3.3.3   Pri 1   FULL/BDR   00:00:31  10.0.13.3  Gi0/1</span></div>'
        ],
        ping: [
          '<div class="log"><span class="info">R1#</span> ping 10.0.0.2</div>',
          '<div class="log"><span class="ok">!!!!! Success rate is 100 percent (5/5), round-trip min/avg/max = 0.3/0.4/0.6 ms</span></div>'
        ]
      };
      container.querySelectorAll('[data-a4-cmd]').forEach(btn => {
        btn.onclick = () => {
          const lines = outputs[btn.dataset.a4Cmd];
          if (!termOut || !lines) return;
          termOut.insertAdjacentHTML('beforeend', lines.join(''));
          termOut.scrollTop = termOut.scrollHeight;
        };
      });
    }

    if (styleId === 'islands') {
      const groups = buildIslandGroups(paths, completed);
      const byId = Object.fromEntries(groups.map(g => [g.id, g]));
      const renderIslandCard = (groupId) => {
        const g = byId[groupId] || groups[1] || groups[0];
        if (!g) return;
        container.querySelectorAll('[data-island-group]').forEach(btn => {
          btn.classList.toggle('is-selected', btn.dataset.islandGroup === g.id);
        });
        const tEl = container.querySelector('#fam-am-title');
        const sEl = container.querySelector('#fam-am-sub');
        const tagEl = container.querySelector('#fam-am-tag');
        const ptEl = container.querySelector('#fam-am-prog-txt');
        const pfEl = container.querySelector('#fam-am-prog-fill');
        const imgEl = container.querySelector('#fam-am-img');
        const listEl = container.querySelector('#fam-am-lessons');
        if (tEl) tEl.textContent = g.title;
        if (sEl) sEl.textContent = g.sub;
        if (tagEl) tagEl.textContent = g.pct === 100 ? 'تکمیل‌شده ✓' : 'ماژول انتخاب‌شده';
        if (ptEl) ptEl.textContent = `${g.done.toLocaleString('fa-IR')} از ${g.total.toLocaleString('fa-IR')} درس (${g.pct.toLocaleString('fa-IR')}٪)`;
        if (pfEl) pfEl.style.width = `${g.pct}%`;
        if (imgEl) imgEl.src = g.id === 'routing' ? '/academy-assets/themes/hero-router-light.webp' : g.img;
        if (listEl) {
          const sample = [
            ...g.lessons.filter(l => !completed.has(l.id) && l.blueprint).slice(0, 3),
            ...g.lessons.filter(l => completed.has(l.id) && l.blueprint).slice(0, 3)
          ].slice(0, 3);
          listEl.innerHTML = sample.map((l, idx) => {
            const isDone = completed.has(l.id);
            const c = ['blue', 'violet', 'mint'][idx % 3];
            return `<button class="fam-am-lesson-row" type="button" data-island-lesson="${esc(l.id)}">
              <span class="fam-am-lesson-ico ${c}">${isDone ? '✓' : '▶'}</span>
              <span class="fam-am-lesson-copy"><strong>${esc(l.title)}</strong><small>${isDone ? 'تکمیل‌شده' : 'آماده مطالعه و شبیه‌ساز'}</small></span>
            </button>`;
          }).join('') || '<p style="font-size:12px;color:var(--muted);margin:4px 0">درسی در این بخش یافت نشد.</p>';
          listEl.querySelectorAll('[data-island-lesson]').forEach(b => {
            b.onclick = () => {
              const lesson = g.lessons.find(x => x.id === b.dataset.islandLesson);
              if (lesson?.blueprint) onOpenLesson(lesson.blueprint);
            };
          });
        }
      };
      container.querySelectorAll('[data-island-group]').forEach(btn => {
        btn.onclick = () => renderIslandCard(btn.dataset.islandGroup);
      });
      const initialG = groups.find(g => g.done > 0 && g.done < g.total) || groups[1] || groups[0];
      if (initialG) renderIslandCard(initialG.id);
    }

    if (styleId === 'neon-lab') {
      const slider = container.querySelector('#fam-neon-mtu');
      if (slider) {
        const updateMtu = () => {
          const v = Number(slider.value);
          const ok = v === 1500;
          const valEl = container.querySelector('#fam-neon-mtu-val');
          const stEl = container.querySelector('#fam-neon-status');
          const arcEl = container.querySelector('#fam-neon-arc');
          const capEl = container.querySelector('#fam-neon-cap');
          if (valEl) valEl.textContent = `R2 MTU: ${v}`;
          if (stEl) {
            stEl.className = 'fam-neon-status ' + (ok ? 'ok' : 'err');
            stEl.textContent = ok ? 'همسایگی برقرار شد · R1↔R2: FULL ✓' : `تداخل MTU (${v} ≠ 1500) · EXSTART`;
          }
          if (arcEl) arcEl.setAttribute('stroke', ok ? '#34f5a8' : '#ff6e54');
          if (capEl) {
            capEl.className = 'fam-neon-cap ' + (ok ? 'mint' : 'coral');
            capEl.textContent = ok ? 'MTU 1500 · FULL ✓' : `MTU ${v} ✕`;
          }
        };
        slider.addEventListener('input', updateMtu);
        updateMtu();
      }
    }
  }

  if (!window.__famStyleDashWired && typeof window.addEventListener === 'function') {
    window.__famStyleDashWired = true;
    window.addEventListener('fam-style-changed', () => {
      if (!lastDashCtx) return;
      const { container, catalog, onOpenLesson } = lastDashCtx;
      if (container && container.isConnected && container.querySelector('.fa-dashboard')) {
        renderDashboard(container, catalog, onOpenLesson);
      }
    });
  }

  function renderDashboard(container, catalog, onOpenLesson) {
    lastDashCtx = { container, catalog, onOpenLesson };
    if (typeof window.dispatchEvent === 'function') {
      window.dispatchEvent(new CustomEvent('fam-view-changed', { detail: { view: 'home' } }));
    }
    const completed = getCompletedSet(), paths = catalog?.paths || [];
    const profile = window.FamAcademyBridge?.progress?.profile || {};
    const all = paths.flatMap(p => (p.courses || []).flatMap(c => c.lessons || []));
    const chosen = paths.find(p => p.id === profile.goal) || paths[0];
    const focusedCourse = chosen?.id === 'fam-c5' && profile.focusStage && profile.focusStage !== 'all'
      ? (chosen.courses || []).find(c => c.id === profile.focusStage)
      : null;
    const target = focusedCourse
      ? (focusedCourse.lessons || [])
      : (chosen?.courses || []).flatMap(c => c.lessons || []);
    const assessed = new Set(window.FamAcademyBridge?.progress?.selfAssessed || []);
    const ready = item => (item.prerequisites || []).every(id => completed.has(id) || assessed.has(id));
    const next = target.find(l => !completed.has(l.id) && l.blueprint && ready(l))
      || target.find(l => !completed.has(l.id) && l.blueprint)
      || all.find(l => !completed.has(l.id) && l.blueprint && ready(l));
    const doneAll = all.filter(l => completed.has(l.id)).length;
    const doneTarget = target.filter(l => completed.has(l.id)).length;
    const pctTarget = target.length ? Math.round(doneTarget / target.length * 100) : 0;
    const user = window.FamAcademyBridge?.user?.username || '';
    const greeting = user && !window.FamAcademyBridge?.offline ? `سلام ${esc(user)}؛ ` : '';
    const level = ({ beginner: 'سطح پایه', intermediate: 'سطح میانی', advanced: 'سطح پیشرفته' })[profile.level] || 'مسیر منعطف';
    const styleId = getActiveStyleId();
    const heroCtx = { styleId, user, greeting, chosen, level, all, next, doneAll, pctTarget, profile, paths, completed, onOpenLesson };
    const nodes = target.slice(0, 6);
    const missionRec = loadMissionRecord();
    const missionsState = missionRec.done;
    const cliCount = Math.min(3, missionRec.cliCount || 0);
    const dailyMissions = [
      { id: 'study-one', title: 'مطالعه حداقل ۱ درس و مرور بخش‌های کلیدی', badge: missionsState['study-one'] ? 'ثبت خودکار ✓' : '۲۰ دقیقه' },
      { id: 'cli-practice', title: 'اجرای حداقل ۳ فرمان متمایز در شبیه‌ساز CLI', badge: missionsState['cli-practice'] ? '۳/۳ ✓' : `${cliCount.toLocaleString('fa-IR')}/۳ عملی` },
      { id: 'quiz-check', title: 'پاسخ‌دهی به آزمون ۱۲سؤالی یک درس و بررسی نکات', badge: missionsState['quiz-check'] ? 'ثبت خودکار ✓' : 'ارزیابی' }
    ];

    container.innerHTML = `
      <div class="fa-dashboard journey-dashboard reference-home">
        ${renderStyleHeroHtml(heroCtx)}

        <section class="home-missions-grid">
          <article class="mission-card">
            <span class="journey-kicker">DAILY MISSIONS</span>
            <h2 style="margin:4px 0 2px;font-size:18px">مأموریت‌های مطالعه امروز</h2>
            <p style="margin:0;font-size:12.5px;color:var(--muted)">با مطالعه درس، اجرای ۳ فرمان CLI و ثبت آزمون به‌صورت خودکار تیک می‌خورند (قابل ویرایش دستی)</p>
            <div class="mission-list">
              ${dailyMissions.map(m => `
                <label class="mission-item ${missionsState[m.id] ? 'is-done' : ''}">
                  <input type="checkbox" data-mission-id="${esc(m.id)}" ${missionsState[m.id] ? 'checked' : ''}>
                  <span><strong>${esc(m.title)}</strong></span>
                  <small>${esc(m.badge)}</small>
                </label>`).join('')}
            </div>
          </article>
          <aside class="reference-summary">
            <span class="journey-kicker">YOUR PROGRESS</span>
            <h3>پیشرفت مسیر فعلی</h3>
            <div class="reference-ring" style="--progress:${pctTarget}%"><span><strong>${pctTarget}٪</strong><small>تکمیل مسیر</small></span></div>
            <p>${doneTarget.toLocaleString('fa-IR')} از ${target.length.toLocaleString('fa-IR')} درس تکمیل‌شده</p>
            <button class="journey-link" data-journey-action="progress" type="button">مشاهده آمار کامل ←</button>
          </aside>
        </section>

        <section class="reference-track">
          <div class="journey-heading">
            <div><h2>نمای سریع مسیر یادگیری</h2><p>${esc(focusedCourse ? focusedCourse.title : (chosen?.title || ''))}</p></div>
            <button class="journey-link" data-journey-path="${esc(chosen?.id || '')}" type="button">مشاهده تمام درس‌ها ←</button>
          </div>
          <div class="journey-track" aria-label="نمایی از مسیر یادگیری">
            ${nodes.map(l => `
              <button class="journey-node ${completed.has(l.id) ? 'is-done' : next?.id === l.id ? 'is-current' : ''}" data-journey-lesson="${esc(l.id)}" type="button">
                <span class="journey-node-dot">${completed.has(l.id) ? '✓' : lessonIcon(l.id)}</span>
                <strong>${esc(l.title)}</strong>
                <small>${completed.has(l.id) ? 'تکمیل‌شده' : next?.id === l.id ? 'گام پیشنهادی' : ready(l) ? 'آماده مطالعه' : 'پیش‌نیاز دارد'}</small>
              </button>`).join('')}
          </div>
        </section>

        <section class="reference-cards">
          <article class="reference-next">
            <span class="journey-kicker">UP NEXT</span>
            <h2>درس پیشنهادی بعدی</h2>
            ${next ? `
              <div class="reference-next-content">
                <span class="reference-topic-icon">⌘</span>
                <div>
                  <h3>${esc(next.title)}</h3>
                  <p>مطالعه درس همراه با فهرست بخش‌ها، یادداشت شخصی، شبیه‌ساز CLI و آزمون ۱۲سؤالی.</p>
                  <button class="journey-primary small" data-journey-lesson="${esc(next.id)}" type="button">شروع درس ←</button>
                </div>
              </div>` : '<p>تمام درس‌های آماده این مسیر تکمیل شده‌اند.</p>'}
          </article>
          <article class="reference-plan">
            <span class="journey-kicker">YOUR ROUTINE</span>
            <h2>برنامه مطالعه</h2>
            <p>هدف روزانه تنظیم‌شده</p>
            <div class="reference-plan-number">${Number(profile.minutesPerDay) || 45} <small>دقیقه</small></div>
            <p>${Number(profile.daysPerWeek) || 5} روز در هفته</p>
            <button class="journey-link" data-journey-action="profile" type="button">ویرایش برنامه ←</button>
          </article>
        </section>

        <section class="journey-paths">
          <div class="journey-heading"><div><h2>دانشکده‌ها و مسیرهای آموزشی</h2><p>انتخاب مسیر برای مشاهده نقشه پیش‌نیازها و فهرست کامل درس‌ها</p></div></div>
          <div class="journey-path-grid">
            ${paths.map((p, i) => {
              const prog = calcPathProgress(p, completed);
              return `
                <article class="journey-path">
                  <span class="journey-path-mark">${i ? '⚡' : '◈'}</span>
                  <div>
                    <small>${esc(p.code)} · ${esc(p.level)}</small>
                    <h3>${esc(p.title)}</h3>
                    <p>${prog.done.toLocaleString('fa-IR')} از ${prog.total.toLocaleString('fa-IR')} درس تکمیل‌شده (${prog.pct}٪)</p>
                    <div class="fa-progress" style="margin-top:8px"><span style="width:${prog.pct}%"></span></div>
                  </div>
                  <button class="journey-link" data-open-path="${esc(p.id)}" type="button">نقشه مسیر ←</button>
                </article>`;
            }).join('')}
          </div>
        </section>
      </div>`;

    container.querySelectorAll('[data-mission-id]').forEach(cb => {
      cb.addEventListener('change', () => {
        missionsState[cb.dataset.missionId] = cb.checked;
        saveDailyMissions(missionsState);
        cb.closest('.mission-item')?.classList.toggle('is-done', cb.checked);
      });
    });
    container.querySelectorAll('[data-open-path], [data-journey-path]').forEach(btn => {
      btn.onclick = () => {
        const path = paths.find(p => p.id === (btn.dataset.openPath || btn.dataset.journeyPath));
        if (path) renderPathRoadmap(container, path, () => renderDashboard(container, catalog, onOpenLesson), onOpenLesson, catalog);
      };
    });
    container.querySelectorAll('[data-journey-lesson]').forEach(btn => {
      btn.onclick = () => {
        const lesson = all.find(l => l.id === btn.dataset.journeyLesson);
        if (lesson?.blueprint) onOpenLesson(lesson.blueprint);
      };
    });
    container.querySelectorAll('[data-journey-action]').forEach(btn => {
      btn.onclick = () => {
        if (btn.dataset.journeyAction === 'profile') window.FamJourney?.openProfile();
        else location.hash = '#/progress';
      };
    });
    const continueBtn = container.querySelector('#fa-continue');
    if (continueBtn && next) continueBtn.onclick = () => onOpenLesson(next.blueprint);
    const labBtn = container.querySelector('#fa-open-lab');
    if (labBtn) labBtn.onclick = () => { location.hash = '#/lab'; };
    wireStyleHeroInteractions(container, heroCtx);
  }

  function renderPathRoadmap(container, path, onBack, onOpenLesson, catalog) {
    if (typeof window.dispatchEvent === 'function') {
      window.dispatchEvent(new CustomEvent('fam-view-changed', { detail: { view: 'paths', pathId: path?.id } }));
    }
    const completed = getCompletedSet(), prog = calcPathProgress(path, completed);
    let index = 0;
    const allPaths = catalog?.paths || [path];
    const all = allPaths.flatMap(p => (p.courses || []).flatMap(c => c.lessons || []));
    const lessons = (path.courses || []).flatMap(c => c.lessons || []);
    const assessed = new Set(window.FamAcademyBridge?.progress?.selfAssessed || []);
    const ready = l => (l.prerequisites || []).every(id => completed.has(id) || assessed.has(id));
    const next = lessons.find(l => !completed.has(l.id) && ready(l) && l.blueprint) || lessons.find(l => !completed.has(l.id)) || lessons[0];
    const cols = 4, stepX = 228, stepY = 168, rows = Math.ceil(lessons.length / cols), graphWidth = 1040, graphHeight = Math.max(250, rows * stepY + 80);
    const point = i => ({ x: 132 + (i % cols) * stepX, y: 76 + Math.floor(i / cols) * stepY });
    const lines = lessons.flatMap((l, i) => (l.prerequisites || []).map(id => {
      const j = lessons.findIndex(item => item.id === id);
      if (j < 0) return '';
      const a = point(j), b = point(i), mid = (a.x + b.x) / 2;
      return `<path d="M ${a.x} ${a.y} C ${mid} ${a.y}, ${mid} ${b.y}, ${b.x} ${b.y}" class="${completed.has(id) && completed.has(l.id) ? 'edge-done' : ''}"/>`;
    })).join('');

    const graph = `
      <div class="reference-map-scroll" id="fam-map-scroll" tabindex="0" role="region" aria-label="نقشه تعاملی مسیر یادگیری با قابلیت زوم و جابه‌جایی">
        <div class="reference-map-stage" id="fam-map-stage" style="width:${graphWidth}px;height:${graphHeight}px">
          <div class="reference-map-canvas" id="fam-map-canvas" style="width:${graphWidth}px;height:${graphHeight}px">
            <svg class="reference-map-lines" viewBox="0 0 ${graphWidth} ${graphHeight}" aria-hidden="true">${lines}</svg>
            ${lessons.map((l, i) => {
              const p = point(i), done = completed.has(l.id);
              return `<button class="reference-map-node ${done ? 'is-done' : l.id === next?.id ? 'is-current' : ''}" style="left:${p.x}px;top:${p.y}px" data-map-node="${esc(l.id)}" aria-label="${esc(l.title)}" type="button"><span class="reference-map-dot">${done ? '✓' : lessonIcon(l.id)}</span><strong>${esc(l.title)}</strong><small>${done ? 'تکمیل‌شده' : ready(l) ? 'آماده مطالعه' : 'پیش‌نیاز دارد'}</small></button>`;
            }).join('')}
          </div>
        </div>
      </div>`;

    container.innerHTML = `
      <div class="fa-dashboard reference-roadmap">
        <div style="display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap">
          <button id="fa-catalog-back" class="fa-action" type="button">← بازگشت به داشبورد</button>
          <div class="roadmap-path-tabs" role="tablist" aria-label="تغییر مسیر آموزشی">
            ${allPaths.map(p => `<button type="button" role="tab" aria-selected="${p.id === path.id ? 'true' : 'false'}" class="roadmap-path-tab ${p.id === path.id ? 'active' : ''}" data-switch-path="${esc(p.id)}">${esc(p.title)} (${(p.courses || []).reduce((s, c) => s + (c.lessons || []).length, 0)})</button>`).join('')}
          </div>
        </div>
        <div class="reference-roadmap-heading" data-path-code="${esc(path.id)}">
          <div class="reference-roadmap-head-copy">
            <span class="journey-kicker">LEARNING ROADMAP · ${esc(path.code)}</span>
            <h1>${esc(path.title)}</h1>
            <p>${esc(path.description || '')}</p>
          </div>
          <div class="reference-roadmap-head-metrics">
            <span><b>${prog.total.toLocaleString('fa-IR')}</b><small>درس عملی</small></span>
            <span><b>${prog.pct.toLocaleString('fa-IR')}٪</b><small>پیشرفت شما</small></span>
          </div>
        </div>
        <div class="reference-roadmap-layout">
          <section class="reference-map-main">
            <div class="reference-map-toolbar">
              <div class="reference-map-legend"><span><i class="done"></i> تکمیل‌شده</span><span><i class="current"></i> گام پیشنهادی</span><span><i></i> سایر درس‌ها</span></div>
              <div class="reference-map-zoom-controls" role="group" aria-label="کنترل بزرگ‌نمایی نقشه مسیر">
                <button type="button" class="map-zoom-btn" id="fam-map-zoom-out" title="کوچک‌نمایی" aria-label="کوچک‌نمایی نقشه">−</button>
                <button type="button" class="map-zoom-btn is-readout" id="fam-map-zoom-reset" title="بازنشانی بزرگ‌نمایی به ۱۰۰٪" aria-label="بازنشانی بزرگ‌نمایی"><output id="fam-map-zoom-val" aria-live="polite">100%</output></button>
                <button type="button" class="map-zoom-btn" id="fam-map-zoom-in" title="بزرگ‌نمایی" aria-label="بزرگ‌نمایی نقشه">+</button>
                <button type="button" class="map-zoom-btn is-text" id="fam-map-zoom-fit" title="نمایش کامل عرض نقشه">⊡ نمای کلی</button>
                <button type="button" class="map-zoom-btn is-text" id="fam-map-focus-next" title="رفتن به گام بعدی">◎ گام بعدی</button>
                <button type="button" class="map-zoom-btn is-text" id="fam-map-expand" aria-pressed="false" title="تغییر ارتفاع کادر نقشه">⤢ بزرگ‌تر</button>
              </div>
            </div>
            ${graph}
            <div class="reference-map-hint">برای بزرگ‌نمایی از دکمه‌های بالا یا <kbd>Ctrl + اسکرول</kbd> استفاده کنید و با کشیدن (Drag) روی نقشه جابه‌جا شوید.</div>
            <div class="reference-map-summary">
              <span>◷ <b>${Number(path.estimatedHours) || 0} ساعت</b><small>مدت تقریبی مسیر</small></span>
              <span>⌁ <b>${prog.pct}٪</b><small>پیشرفت کل مسیر</small></span>
              <span>◎ <b>${prog.done} از ${prog.total}</b><small>درس تکمیل‌شده</small></span>
            </div>
          </section>
          <aside class="reference-map-detail" aria-live="polite"></aside>
        </div>
        <h2 class="reference-course-title" style="margin:6px 0 0">همه درس‌های این مسیر</h2>
        ${(path.courses || []).map(course => {
          const cp = calcCourseProgress(course, completed);
          return `<section class="fa-course">
            <div class="fa-course-head"><h3>${esc(course.title)}</h3><small>${cp.done}/${cp.total} درس · ${cp.pct}٪ تکمیل</small></div>
            <div class="fa-lesson-list">
              ${(course.lessons || []).map(lesson => {
                const isDone = completed.has(lesson.id), n = ++index;
                const prereq = Array.isArray(lesson.prerequisites) && lesson.prerequisites.length ? 'پیش‌نیاز: ' + lesson.prerequisites.length + ' مبحث' : 'بدون پیش‌نیاز';
                return `<div class="fa-lesson-row">
                  <span class="fa-lesson-num">${String(n).padStart(2, '0')}</span>
                  <div class="fa-lesson-info"><strong>${esc(lesson.title)}</strong><small>${esc(prereq)} · ${isDone ? '<span class="fa-complete">تکمیل‌شده</span>' : 'آماده یادگیری'}</small></div>
                  ${lesson.blueprint ? `<button class="fa-action primary" data-open-blueprint="${esc(lesson.blueprint)}" type="button">شروع درس ←</button>` : `<button class="fa-action" data-open-unready="${esc(lesson.id)}" data-course-title="${esc(course.title)}" type="button">مشاهده سرفصل</button>`}
                </div>`;
              }).join('')}
            </div>
          </section>`;
        }).join('')}
      </div>`;

    container.querySelectorAll('[data-switch-path]').forEach(btn => {
      btn.onclick = () => {
        const nextPath = allPaths.find(p => p.id === btn.dataset.switchPath);
        if (nextPath && nextPath.id !== path.id) renderPathRoadmap(container, nextPath, onBack, onOpenLesson, catalog);
      };
    });

    const detail = container.querySelector('.reference-map-detail');
    const showDetail = lesson => {
      if (!lesson) { detail.textContent = 'درسی در این مسیر ثبت نشده است.'; return; }
      const prerequisites = (lesson.prerequisites || []).map(id => all.find(l => l.id === id)).filter(Boolean);
      const done = completed.has(lesson.id);
      detail.innerHTML = `<span class="journey-kicker">LESSON DETAILS</span><div class="reference-detail-icon">⌘</div><h2>${esc(lesson.title)}</h2><span class="reference-detail-status">${done ? 'تکمیل‌شده' : ready(lesson) ? 'آماده مطالعه' : 'پیش‌نیاز دارد'}</span><div class="fa-progress"><span style="width:${done ? 100 : 0}%"></span></div><div class="reference-detail-block"><h3>درباره این درس</h3><p>${esc(lesson.summary || lesson.description || 'محتوای آموزشی و تمرین‌های مرتبط با این مبحث.')}</p></div><div class="reference-detail-block"><h3>پیش‌نیازها</h3>${prerequisites.length ? prerequisites.map(l => `<div class="reference-prereq"><span>${esc(l.title)}</span><b>${completed.has(l.id) ? '✓' : assessed.has(l.id) ? 'خودارزیابی' : '○'}</b></div>`).join('') : '<p>پیش‌نیازی ثبت نشده است.</p>'}</div><button class="journey-primary reference-detail-open" type="button">${lesson.blueprint ? 'شروع درس ←' : 'مشاهده سرفصل ←'}</button>`;
      detail.querySelector('button').onclick = () => {
        if (lesson.blueprint) onOpenLesson(lesson.blueprint);
        else if (window.FamLessonEngine?.renderUnreadyLesson) window.FamLessonEngine.renderUnreadyLesson(container, { ...lesson, track: path.code }, { catalog, onNavigate: onOpenLesson, onBackToCatalog: onBack });
      };
      container.querySelectorAll('[data-map-node]').forEach(button => button.setAttribute('aria-pressed', String(button.dataset.mapNode === lesson.id)));
    };
    container.querySelectorAll('[data-map-node]').forEach(button => button.onclick = () => showDetail(lessons.find(l => l.id === button.dataset.mapNode)));
    showDetail(next);

    // Interactive Roadmap Zoom, Fit, Focus & Drag-to-Pan Engine
    const mapScroll = container.querySelector('#fam-map-scroll');
    const mapStage = container.querySelector('#fam-map-stage');
    const mapCanvas = container.querySelector('#fam-map-canvas');
    const zoomValEl = container.querySelector('#fam-map-zoom-val');
    const zoomOutBtn = container.querySelector('#fam-map-zoom-out');
    const zoomInBtn = container.querySelector('#fam-map-zoom-in');
    const zoomResetBtn = container.querySelector('#fam-map-zoom-reset');
    const zoomFitBtn = container.querySelector('#fam-map-zoom-fit');
    const focusNextBtn = container.querySelector('#fam-map-focus-next');
    const expandBtn = container.querySelector('#fam-map-expand');
    const ZOOM_MIN = 0.45, ZOOM_MAX = 1.6, ZOOM_STEP = 0.15;
    let currentZoom = 1;

    const applyZoom = (nextZoom, anchorRatioX = null, anchorRatioY = null) => {
      const clamped = Math.max(ZOOM_MIN, Math.min(ZOOM_MAX, Math.round(nextZoom * 100) / 100));
      const prevZoom = currentZoom;
      currentZoom = clamped;
      if (mapStage && mapCanvas) {
        mapStage.style.width = `${Math.round(graphWidth * currentZoom)}px`;
        mapStage.style.height = `${Math.round(graphHeight * currentZoom)}px`;
        mapCanvas.style.transform = `scale(${currentZoom})`;
        mapCanvas.dataset.zoom = String(currentZoom);
      }
      if (zoomValEl) zoomValEl.textContent = `${Math.round(currentZoom * 100)}%`;
      if (zoomOutBtn) zoomOutBtn.disabled = currentZoom <= ZOOM_MIN + 0.001;
      if (zoomInBtn) zoomInBtn.disabled = currentZoom >= ZOOM_MAX - 0.001;
      if (mapScroll && prevZoom && anchorRatioX !== null && anchorRatioY !== null) {
        mapScroll.scrollLeft = Math.max(0, anchorRatioX * graphWidth * currentZoom - mapScroll.clientWidth / 2);
        mapScroll.scrollTop = Math.max(0, anchorRatioY * graphHeight * currentZoom - mapScroll.clientHeight / 2);
      }
    };

    const fitMapToViewport = () => {
      const avail = (mapScroll?.clientWidth || 720) - 24;
      const ratio = avail > 120 ? Math.min(1, Math.max(ZOOM_MIN, avail / graphWidth)) : 0.72;
      applyZoom(ratio);
      if (mapScroll) { mapScroll.scrollLeft = 0; mapScroll.scrollTop = 0; }
    };

    const focusOnNextNode = () => {
      if (!mapScroll || !next) return;
      const idx = lessons.findIndex(l => l.id === next.id);
      if (idx < 0) return;
      const pt = point(idx);
      const targetLeft = Math.max(0, pt.x * currentZoom - mapScroll.clientWidth / 2);
      const targetTop = Math.max(0, pt.y * currentZoom - mapScroll.clientHeight / 2);
      mapScroll.scrollLeft = targetLeft;
      mapScroll.scrollTop = targetTop;
      showDetail(next);
    };

    if (zoomOutBtn) zoomOutBtn.onclick = () => applyZoom(currentZoom - ZOOM_STEP);
    if (zoomInBtn) zoomInBtn.onclick = () => applyZoom(currentZoom + ZOOM_STEP);
    if (zoomResetBtn) zoomResetBtn.onclick = () => applyZoom(1);
    if (zoomFitBtn) zoomFitBtn.onclick = fitMapToViewport;
    if (focusNextBtn) focusNextBtn.onclick = focusOnNextNode;
    if (expandBtn && mapScroll) {
      expandBtn.onclick = () => {
        const expanded = mapScroll.classList.toggle('is-expanded');
        expandBtn.setAttribute('aria-pressed', String(expanded));
        expandBtn.textContent = expanded ? '⤡ معمولی' : '⤢ بزرگ‌تر';
      };
    }
    if (mapScroll) {
      mapScroll.addEventListener('wheel', e => {
        if (!e.ctrlKey && !e.metaKey) return;
        e.preventDefault();
        const delta = e.deltaY < 0 ? 0.1 : -0.1;
        applyZoom(currentZoom + delta);
      }, { passive: false });

      let panning = false, startX = 0, startY = 0, startLeft = 0, startTop = 0;
      mapScroll.addEventListener('pointerdown', e => {
        if (e.button !== 0 || e.target.closest('.reference-map-node')) return;
        panning = true;
        startX = e.clientX; startY = e.clientY;
        startLeft = mapScroll.scrollLeft; startTop = mapScroll.scrollTop;
        mapScroll.classList.add('is-panning');
      });
      mapScroll.addEventListener('pointermove', e => {
        if (!panning) return;
        mapScroll.scrollLeft = startLeft - (e.clientX - startX);
        mapScroll.scrollTop = startTop - (e.clientY - startY);
      });
      const stopPan = () => { panning = false; mapScroll.classList.remove('is-panning'); };
      mapScroll.addEventListener('pointerup', stopPan);
      mapScroll.addEventListener('pointercancel', stopPan);
      mapScroll.addEventListener('pointerleave', stopPan);
    }
    // Auto-fit nicely on narrow screens (tablets/phones) so nodes aren't cut off
    if (typeof window !== 'undefined' && window.innerWidth > 0 && window.innerWidth <= 820) {
      fitMapToViewport();
    } else {
      applyZoom(1);
    }

    container.querySelector('#fa-catalog-back').onclick = onBack;
    container.querySelectorAll('[data-open-blueprint]').forEach(btn => btn.onclick = () => onOpenLesson(btn.dataset.openBlueprint));
    container.querySelectorAll('[data-open-unready]').forEach(btn => {
      btn.onclick = () => {
        const lesson = (path.courses.find(c => c.title === btn.dataset.courseTitle)?.lessons || []).find(l => l.id === btn.dataset.openUnready);
        if (lesson && window.FamLessonEngine?.renderUnreadyLesson) {
          window.FamLessonEngine.renderUnreadyLesson(container, { ...lesson, track: path.code, courseTitle: btn.dataset.courseTitle }, { catalog, onNavigate: onOpenLesson, onBackToCatalog: onBack });
        }
      };
    });
  }

  function renderLabWorkbench(container, catalog, onOpenLesson) {
    const sim = window.FamAcademySimulator;
    const all = (catalog?.paths || []).flatMap(p =>
      (p.courses || []).flatMap(c =>
        (c.lessons || []).map(l => ({ ...l, pathId: p.id, pathCode: p.code, courseTitle: c.title }))
      )
    );
    const hasExact = id => Boolean(sim && typeof sim.scenarioForLesson === 'function' && sim.scenarioForLesson(id)?.matchType === 'exact');
    const exactCount = all.filter(l => hasExact(l.id)).length;
    const totalSimCmds = Number(sim?.commandCount || 0) + 10;
    let activeFilter = 'exact';
    let query = '';
    let selected = all.find(l => l.id === 'adv_bgp') || all.find(l => hasExact(l.id)) || all[0];

    container.innerHTML = `
      <div class="lab-workbench">
        <header class="lab-workbench-head">
          <div>
            <span class="journey-kicker">INTERACTIVE CLI WORKBENCH</span>
            <h1>آزمایشگاه مستقل و شبیه‌ساز CLI</h1>
            <p>تمرین مستقیم روی ${totalSimCmds.toLocaleString('fa-IR')} فرمان آموزشی بدون خروجی جعلی — ${exactCount.toLocaleString('fa-IR')} سناریوی اختصاصی درس + ${(all.length - exactCount).toLocaleString('fa-IR')} سناریوی پایه مسیر (شبیه‌ساز آموزشی مرورگر؛ بدون اتصال به تجهیز واقعی).</p>
          </div>
          <button class="btn" id="lab-back-home" type="button">← بازگشت به داشبورد</button>
        </header>
        <div class="lab-workbench-grid">
          <aside class="lab-picker-card">
            <input type="search" id="lab-search-input" class="lab-search-input" placeholder="جست‌وجوی درس یا موضوع (مثلاً BGP، OSPF، Terraform)...">
            <div class="lab-filter-row" role="group" aria-label="فیلتر سناریوها">
              <button type="button" class="lab-filter-btn active" data-lab-filter="exact">سناریوهای اختصاصی (${exactCount})</button>
              <button type="button" class="lab-filter-btn" data-lab-filter="all">همه (${all.length})</button>
              <button type="button" class="lab-filter-btn" data-lab-filter="fam-automation">Automation</button>
            </div>
            <div class="lab-scenario-list" id="lab-scenario-list"></div>
          </aside>
          <section class="lab-terminal-stage">
            <div id="lab-stage-head" style="display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;margin-bottom:14px"></div>
            <div id="lab-sim-mount"></div>
          </section>
        </div>
      </div>`;

    container.querySelector('#lab-back-home').onclick = () => { location.hash = '#/dashboard'; };
    const listEl = container.querySelector('#lab-scenario-list');
    const stageHead = container.querySelector('#lab-stage-head');
    const mountEl = container.querySelector('#lab-sim-mount');

    const mountSelected = () => {
      if (!selected) return;
      const isExact = hasExact(selected.id);
      stageHead.innerHTML = `
        <div>
          <span class="journey-kicker">${esc(selected.pathCode)} · ${isExact ? 'سناریوی اختصاصی درس' : 'سناریوی پایه مسیر'}</span>
          <h2 style="margin:2px 0 0;font-size:18px">${esc(selected.title)}</h2>
        </div>
        ${selected.blueprint ? '<button type="button" class="journey-link" id="lab-open-lesson">مطالعه متن کامل این درس ←</button>' : ''}`;
      const openBtn = stageHead.querySelector('#lab-open-lesson');
      if (openBtn) openBtn.onclick = () => onOpenLesson(selected.blueprint);
      mountEl.replaceChildren();
      if (sim && typeof sim.mount === 'function') {
        sim.mount(mountEl, { lessonId: selected.id, track: selected.pathCode, title: selected.title });
      } else {
        mountEl.textContent = 'ماژول شبیه‌ساز بارگذاری نشده است.';
      }
    };

    const renderList = () => {
      const q = normSearch(query);
      const filtered = all.filter(l => {
        if (activeFilter === 'exact' && !hasExact(l.id)) return false;
        if (activeFilter === 'fam-automation' && l.pathId !== 'fam-automation') return false;
        if (q && !(normSearch(l.title).includes(q) || normSearch(l.id).includes(q) || normSearch(l.courseTitle || '').includes(q))) return false;
        return true;
      });
      listEl.replaceChildren();
      if (!filtered.length) {
        const empty = document.createElement('div');
        empty.style.cssText = 'padding:12px;color:var(--muted);font-size:13px';
        empty.textContent = 'سناریویی با این فیلتر یافت نشد.';
        listEl.appendChild(empty);
        return;
      }
      for (const l of filtered) {
        const btn = document.createElement('button');
        btn.type = 'button';
        btn.className = 'lab-scenario-item' + (selected && selected.id === l.id ? ' active' : '');
        const title = document.createElement('strong');
        title.textContent = l.title;
        const meta = document.createElement('small');
        meta.textContent = `${l.id} · ${hasExact(l.id) ? 'سناریوی اختصاصی' : 'سناریوی پایه مسیر'}`;
        btn.append(title, meta);
        btn.onclick = () => {
          selected = l;
          renderList();
          mountSelected();
        };
        listEl.appendChild(btn);
      }
    };

    container.querySelector('#lab-search-input').addEventListener('input', e => {
      query = e.target.value || '';
      renderList();
    });
    container.querySelectorAll('[data-lab-filter]').forEach(btn => {
      btn.onclick = () => {
        activeFilter = btn.dataset.labFilter;
        container.querySelectorAll('[data-lab-filter]').forEach(b => b.classList.toggle('active', b === btn));
        renderList();
      };
    });

    renderList();
    mountSelected();
  }

  function renderCoverageView(container, catalog, onOpenLesson) {
    const sim = window.FamAcademySimulator;
    const cmds = sim && typeof sim.getSupportedCommands === 'function' ? sim.getSupportedCommands() : [];
    const statefulCmds = [
      { cmd: 'configure terminal', cat: 'Stateful Config', note: 'ورود به حالت پیکربندی سراسری (config)#' },
      { cmd: 'hostname <NAME>', cat: 'Stateful Config', note: 'تغییر نام دستگاه و انعکاس در running-config' },
      { cmd: 'vlan <1-4094>', cat: 'Stateful Config', note: 'ساخت VLAN جدید و نمایش در show vlan brief' },
      { cmd: 'interface <name>', cat: 'Stateful Config', note: 'انتخاب اینترفیس و ورود به (config-if)#' },
      { cmd: 'ip address <IPv4> <MASK>', cat: 'Stateful Config', note: 'تنظیم IPv4 و انعکاس در show ip interface brief' },
      { cmd: 'no shutdown / shutdown', cat: 'Stateful Config', note: 'فعال/غیرفعال‌سازی وضعیت لینک اینترفیس' },
      { cmd: 'switchport mode access|trunk', cat: 'Stateful Config', note: 'تعیین حالت پورت لایه ۲' },
      { cmd: 'switchport access vlan <1-4094>', cat: 'Stateful Config', note: 'تخصیص VLAN دسترسی و ثبت در جدول VLAN' },
      { cmd: 'switchport voice vlan <1-4094>', cat: 'Stateful Config', note: 'تخصیص VLAN صوتی به پورت' },
      { cmd: 'do <show ...>', cat: 'Stateful Config', note: 'اجرای فرمان‌های show بدون خروج از حالت config' }
    ];
    const classify = c => {
      const s = c.toLowerCase();
      if (/^(terraform|ansible|git|python|pip|yamllint|curl|ssh|openssl|nso_cli|ip -br|ss )/.test(s) || /netconf|restconf|yang/.test(s)) return 'Automation & Linux';
      if (/ospf|eigrp|bgp|route|cef|vrf|bfd|mroute|rpf|protocols/.test(s)) return 'Routing & L3';
      if (/vlan|trunk|mac|spanning|etherchannel|vpc|fex|cdp|lldp|interfaces status/.test(s)) return 'Switching & L2';
      if (/sdwan|dmvpn|crypto|acl|access-lists|auth|aaa|cts|ssh|policy-map|ntp|nat|dhcp/.test(s)) return 'Security, QoS & WAN';
      return 'Core IOS & Platform';
    };
    const allItems = [
      ...statefulCmds,
      ...cmds.map(c => ({ cmd: c, cat: classify(c), note: 'خروجی مرجع آموزشی (Mock)' }))
    ];
    const categories = ['همه', 'Stateful Config', 'Switching & L2', 'Routing & L3', 'Security, QoS & WAN', 'Automation & Linux', 'Core IOS & Platform'];
    let activeCat = 'همه';
    let query = '';

    container.innerHTML = `
      <div class="coverage-view">
        <div class="journey-progress-head">
          <div>
            <span class="journey-kicker">CLI COMMAND COVERAGE</span>
            <h1>پوشش فرمان‌های IOS و NetDevOps</h1>
            <p>فهرست کامل ${(cmds.length + statefulCmds.length).toLocaleString('fa-IR')} فرمان پشتیبانی‌شده در شبیه‌ساز آموزشی (شامل ${statefulCmds.length.toLocaleString('fa-IR')} فرمان پیکربندی Stateful و ${cmds.length.toLocaleString('fa-IR')} فرمان نمایشی و ابزار NetOps).</p>
          </div>
          <button type="button" class="journey-primary small" id="cov-go-lab">تمرین در آزمایشگاه CLI ←</button>
        </div>
        <div class="coverage-toolbar">
          <input type="search" id="cov-search" class="coverage-search" placeholder="جست‌وجوی فرمان (مثلاً ospf، vlan، bgp، ip address، terraform)…">
          <div class="roadmap-path-tabs" id="cov-tabs" role="tablist" aria-label="فیلتر دسته فرمان‌ها">
            ${categories.map(cat => `<button type="button" role="tab" aria-selected="${cat === activeCat ? 'true' : 'false'}" class="roadmap-path-tab ${cat === activeCat ? 'active' : ''}" data-cov-cat="${esc(cat)}">${esc(cat)}</button>`).join('')}
          </div>
        </div>
        <div class="coverage-grid" id="cov-grid"></div>
      </div>`;

    const grid = container.querySelector('#cov-grid');
    const renderGrid = () => {
      const q = normSearch(query);
      const filtered = allItems.filter(it => {
        if (activeCat !== 'همه' && it.cat !== activeCat) return false;
        if (q && !(normSearch(it.cmd).includes(q) || normSearch(it.cat).includes(q) || normSearch(it.note).includes(q))) return false;
        return true;
      });
      if (!filtered.length) {
        grid.innerHTML = '<div class="journey-empty">فرمانی با این فیلتر پیدا نشد.</div>';
        return;
      }
      grid.innerHTML = filtered.map(it => `
        <article class="coverage-cmd-card">
          <code>${esc(it.cmd)}</code>
          <div class="coverage-cmd-meta"><span>${esc(it.cat)}</span><span>${esc(it.note)}</span></div>
        </article>`).join('');
    };

    container.querySelector('#cov-go-lab').onclick = () => { location.hash = '#/lab'; };
    container.querySelector('#cov-search').addEventListener('input', e => { query = e.target.value || ''; renderGrid(); });
    container.querySelectorAll('[data-cov-cat]').forEach(btn => {
      btn.onclick = () => {
        activeCat = btn.dataset.covCat;
        container.querySelectorAll('[data-cov-cat]').forEach(b => {
          b.classList.toggle('active', b === btn);
          b.setAttribute('aria-selected', b === btn ? 'true' : 'false');
        });
        renderGrid();
      };
    });
    renderGrid();
  }

  window.FamAcademyCatalog = { getCompletedSet, calcCourseProgress, calcPathProgress, renderDashboard, renderPathRoadmap, renderLabWorkbench, renderCoverageView };
})();
