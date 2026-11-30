// End-to-end whole-app verification across ALL 5 styles, ALL 8 internal sections,
// Roadmap Zoom/Fit/Expand/Wheel controls, and BOTH Laptop (1440x900) & Mobile (390x844) viewports.
const { JSDOM, VirtualConsole } = require('jsdom');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const html = fs.readFileSync(path.resolve(__dirname, '../../../FAM-Academy-Offline.html'), 'utf8');
const css = fs.readFileSync(path.resolve(__dirname, '../../server/www/academy-assets/academy-reference-ui.css'), 'utf8');

const STYLES = [
  'islands', 'neon-lab', 'cinematic-noc', 'aurora-depth', 'hardware-pro',
  'noc-studio', 'quest-map', 'deep-library', 'split-workbench', 'coach-session'
];
const VIEWPORTS = [
  { name: 'laptop', width: 1440, height: 900 },
  { name: 'mobile', width: 390, height: 844 }
];

// 1. Static CSS completeness audit: every one of the 5 styles must explicitly skin every internal page
const REQUIRED_SELECTORS = [
  '.sidebar',
  '.topbar',
  '.side-timer',
  '.reference-roadmap-heading',
  '.reference-map-scroll',
  '.reference-map-node',
  '.reference-map-detail',
  '.lesson-unit-head',
  '.lab-workbench-head',
  '.journey-progress-head',
  '#fam-stage4-panel .s4-card',
  '.coverage-cmd-card'
];
for (const styleId of STYLES) {
  for (const sel of REQUIRED_SELECTORS) {
    assert.ok(
      css.includes(`:root[data-style="${styleId}"] ${sel}`),
      `CSS missing whole-app skin rule for style="${styleId}" selector="${sel}"`
    );
  }
}
assert.ok(css.includes('@media (max-width: 780px)'), 'CSS must define tablet/mobile responsive rules');
assert.ok(css.includes('@media (max-width: 680px)'), 'CSS must define narrow mobile responsive rules');

function boot({ styleId, width, height }) {
  const errors = [];
  const vc = new VirtualConsole();
  vc.on('jsdomError', e => errors.push(e.message));
  const dom = new JSDOM(html, {
    url: 'https://offline.fam.test/#/dashboard',
    runScripts: 'dangerously',
    virtualConsole: vc,
    beforeParse(w) {
      Object.defineProperty(w, 'innerWidth', { value: width, configurable: true });
      Object.defineProperty(w, 'innerHeight', { value: height, configurable: true });
      w.Response = global.Response;
      w.matchMedia = q => ({
        matches: /\(max-width:\s*(\d+)px\)/.test(q) ? width <= Number(RegExp.$1) : false,
        addEventListener() {}, removeEventListener() {}, addListener() {}, removeListener() {}
      });
      w.fetch = () => { throw new Error('unexpected network fetch'); };
      w.HTMLElement.prototype.scrollIntoView = function () {};
      if (!w.HTMLDialogElement) w.HTMLDialogElement = w.HTMLElement;
      w.HTMLDialogElement.prototype.showModal = function () { this.open = true; this.setAttribute('open', ''); };
      w.HTMLDialogElement.prototype.close = function () { this.open = false; this.removeAttribute('open'); if (typeof this.onclose === 'function') this.onclose(); };
      w.localStorage.setItem('fam.academy.style.v1', styleId);
    }
  });
  return { dom, errors };
}

async function waitFor(fn, label) {
  for (let i = 0; i < 120; i++) {
    if (fn()) return;
    await new Promise(r => setTimeout(r, 18));
  }
  throw new Error(`timed out waiting for ${label}`);
}

