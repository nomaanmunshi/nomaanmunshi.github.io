(() => {
  "use strict";
  const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const root = document.documentElement;
  const themeToggle = document.querySelector("#theme-toggle");
  const favicon = document.querySelector("#site-favicon");
  function setTheme(theme) {
    root.dataset.theme = theme;
    themeToggle.setAttribute(
      "aria-label",
      `Switch to ${theme === "light" ? "dark" : "light"} theme`,
    );
    document.querySelector('meta[name="theme-color"]').content =
      theme === "light" ? "#F3F0E8" : "#0B0D0A";
    if (favicon) {
      favicon.href = `assets/${theme === "light" ? "favicon" : "favicon-dark"}.svg?v=20261214-6`;
    }
  }
  try {
    setTheme(
      localStorage.getItem("portfolio-theme") === "dark" ? "dark" : "light",
    );
  } catch {
    setTheme("light");
  }
  themeToggle.addEventListener("click", () => {
    const theme = root.dataset.theme === "light" ? "dark" : "light";
    setTheme(theme);
    try {
      localStorage.setItem("portfolio-theme", theme);
    } catch {
      /* Storage is optional. */
    }
  });
  const menuToggle = document.querySelector("#menu-toggle");
  const menu = document.querySelector("#mobile-menu");
  const header = document.querySelector(".site-header");
  let lastScrollY = Math.max(0, scrollY);
  function showHeader() {
    header.classList.remove("is-hidden");
  }
  header.addEventListener("focusin", showHeader);
  function closeMenu() {
    menu.hidden = true;
    menuToggle.setAttribute("aria-expanded", "false");
    menuToggle.setAttribute("aria-label", "Open navigation");
  }
  menuToggle.addEventListener("click", () => {
    showHeader();
    menu.hidden = !menu.hidden;
    menuToggle.setAttribute("aria-expanded", String(!menu.hidden));
    menuToggle.setAttribute(
      "aria-label",
      menu.hidden ? "Open navigation" : "Close navigation",
    );
  });
  menu.addEventListener("click", (event) => {
    if (event.target.closest("a")) closeMenu();
  });
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape") {
      closeMenu();
    }
  });
  document.addEventListener("click", (event) => {
    if (
      !menu.hidden &&
      !menu.contains(event.target) &&
      !menuToggle.contains(event.target)
    )
      closeMenu();
  });
  matchMedia("(min-width: 851px)").addEventListener("change", (event) => {
    if (event.matches) closeMenu();
  });

  // Deliberate user control: no timed carousel or scroll hijacking.
  const track = document.querySelector("#spotlight-track");
  const slides = [...track.children];
  const dots = [...document.querySelectorAll("[data-slide]")];
  let current = 0;
  const goToSlide = (index) => {
    current = (index + slides.length) % slides.length;
    track.scrollTo({
      left:
        slides[current].offsetLeft -
        track.offsetLeft -
        (track.clientWidth - slides[current].clientWidth) / 2,
      behavior: reduced ? "instant" : "smooth",
    });
  };
  document
    .querySelector('[data-carousel="previous"]')
    .addEventListener("click", () => goToSlide(current - 1));
  document
    .querySelector('[data-carousel="next"]')
    .addEventListener("click", () => goToSlide(current + 1));
  dots.forEach((dot) =>
    dot.addEventListener("click", () => goToSlide(Number(dot.dataset.slide))),
  );
  track.addEventListener("keydown", (event) => {
    if (event.key === "ArrowRight" || event.key === "ArrowLeft") {
      event.preventDefault();
      goToSlide(current + (event.key === "ArrowRight" ? 1 : -1));
    }
  });
  let carouselFrame;
  track.addEventListener(
    "scroll",
    () => {
      cancelAnimationFrame(carouselFrame);
      carouselFrame = requestAnimationFrame(() => {
        const middle =
          track.getBoundingClientRect().left + track.clientWidth / 2;
        current = slides.reduce(
          (best, slide, index) =>
            Math.abs(
              slide.getBoundingClientRect().left +
                slide.clientWidth / 2 -
                middle,
            ) <
            Math.abs(
              slides[best].getBoundingClientRect().left +
                slides[best].clientWidth / 2 -
                middle,
            )
              ? index
              : best,
          0,
        );
        dots.forEach((dot, index) =>
          dot.setAttribute("aria-current", String(index === current)),
        );
        document.querySelector(".carousel-count").textContent =
          `0${current + 1} / 03`;
      });
    },
    { passive: true },
  );
  const focusPanels = [...document.querySelectorAll(".focus-panels details")];
  const hoverPanels = matchMedia(
    "(min-width: 851px) and (hover: hover) and (pointer: fine)",
  );
  function openPanel(panel) {
    if (panel.open) return;
    focusPanels.forEach((other) => {
      other.open = other === panel;
    });
  }
  focusPanels.forEach((panel) => {
    let hoverTimer;
    panel.addEventListener("pointerenter", (event) => {
      if (!hoverPanels.matches || event.pointerType === "touch") return;
      clearTimeout(hoverTimer);
      hoverTimer = setTimeout(() => openPanel(panel), 100);
    });
    panel.addEventListener("pointerleave", () => clearTimeout(hoverTimer));
  });
  focusPanels.forEach((panel) =>
    panel.addEventListener("toggle", () => {
      if (panel.open)
        focusPanels.forEach((other) => {
          if (other !== panel) other.open = false;
        });
    }),
  );

  const cards = [...document.querySelectorAll(".catalog-card")];
  const filters = [...document.querySelectorAll(".project-filter")];
  const search = document.querySelector("#project-search");
  let language = "All";
  function filterProjects() {
    const query = search.value.trim().toLocaleLowerCase();
    let count = 0;
    cards.forEach((card) => {
      const matches =
        (language === "All" ||
          card.dataset.languages.split(" ").includes(language)) &&
        card.textContent.toLocaleLowerCase().includes(query);
      card.hidden = !matches;
      if (matches) count++;
    });
    filters.forEach((button) =>
      button.setAttribute(
        "aria-pressed",
        String(button.dataset.language === language),
      ),
    );
    document.querySelector("#project-results").textContent =
      `${count} of ${cards.length} projects${language === "All" ? "" : ` · ${language}`}`;
    document.querySelector("#project-empty").hidden = count !== 0;
  }
  filters.forEach((button) =>
    button.addEventListener("click", () => {
      language = button.dataset.language;
      filterProjects();
    }),
  );
  search.addEventListener("input", filterProjects);

  // Only update a hovered surface; no permanent animation loop or touch handlers.
  const pointerEffects = matchMedia(
    "(hover: hover) and (pointer: fine) and (prefers-reduced-motion: no-preference)",
  );
  document
    .querySelectorAll(
      ".catalog-card, .spotlight-slide, .course-grid article, .bento, .about-copy, .journey-card, .tool-card, .document-card, .contact-grid, .focus-panels details",
    )
    .forEach((surface) => {
      surface.classList.add("cursor-spotlight");
      let frame;
      let pointerX = 0;
      let pointerY = 0;
      surface.addEventListener("pointermove", (event) => {
        if (!pointerEffects.matches || event.pointerType === "touch") return;
        pointerX = event.clientX;
        pointerY = event.clientY;
        if (frame) return;
        frame = requestAnimationFrame(() => {
          const bounds = surface.getBoundingClientRect();
          surface.style.setProperty("--spot-x", `${pointerX - bounds.left}px`);
          surface.style.setProperty("--spot-y", `${pointerY - bounds.top}px`);
          frame = null;
        });
      });
      surface.addEventListener("pointerleave", () => {
        cancelAnimationFrame(frame);
        frame = null;
      });
    });

  const run = document.querySelector("#run-recovery");
  const stages = [...document.querySelectorAll(".lab-stages li")];
  const output = document.querySelector(".lab-output");
  const messages = [
    "The workflow has a task ready to execute.",
    "Worker A claims the task with a temporary lease.",
    "Worker A disconnects; its heartbeats stop.",
    "The lease expires. The intended flow makes the task eligible for reassignment.",
    "Worker B receives the task. Handlers must tolerate repeat delivery.",
    "Worker B reports completion. This illustration does not validate the backend.",
  ];
  let timer;
  let running = false;
  function finishScenario() {
    clearTimeout(timer);
    stages.forEach((stage) => {
      stage.classList.add("is-done");
      stage.classList.remove("is-active");
    });
    output.textContent = messages.at(-1);
    running = false;
    run.disabled = false;
    run.textContent = "Replay recovery scenario";
  }
  run.addEventListener("click", () => {
    if (running) return;
    running = true;
    run.disabled = true;
    run.textContent = "Following recovery…";
    if (reduced) {
      finishScenario();
      return;
    }
    let step = 0;
    function next() {
      stages.forEach((stage, index) => {
        stage.classList.toggle("is-done", index < step);
        stage.classList.toggle("is-active", index === step);
      });
      output.textContent = messages[step];
      if (step++ < stages.length - 1) timer = setTimeout(next, 800);
      else finishScenario();
    }
    next();
  });
  document.addEventListener("visibilitychange", () => {
    if (document.hidden && running) finishScenario();
  });

  const activity = document.querySelector("#load-activity");
  const status = document.querySelector("#activity-status");
  activity.addEventListener("click", async () => {
    activity.disabled = true;
    status.textContent = "Loading recent public commits from GitHub…";
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 10000);
    const results = await Promise.allSettled(
      cards.map(async (card) => {
        const repo = card.dataset.project;
        const response = await fetch(
          `https://api.github.com/repos/nomaanmunshi/${encodeURIComponent(repo)}/commits?per_page=1`,
          {
            signal: controller.signal,
            headers: { Accept: "application/vnd.github+json" },
          },
        );
        if (!response.ok) throw new Error("GitHub unavailable");
        const [commit] = await response.json();
        const date = commit?.commit?.committer?.date;
        const url = new URL(commit?.html_url);
        if (
          url.origin !== "https://github.com" ||
          !url.pathname.startsWith(`/nomaanmunshi/${repo}/commit/`) ||
          !Number.isFinite(Date.parse(date))
        )
          throw new Error("Invalid response");
        return {
          repo,
          url: url.href,
          date,
          message: String(commit.commit.message).split("\n")[0],
        };
      }),
    );
    clearTimeout(timeout);
    const rows = results
      .filter((result) => result.status === "fulfilled")
      .map((result) => result.value)
      .sort((a, b) => Date.parse(b.date) - Date.parse(a.date));
    const list = document.querySelector("#activity-list");
    list.replaceChildren();
    rows.forEach((row) => {
      const item = document.createElement("li");
      const link = document.createElement("a");
      link.href = row.url;
      link.target = "_blank";
      link.rel = "noreferrer";
      const repo = document.createElement("strong");
      repo.textContent = row.repo;
      const message = document.createElement("span");
      message.textContent = row.message;
      const time = document.createElement("time");
      time.dateTime = row.date;
      time.textContent = new Intl.DateTimeFormat("en-GB", {
        dateStyle: "medium",
        timeZone: "Europe/Rome",
      }).format(new Date(row.date));
      link.append(repo, message, time);
      item.append(link);
      list.append(item);
    });
    status.textContent = rows.length
      ? `Fetched ${rows.length} of ${cards.length} repositories. Dates shown in Italy time.${rows.length < cards.length ? " Some repositories could not be loaded." : ""}`
      : "GitHub activity is unavailable right now. You can still open every project repository.";
    activity.disabled = false;
    activity.textContent = "Refresh GitHub activity";
  });

  // Compose locally. No form backend, data collection, or implied message delivery.
  const form = document.querySelector("#contact-form");
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    const data = new FormData(form);
    const subject = `${data.get("topic")} — ${String(data.get("name")).trim()}`;
    const body = `Hi Nomaan,\n\n${String(data.get("message")).trim()}\n\nBest,\n${String(data.get("name")).trim()}`;
    const url = `mailto:mohammad.munshi@studenti.unitn.it?subject=${encodeURIComponent(subject)}&body=${encodeURIComponent(body)}`;
    document.querySelector("#contact-status").textContent =
      "Opening a draft in your email app. Review and send it there. If no app opens, use the direct email link.";
    location.href = url;
  });

  const reveals = new IntersectionObserver(
    (entries) =>
      entries.forEach((entry) => {
        if (entry.isIntersecting) {
          entry.target.classList.add("is-visible");
          reveals.unobserve(entry.target);
        }
      }),
    { threshold: 0.12 },
  );
  document
    .querySelectorAll(".reveal, .course-grid article")
    .forEach((element) => reveals.observe(element));
  const navLinks = [...document.querySelectorAll(".site-header nav a")];
  const navObserver = new IntersectionObserver(
    (entries) => {
      entries.forEach((entry) => {
        if (entry.isIntersecting)
          navLinks.forEach((link) => {
            if (link.hash === `#${entry.target.id}`)
              link.setAttribute("aria-current", "location");
            else link.removeAttribute("aria-current");
          });
      });
    },
    { rootMargin: "-15% 0px -65% 0px", threshold: 0 },
  );
  navLinks.forEach((link) => {
    const target = document.querySelector(link.hash);
    if (target) navObserver.observe(target);
  });
  const progress = document.querySelector(".reading-progress");
  let progressPending = false;
  function updateProgress() {
    const max = root.scrollHeight - innerHeight;
    progress.style.transform = `scaleX(${max > 0 ? Math.min(1, Math.max(0, scrollY / max)) : 0})`;
    const position = Math.max(0, Math.min(scrollY, max));
    const delta = position - lastScrollY;
    if (
      position < 100 ||
      !menu.hidden ||
      header.querySelector(":focus-visible")
    ) {
      showHeader();
    } else if (delta < -1) {
      showHeader();
    } else if (delta > 3) {
      header.classList.add("is-hidden");
    }
    lastScrollY = position;
    progressPending = false;
  }
  function queueProgress() {
    if (!progressPending) {
      progressPending = true;
      requestAnimationFrame(updateProgress);
    }
  }
  addEventListener("scroll", queueProgress, { passive: true });
  addEventListener("resize", queueProgress, { passive: true });
  new ResizeObserver(queueProgress).observe(document.body);
  updateProgress();
  document.querySelector("#year").textContent = new Date().getFullYear();
})();
