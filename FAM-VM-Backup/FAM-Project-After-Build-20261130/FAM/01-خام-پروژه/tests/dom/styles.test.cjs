// jsdom verification for FAM Academy 5-style visual system & first-launch thumbnail picker.
const { JSDOM, VirtualConsole } = require('jsdom');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const html = fs.readFileSync(path.resolve(__dirname, '../../../FAM-Academy-Offline.html'), 'utf8');
const errors = [];
const vc = new VirtualConsole();
vc.on('jsdomError', e => errors.push(e.message));

function boot({ savedStyle = null, emulateDialog = true } = {}) {
  return new JSDOM(html, {
    url: 'https://offline.fam.test/#/dashboard',
    runScripts: 'dangerously',
    virtualConsole: vc,
    beforeParse(w) {
      w.Response = global.Response;
      w.matchMedia = () => ({ matches: false, addEventListener() {}, removeEventListener() {}, addListener() {}, removeListener() {} });
      w.fetch = () => { throw new Error('unexpected network fetch'); };
      w.HTMLElement.prototype.scrollIntoView = function () {};
      if (emulateDialog) {
        if (!w.HTMLDialogElement) w.HTMLDialogElement = w.HTMLElement;
        w.HTMLDialogElement.prototype.showModal = function () {
          this.open = true;
          this.setAttribute('open', '');
        };
        w.HTMLDialogElement.prototype.close = function () {
          this.open = false;
          this.removeAttribute('open');
          if (typeof this.onclose === 'function') this.onclose();
        };
      }
      if (savedStyle) w.localStorage.setItem('fam.academy.style.v1', savedStyle);
    }
  });
}

async function waitFor(fn, label = 'condition') {
  for (let i = 0; i < 120; i++) {
    if (fn()) return;
    await new Promise(resolve => setTimeout(resolve, 20));
  }
  throw new Error(`timed out waiting for ${label}`);
}

