(() => {
  'use strict';
  const cards = [...document.querySelectorAll('.catalog-card')];
  const filters = [...document.querySelectorAll('.project-filter')];
  const search = document.querySelector('#project-search');
  const result = document.querySelector('#project-results');
  const reduced = matchMedia('(prefers-reduced-motion: reduce)').matches;
  let language = 'All';
  let filterFrame;
  function filterProjects() {
    const query = search.value.trim().toLocaleLowerCase();
    let count = 0;
    for (const card of cards) {
      const match = (language === 'All' || card.dataset.languages.split(' ').includes(language)) && card.textContent.toLocaleLowerCase().includes(query);
      const wasHidden = card.hidden;
      card.hidden = !match;
      if (match) {
        count++;
        if (wasHidden && !reduced) card.animate([{ opacity: 0, transform: 'translateY(8px)' }, { opacity: 1, transform: 'translateY(0)' }], { duration: 220, easing: 'ease-out' });
      }
    }
    for (const button of filters) button.setAttribute('aria-pressed', String(button.dataset.language === language));
    result.textContent = `${count} of ${cards.length} projects${language === 'All' ? '' : ` · ${language}`}`;
    document.querySelector('#project-empty').hidden = count !== 0;
    cancelAnimationFrame(filterFrame);
    filterFrame = requestAnimationFrame(() => window.ScrollTrigger?.refresh());
  }
  filters.forEach(button => button.addEventListener('click', () => { language = button.dataset.language; filterProjects(); }));
  search.addEventListener('input', filterProjects);
  document.querySelector('.project-toolbar').hidden = false;
  document.querySelectorAll('.project-details').forEach(details => details.addEventListener('toggle', () => window.ScrollTrigger?.refresh()));
  filterProjects();

  // User-started, finite illustration. No simulated numbers are presented as measurements.
  const run = document.querySelector('#run-recovery');
  const stages = [...document.querySelectorAll('.lab-stages li')];
  const output = document.querySelector('.lab-output');
  const messages = ['The workflow has a task ready to execute.', 'Worker A claims the task with a temporary lease.', 'Worker A disconnects; its heartbeats stop.', 'The lease expires. The unfinished task can be reassigned.', 'Worker B receives the task. Handlers must tolerate repeat delivery.', 'Worker B reports completion. The workflow can continue.'];
  let running = false;
  let timer;
  function completeScenario() {
    clearTimeout(timer);
    stages.forEach(stage => { stage.classList.add('is-done'); stage.classList.remove('is-active'); });
    output.textContent = messages.at(-1);
    running = false;
    run.disabled = false;
    run.textContent = 'Replay recovery scenario';
  }
  run.disabled = false;
  run.addEventListener('click', () => {
    if (running) return;
    running = true;
    run.disabled = true;
    run.textContent = 'Following recovery…';
    stages.forEach(stage => stage.classList.remove('is-done', 'is-active'));
    if (reduced) { completeScenario(); return; }
    let step = 0;
    const next = () => {
      stages.forEach((stage, i) => { stage.classList.toggle('is-done', i < step); stage.classList.toggle('is-active', i === step); });
      output.textContent = messages[step];
      if (step++ < stages.length - 1) timer = setTimeout(next, 950);
      else completeScenario();
    };
    next();
  });
  document.addEventListener('visibilitychange', () => { if (document.hidden && running) completeScenario(); });

  // Fetch only on request; the complete project catalog works without GitHub access.
  const activity = document.querySelector('#load-activity');
  const status = document.querySelector('#activity-status');
  activity.disabled = false;
  activity.addEventListener('click', async () => {
    activity.disabled = true;
    status.textContent = 'Loading recent public commits from GitHub…';
    const repos = cards.filter(card => card.dataset.kind === 'project').map(card => card.dataset.project);
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 10000);
    const commits = await Promise.allSettled(repos.map(async repo => {
      const response = await fetch(`https://api.github.com/repos/nomaanmunshi/${encodeURIComponent(repo)}/commits?per_page=1`, { signal: controller.signal, headers: { Accept: 'application/vnd.github+json' } });
      if (!response.ok) throw new Error('GitHub unavailable');
      const [commit] = await response.json();
      const date = commit?.commit?.committer?.date;
      const url = new URL(commit?.html_url);
      if (url.origin !== 'https://github.com' || !url.pathname.startsWith(`/nomaanmunshi/${repo}/commit/`) || !Number.isFinite(Date.parse(date))) throw new Error('Invalid response');
      return { repo, url: url.href, date, message: String(commit.commit.message).split('\n')[0] };
    }));
    clearTimeout(timeout);
    const rows = commits.filter(item => item.status === 'fulfilled').map(item => item.value).sort((a,b) => Date.parse(b.date) - Date.parse(a.date));
    const list = document.querySelector('#activity-list');
    list.replaceChildren();
    for (const row of rows) {
      const item = document.createElement('li');
      const link = document.createElement('a');
      link.href = row.url; link.target = '_blank'; link.rel = 'noreferrer';
      const repo = document.createElement('strong'); repo.textContent = row.repo;
      const message = document.createElement('span'); message.textContent = row.message;
      const time = document.createElement('time'); time.dateTime = row.date;
      time.textContent = new Intl.DateTimeFormat('en-GB', { dateStyle: 'medium', timeZone: 'Europe/Rome' }).format(new Date(row.date));
      link.append(repo, message, time); item.append(link); list.append(item);
    }
    status.textContent = rows.length ? `Fetched ${rows.length} of ${repos.length} repositories just now. Commit dates shown in Italy time.${rows.length < repos.length ? ' Some repositories could not be loaded.' : ''}` : 'GitHub activity is unavailable right now. You can still open every repository above.';
    activity.disabled = false;
    activity.textContent = 'Refresh GitHub activity';
    window.ScrollTrigger?.refresh();
  });

  let progressPending = false;
  const progress = document.querySelector('.reading-progress');
  const updateProgress = () => {
    const max = document.documentElement.scrollHeight - innerHeight;
    progress.style.transform = `scaleX(${max > 0 ? Math.min(1, Math.max(0, scrollY / max)) : 0})`;
    progressPending = false;
  };
  const queueProgress = () => { if (!progressPending) { progressPending = true; requestAnimationFrame(updateProgress); } };
  addEventListener('scroll', queueProgress, { passive: true });
  addEventListener('resize', queueProgress, { passive: true });
  new ResizeObserver(queueProgress).observe(document.body);
  updateProgress();
})();

