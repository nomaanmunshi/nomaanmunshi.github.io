(() => {
  'use strict';
  const ns = 'http://www.w3.org/2000/svg';
  const protectedContent = [
    '.hero-copy', '.hero-visual', '.section-heading', '.about-main',
    '.fact-card', '.coursework-card', '.beyond-university',
    '.project-subhead', '.project-toolbar', '.catalog-footer', '.engineering-lab', '.github-activity', '.published-project', '.roadmap-head',
    '.roadmap-card', '.timeline', '.contact-panel'
  ].join(',');
  const records = new Map();
  let pending = false;
  function element(name, attrs) {
    const node = document.createElementNS(ns, name);
    for (const [key, value] of Object.entries(attrs)) node.setAttribute(key, value);
    return node;
  }
  function discover() {
    document.querySelectorAll('.system-motif').forEach(motif => {
      if (records.has(motif)) return;
      const svg = motif.querySelector('svg');
      const drawing = svg?.querySelector(':scope > g');
      if (!drawing) return;
      const id = `portfolio-content-mask-${records.size}`;
      const defs = element('defs', {});
      const mask = element('mask', { id, maskUnits: 'userSpaceOnUse', maskContentUnits: 'userSpaceOnUse', x: 0, y: 0, width: 1200, height: 700, 'mask-type': 'luminance' });
      mask.append(element('rect', { x: 0, y: 0, width: 1200, height: 700, fill: 'white' }));
      const cutouts = element('g', { fill: 'black' });
      mask.append(cutouts);
      defs.append(mask);
      svg.prepend(defs);
      drawing.setAttribute('mask', `url(#${id})`);
      records.set(motif, { svg, cutouts, rectangles: [] });
    });
    queue();
  }
  function paint() {
    pending = false;
    const measurements = [...records].map(([motif, record]) => ({
      motif, record, bounds: record.svg.getBoundingClientRect(),
      boxes: [...motif.parentElement.querySelectorAll(protectedContent)]
        .map(node => node.getBoundingClientRect()).filter(box => box.width && box.height)
    }));
    for (const { motif, record, bounds, boxes } of measurements) {
      if (!bounds.width || !bounds.height) continue;
      const sx = 1200 / bounds.width, sy = 700 / bounds.height;
      while (record.rectangles.length > boxes.length) record.rectangles.pop().remove();
      boxes.forEach((box, i) => {
        let rect = record.rectangles[i];
        if (!rect) {
          rect = element('rect', { rx: 10 });
          record.cutouts.append(rect);
          record.rectangles.push(rect);
        }
        // Keep decorative lines clear of content, including its hover movement.
        const px = Math.max(18, 14 * sx), py = Math.max(18, 14 * sy);
        const attrs = {
          x: (box.left - bounds.left) * sx - px,
          y: (box.top - bounds.top) * sy - py,
          width: box.width * sx + 2 * px,
          height: box.height * sy + 2 * py
        };
        for (const [key, value] of Object.entries(attrs)) {
          const rounded = value.toFixed(1);
          if (rect.getAttribute(key) !== rounded) rect.setAttribute(key, rounded);
        }
      });
      motif.setAttribute('data-content-mask', 'ready');
    }
  }
  function queue() {
    if (pending) return;
    pending = true;
    requestAnimationFrame(paint);
  }
  function init() {
    discover();
    // Existing enhancements add sections and motifs asynchronously.
    const observer = new MutationObserver(changes => {
      if (changes.some(change => !change.target.closest?.('.system-motif, .routine'))) discover();
    });
    observer.observe(document.querySelector('main'), { childList: true, subtree: true });
    const resize = new ResizeObserver(queue);
    document.querySelectorAll('main, main section').forEach(node => resize.observe(node));
    document.fonts?.ready.then(queue);
    window.addEventListener('resize', queue, { passive: true });
    document.addEventListener('load', queue, true);
    document.addEventListener('toggle', queue, true);
    // Reconcile cutouts after reveal transforms settle, never on every scroll frame.
    window.ScrollTrigger?.addEventListener('scrollEnd', queue);
    // Existing entrance animations finish within 500ms; one settled measure suffices.
    setTimeout(queue, 600);
    document.addEventListener('transitionend', event => {
      if (event.target.closest?.('.portrait-frame, .published-project, .coursework-card, .fact-card')) queue();
    }, true);
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init, { once: true });
  else init();
})();