(async () => {
  // 1. First launch in a real-browser-like environment auto-opens the 10-style thumbnail picker
  let dom = boot({ savedStyle: null, emulateDialog: true });
  let w = dom.window;
  let d = w.document;
  await waitFor(() => d.querySelector('#fam-style-picker-dialog[open]'), 'first-launch style picker');
  const cards = [...d.querySelectorAll('#fam-style-picker-dialog .fam-style-card')];
  assert.equal(cards.length, 10, 'must show all 10 selectable visual styles');
  for (const card of cards) {
    const img = card.querySelector('img.fam-style-thumb');
    assert.ok(img, 'each style card must have a preview thumbnail');
    assert.ok(img.src.startsWith('data:image/webp;base64,'), 'offline thumbnail must be an embedded WebP data URI');
  }

  // Click Style 2 (neon-lab) to live preview, then confirm
  d.querySelector('.fam-style-card[data-style-option="neon-lab"]').click();
  assert.equal(d.documentElement.dataset.style, 'neon-lab');
  assert.equal(w.localStorage.getItem('fam.academy.style.v1'), null, 'preview alone must not commit before confirmation');
  d.querySelector('#fam-style-picker-dialog .fam-style-confirm').click();
  assert.equal(w.localStorage.getItem('fam.academy.style.v1'), 'neon-lab');
  assert.equal(d.querySelector('#fam-style-picker-dialog').hasAttribute('open'), false);
  await waitFor(() => d.querySelector('.fam-neon-hero'), 'neon-lab dashboard hero');

  // Verify Neon Lab interactive MTU slider transitions EXSTART -> FULL
  const mtuSlider = d.getElementById('fam-neon-mtu');
  const neonStatus = d.getElementById('fam-neon-status');
  assert.ok(mtuSlider && neonStatus);
  assert.ok(neonStatus.classList.contains('err'));
  mtuSlider.value = '1500';
  mtuSlider.dispatchEvent(new w.Event('input', { bubbles: true }));
  assert.ok(neonStatus.classList.contains('ok'));
  assert.match(neonStatus.textContent, /FULL/);
  assert.equal(d.querySelectorAll('.fam-neon-router').length, 3);
  assert.ok(d.querySelector('.hero-topo-svg'));
  assert.ok(d.getElementById('fa-continue'));
  assert.ok(d.getElementById('fa-open-lab'));
  dom.window.close();

  // 2. Reload with persisted choice: restores immediately and does NOT auto-open the modal again
  dom = boot({ savedStyle: 'islands', emulateDialog: true });
  w = dom.window;
  d = w.document;
  assert.equal(d.documentElement.dataset.style, 'islands');
  await waitFor(() => d.querySelector('.fam-islands-hero'), 'islands dashboard hero');
  await new Promise(resolve => setTimeout(resolve, 220));
  assert.equal(d.querySelector('#fam-style-picker-dialog[open]'), null, 'must not auto-open picker once user already chose a style');

  // Verify Style 1 (islands): 6 interactive 3D islands + clicking another updates active module card
  const islandBtns = [...d.querySelectorAll('.fam-island-node')];
  assert.equal(islandBtns.length, 6, 'islands dashboard must render 6 3D curriculum islands');
  const titleBefore = d.getElementById('fam-am-title').textContent;
  islandBtns[4].click(); // Automation island
  assert.notEqual(d.getElementById('fam-am-title').textContent, titleBefore);
  assert.ok(d.querySelector('.hero-topo-svg'));
  assert.ok(d.getElementById('fa-continue'));
  assert.ok(d.getElementById('fa-open-lab'));

  // 3. Switch anytime via topbar button across Styles 3, 4, and 5
  const assertApprovedSlogan = (styleId) => {
    const h1 = d.querySelector('.fa-dashboard h1');
    assert.ok(h1, `${styleId} dashboard must render h1`);
    assert.ok(h1.textContent.includes('از صفر تا CCIE و NetDevOps؛ مسیر حرفه‌ای تو از همین‌جاست.'), `${styleId} must use the exact approved slogan`);
    assert.equal(d.body.textContent.includes('مسیر مسیر'), false, `${styleId} must not contain duplicated "مسیر مسیر"`);
  };
  assertApprovedSlogan('islands');

  const switchViaPicker = async (styleId, selector) => {
    d.getElementById('fam-style-picker-btn').click();
    await waitFor(() => d.querySelector('#fam-style-picker-dialog[open]'), `picker open for ${styleId}`);
    d.querySelector(`.fam-style-card[data-style-option="${styleId}"]`).click();
    d.querySelector('#fam-style-picker-dialog .fam-style-confirm').click();
    assert.equal(d.documentElement.dataset.style, styleId);
    assert.equal(w.localStorage.getItem('fam.academy.style.v1'), styleId);
    await waitFor(() => d.querySelector(selector), `${styleId} hero selector`);
    assertApprovedSlogan(styleId);
    assert.ok(d.querySelector('.hero-topo-svg'));
    assert.ok(d.getElementById('fa-continue'));
    assert.ok(d.getElementById('fa-open-lab'));
  };

  await switchViaPicker('cinematic-noc', '.fam-c3-hero');
  assert.equal(d.querySelectorAll('.fam-c3-poster').length, 2, 'Style 3 must render 2 cinematic course posters');
  assert.ok(d.querySelector('.fam-c3-ticker'), 'Style 3 must render protocol marquee ticker');
  assert.ok(d.querySelector('.fam-c3-stage .fam-c3-topo-live .fam-c3-sparkline'), 'Style 3 must render cinematic lower stage + sparkline');
  assert.equal(d.querySelectorAll('.fam-c3-tl-step').length, 5, 'Style 3 must render 5-step glowing timeline');
  assert.ok(d.querySelector('.fam-c3-ring'), 'Style 3 must render circular progress ring');

  await switchViaPicker('aurora-depth', '.fam-a4-hero-prism');
  assert.equal(d.querySelectorAll('.fam-a4-glass').length, 3, 'Style 4 must render 3 floating stacked glass cards');
  assert.ok(d.querySelector('.fam-a4-glass.is-light'), 'Style 4 must include the light frosted contrast card');
  assert.equal(d.querySelectorAll('.fam-a4-posters .fam-c3-poster').length, 2, 'Style 4 must render 2 approved course posters');
  assert.equal(d.querySelectorAll('.fam-a4-pcard').length, 5, 'Style 4 must render 5 learning path station cards');
  const termBefore = d.getElementById('fam-a4-term-out').textContent;
  d.querySelector('[data-a4-cmd="route"]').click();
  assert.notEqual(d.getElementById('fam-a4-term-out').textContent, termBefore, 'Style 4 Mac terminal button must append live CLI output');

  await switchViaPicker('hardware-pro', '.fam-h5-cover');
  assert.ok(d.querySelector('.fam-h5-ticket'), 'Style 5 must render oscilloscope Scene Ticket');
  assert.equal(d.querySelectorAll('.fam-h5-poster').length, 2, 'Style 5 must render 2 hardware course posters');
  assert.equal(d.querySelectorAll('.fam-h5-node').length, 3, 'Style 5 must render 3-node glowing hardware network map');
  assert.equal(d.querySelectorAll('.fam-h5-sig').length, 3, 'Style 5 must render 3 mono signal cards');
  assert.ok(d.querySelectorAll('.fam-h5-vtimeline button').length >= 1, 'Style 5 must render vertical connected lesson timeline');

  // Styles 6-10 (Cinematic 5-Layout Pack)
  await switchViaPicker('noc-studio', '.fam-m1 .fam-cv-hero');
  assert.equal(d.querySelectorAll('.fam-m1-strip .cell').length, 4, 'Style 6 must render 4-cell NOC telemetry strip');
  assert.equal(d.querySelectorAll('.fam-m1-seg i').length, 16, 'Style 6 must render 16-segment progress bar');
  assert.equal(d.querySelectorAll('.fam-m1-mrow').length, 3, 'Style 6 must render 3 daily missions');

  await switchViaPicker('quest-map', '.fam-m2 .fam-m2-trailrow');
  assert.ok(d.querySelector('.fam-m2-streak'), 'Style 7 must render streak flame pill');
  assert.ok(d.querySelector('.fam-m2-ring svg'), 'Style 7 must render weekly SVG progress ring');
  assert.equal(d.querySelectorAll('.fam-m2-node').length, 7, 'Style 7 must render 7-station Quest Trail');
  assert.equal(d.querySelectorAll('.fam-m2-mcard').length, 3, 'Style 7 must render 3 XP mission cards');

  await switchViaPicker('deep-library', '.fam-m3 .fam-m3-bookcover');
  assert.ok(d.querySelector('.fam-m3-spine'), 'Style 8 must render vertical book spine cover');
  assert.ok(d.querySelectorAll('.fam-m3-vol').length >= 7, 'Style 8 must render Roman-numeral volume index');
  assert.ok(d.querySelector('.fam-m3-quote'), 'Style 8 must render mentor quote');

  await switchViaPicker('split-workbench', '.fam-m4 .fam-m4-dash');
  assert.ok(d.querySelectorAll('.fam-m4-srow').length >= 1, 'Style 9 must render active session queue');
  assert.equal(d.querySelectorAll('.fam-m4-covrow').length, 4, 'Style 9 must render 4 simulator coverage bars');

  await switchViaPicker('coach-session', '.fam-m5 .fam-m5-tl');
  assert.equal(d.querySelectorAll('.fam-m5-day').length, 7, 'Style 10 must render 7-day weekly attendance bar');
  assert.ok(d.querySelector('.fam-m5-coach'), 'Style 10 must render Coach message banner');
  assert.equal(d.querySelectorAll('.fam-m5-item').length, 3, 'Style 10 must render 3-step daily session timeline');

  // Verify style stays active across internal pages + Lesson-page enhancers for Styles 6-10
  d.querySelector('a.side-link[href="#/paths"]').click();
  await waitFor(() => d.querySelector('.fa-course'), 'paths view rendered');
  assert.equal(d.documentElement.dataset.style, 'coach-session', 'selected style must persist into Paths menu');
  d.querySelector('.fa-lesson-row button[data-open-blueprint]').click();
  await waitFor(() => d.querySelector('.lesson-unit-head') && d.querySelector('.fam-m5-coach-rail'), 'lesson detail + Style 10 Coach Rail');
  assert.equal(d.documentElement.dataset.style, 'coach-session', 'selected style must persist into Lesson detail view');

  // Switch live inside lesson to Style 9 (split-workbench) and verify 3-tab sticky workbench + CLI simulator
  w.FamAcademyStyles.setStyle('split-workbench');
  await waitFor(() => d.querySelector('.lesson-side-rail.is-workbench-mode .fam-m4-btabs'), 'Style 9 split-workbench lesson rail');
  assert.ok(d.querySelector('.fam-m4-cli-pane'), 'Style 9 must mount live CLI pane beside lesson');
  d.querySelector('[data-m4-tab="notes"]').click();
  assert.equal(d.querySelector('.fam-m4-cli-pane').hidden, true, 'switching to Notes tab hides CLI pane');

  // Switch live inside lesson to Style 8 (deep-library), Style 7 (quest-map), and Style 6 (noc-studio)
  w.FamAcademyStyles.setStyle('deep-library');
  await waitFor(() => d.querySelector('.fam-m3-ornament'), 'Style 8 editorial ornament');
  w.FamAcademyStyles.setStyle('quest-map');
  await waitFor(() => d.querySelector('.fam-m2-lesson-dots'), 'Style 7 quest lesson dots');
  w.FamAcademyStyles.setStyle('noc-studio');
  await waitFor(() => d.querySelector('.fam-m1-lbanner'), 'Style 6 NOC lesson banner');

  // Sidebar button also opens the style picker
  d.getElementById('fam-side-style-btn').click();
  await waitFor(() => d.querySelector('#fam-style-picker-dialog[open]'), 'sidebar style picker open');
  assert.equal(d.querySelector('.fam-style-card.is-selected').dataset.styleOption, 'noc-studio');
  dom.window.close();

  assert.deepEqual(errors, [], `unexpected jsdom errors: ${errors.join('; ')}`);
  console.log('jsdom styles: first-launch 10-thumbnail picker, persistence, reload suppression, all 10 heroes & lesson enhancers passed');
})().catch(e => {
  console.error(e);
  process.exit(1);
});