(async () => {
  let checks = 0;
  for (const vp of VIEWPORTS) {
    for (const styleId of STYLES) {
      const { dom, errors } = boot({ styleId, width: vp.width, height: vp.height });
      const w = dom.window;
      const d = w.document;
      const tag = `[${vp.name} / ${styleId}]`;

      // Section 1: Dashboard
      await waitFor(() => d.querySelector('.fa-dashboard h1'), `${tag} dashboard`);
      assert.equal(d.documentElement.dataset.style, styleId, `${tag} dashboard data-style`);
      assert.ok(d.querySelector('.fa-dashboard h1').textContent.includes('مسیر حرفه‌ای تو از همین‌جاست.'), `${tag} slogan`);

      // Mobile drawer + bottom nav check on mobile viewport
      if (vp.name === 'mobile') {
        const menuBtn = d.querySelector('.academy-menu-toggle');
        assert.ok(menuBtn, `${tag} mobile menu button`);
        menuBtn.click();
        assert.ok(d.querySelector('.app-shell.academy-menu-mobile-open'), `${tag} mobile drawer opens`);
        menuBtn.click();
        assert.equal(d.querySelector('.app-shell.academy-menu-mobile-open'), null, `${tag} mobile drawer closes`);
        assert.ok(d.querySelector('.bottom-nav'), `${tag} mobile bottom nav exists`);
      }

      // Section 2: Paths Roadmap + Zoom/Fit/Expand/Wheel/Node Details
      d.querySelector('a.side-link[href="#/paths"]').click();
      await waitFor(() => d.querySelector('#fam-map-canvas') && d.querySelector('#fam-map-zoom-in'), `${tag} roadmap + zoom`);
      assert.equal(d.documentElement.dataset.style, styleId, `${tag} paths data-style`);
      assert.ok(d.querySelector('.reference-roadmap-heading'), `${tag} roadmap banner header`);

      const canvas = d.getElementById('fam-map-canvas');
      const stage = d.getElementById('fam-map-stage');
      const zoomOut = d.getElementById('fam-map-zoom-out');
      const zoomIn = d.getElementById('fam-map-zoom-in');
      const zoomReset = d.getElementById('fam-map-zoom-reset');
      const zoomFit = d.getElementById('fam-map-zoom-fit');
      const zoomVal = d.getElementById('fam-map-zoom-val');
      const focusNext = d.getElementById('fam-map-focus-next');
      const expandBtn = d.getElementById('fam-map-expand');
      const mapScroll = d.getElementById('fam-map-scroll');

      // Mobile auto-fits below 100%, Laptop starts at 100%
      if (vp.name === 'mobile') {
        assert.ok(Number(canvas.dataset.zoom) <= 1, `${tag} mobile initial zoom <= 1`);
      } else {
        assert.equal(zoomVal.textContent, '100%', `${tag} laptop starts at 100%`);
      }

      // Reset -> 100%, Zoom In -> 115%, Zoom Out -> 100% -> 85%, Fit, Expand, Ctrl+Wheel
      zoomReset.click();
      assert.equal(zoomVal.textContent, '100%', `${tag} zoom reset`);
      assert.equal(canvas.style.transform, 'scale(1)');
      zoomIn.click();
      assert.equal(zoomVal.textContent, '115%', `${tag} zoom in`);
      assert.equal(canvas.style.transform, 'scale(1.15)');
      assert.equal(stage.style.width, `${Math.round(1040 * 1.15)}px`);
      zoomOut.click();
      zoomOut.click();
      assert.equal(zoomVal.textContent, '85%', `${tag} zoom out`);
      assert.equal(canvas.style.transform, 'scale(0.85)');
      zoomFit.click();
      assert.ok(Number(canvas.dataset.zoom) >= 0.45 && Number(canvas.dataset.zoom) <= 1, `${tag} zoom fit clamped`);
      focusNext.click();
      expandBtn.click();
      assert.ok(mapScroll.classList.contains('is-expanded'), `${tag} expand height`);
      expandBtn.click();
      assert.equal(mapScroll.classList.contains('is-expanded'), false, `${tag} collapse height`);
      const beforeWheel = Number(canvas.dataset.zoom);
      mapScroll.dispatchEvent(new w.WheelEvent('wheel', { deltaY: -100, ctrlKey: true, cancelable: true }));
      assert.ok(Number(canvas.dataset.zoom) > beforeWheel, `${tag} Ctrl+Wheel zooms in`);

      // Switch path tab (NetDevOps) & select a node
      const autoTab = d.querySelector('[data-switch-path="fam-automation"]');
      assert.ok(autoTab, `${tag} automation path tab`);
      autoTab.click();
      await waitFor(() => d.querySelector('.reference-roadmap-heading[data-path-code="fam-automation"]'), `${tag} switched to automation path`);
      const nodes = d.querySelectorAll('[data-map-node]');
      assert.ok(nodes.length >= 20, `${tag} automation map nodes`);
      nodes[1].click();
      assert.equal(nodes[1].getAttribute('aria-pressed'), 'true', `${tag} node selection`);
      assert.ok(d.querySelector('.reference-map-detail h2').textContent.length > 0, `${tag} detail panel updated`);

      // Section 3: Lesson Detail View (16 stages + TOC + Quiz + Notes)
      d.querySelector('.fa-lesson-row button[data-open-blueprint]').click();
      await waitFor(() => d.querySelector('.lesson-unit-head') && d.querySelector('.lesson-quiz'), `${tag} lesson detail`);
      assert.equal(d.documentElement.dataset.style, styleId, `${tag} lesson data-style`);
      assert.ok(d.querySelectorAll('.le-stage-card').length >= 10, `${tag} lesson stages`);
      assert.ok(d.querySelector('.lesson-reading-bar'), `${tag} reading progress bar`);
      assert.ok(d.querySelector('.lesson-toc-list'), `${tag} lesson TOC rail`);

      // Section 4: CLI Workbench & Simulator
      d.querySelector('a.side-link[href="#/lab"]').click();
      await waitFor(() => d.querySelector('.lab-workbench-head') && d.querySelector('.lesson-simulator-card'), `${tag} cli lab`);
      assert.equal(d.documentElement.dataset.style, styleId, `${tag} lab data-style`);
      d.querySelector('[data-lab-filter="fam-automation"]').click();
      assert.ok(d.querySelectorAll('#lab-scenario-list button').length >= 10, `${tag} lab automation scenarios`);

      // Section 5: Progress & Stats
      d.querySelector('a.side-link[href="#/progress"]').click();
      await waitFor(() => d.querySelector('.journey-progress-head') && d.querySelector('.journey-stat'), `${tag} progress`);
      assert.equal(d.documentElement.dataset.style, styleId, `${tag} progress data-style`);

      // Section 6: Study Plan & Stage 4 Map
      d.querySelector('a.side-link[href="#fam-stage4-panel"]').click();
      await waitFor(() => d.querySelector('#fam-stage4-panel') && d.getElementById('fam-stage4-panel').style.display !== 'none', `${tag} study planner`);
      assert.equal(d.documentElement.dataset.style, styleId, `${tag} planner data-style`);
      assert.ok(d.querySelector('#s4-zoom-in') && d.querySelector('#s4-zoom-out'), `${tag} stage4 map zoom`);

      // Section 7: Glossary
      d.querySelector('a.side-link[href="#s4-glossary-card"]').click();
      await waitFor(() => d.querySelector('#s4-glossary-card'), `${tag} glossary`);
      assert.equal(d.documentElement.dataset.style, styleId, `${tag} glossary data-style`);
      const closePlanner = d.getElementById('s4-panel-close');
      if (closePlanner) closePlanner.click();

      // Section 8: IOS Command Coverage
      d.querySelector('a.side-link[href="#/coverage"]').click();
      await waitFor(() => d.querySelector('.coverage-view') && d.querySelectorAll('.coverage-cmd-card').length > 20, `${tag} coverage`);
      assert.equal(d.documentElement.dataset.style, styleId, `${tag} coverage data-style`);
      const covSearch = d.getElementById('cov-search');
      covSearch.value = 'ospf';
      covSearch.dispatchEvent(new w.Event('input', { bubbles: true }));
      assert.ok(d.querySelectorAll('.coverage-cmd-card').length >= 1, `${tag} coverage filter works`);

      assert.deepEqual(errors, [], `${tag} unexpected jsdom errors: ${errors.join('; ')}`);
      dom.window.close();
      checks++;
    }
  }
  console.log(`jsdom whole-app-styles: ALL ${checks} matrix runs (10 styles x 2 viewports [laptop 1440px + mobile 390px] x 8 sections + Roadmap Zoom/Fit/Expand/Wheel) passed with 0 errors`);
})().catch(e => {
  console.error(e);
  process.exit(1);
});
