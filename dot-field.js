(() => {
  "use strict";

  const canvas = document.getElementById("dot-field");
  const ctx = canvas?.getContext("2d");
  if (!ctx) return;

  const root = document.documentElement;
  const motion = matchMedia("(prefers-reduced-motion: reduce)");
  const finePointer = matchMedia("(hover: hover) and (pointer: fine)");
  const pointer = { x: 0, y: 0, active: false, pressed: false };
  const interactive = "a, button, input, textarea, select, summary, label, [role='button'], [contenteditable], [tabindex]";
  let width = 0, height = 0, frame = 0, lastTime = 0;
  let dots = [], ripple = null;

  // One frame at a time; when the field settles, it stops drawing.
  function queue() {
    if (!frame && !document.hidden) frame = requestAnimationFrame(draw);
  }

  function reset() {
    pointer.active = false;
    pointer.pressed = false;
    ripple = null;
  }

  function resize() {
    width = canvas.clientWidth;
    height = canvas.clientHeight;
    const scale = Math.min(devicePixelRatio || 1, 1.5);
    canvas.width = Math.round(width * scale);
    canvas.height = Math.round(height * scale);
    ctx.setTransform(scale, 0, 0, scale, 0, 0);

    // Increase spacing on large screens to keep the workload bounded.
    const spacing = Math.max(width < 600 ? 32 : 29, Math.ceil(Math.sqrt(width * height / 2200)));
    dots = [];
    for (let y = spacing / 2; y < height; y += spacing) {
      for (let x = spacing / 2; x < width; x += spacing) {
        dots.push({ x, y, dx: 0, dy: 0 });
      }
    }
    reset();
    queue();
  }

  function draw(now) {
    frame = 0;
    const dt = lastTime ? Math.min(50, now - lastTime) : 16.7;
    lastTime = now;
    const ease = 1 - Math.exp(-dt / 72);
    const animate = !motion.matches && finePointer.matches;
    const age = ripple ? Math.max(0, (now - ripple.start) / 650) : 1;
    if (age >= 1) ripple = null;
    const waveRadius = age * 280;
    const waveEnvelope = ripple ? Math.sin(Math.PI * age) : 0;
    const groups = [[], [], [], []];
    let moving = false;
    const radius = pointer.pressed ? 170 : 128;

    for (const dot of dots) {
      let tx = 0, ty = 0;
      if (animate && pointer.active) {
        const vx = dot.x - pointer.x, vy = dot.y - pointer.y;
        const distance = Math.hypot(vx, vy);
        if (distance > 0.1 && distance < radius) {
          const weight = 1 - distance / radius;
          const amount = weight * weight * (pointer.pressed ? 42 : 25);
          tx += vx / distance * amount;
          ty += vy / distance * amount;
        }
      }

      if (animate && ripple) {
        const vx = dot.x - ripple.x, vy = dot.y - ripple.y;
        const distance = Math.hypot(vx, vy);
        const band = Math.max(0, 1 - Math.abs(distance - waveRadius) / 70);
        if (distance > 0.1 && band > 0) {
          const amount = 24 * waveEnvelope * band * band;
          tx += vx / distance * amount;
          ty += vy / distance * amount;
        }
      }

      if (!animate) {
        dot.dx = dot.dy = 0;
      } else {
        dot.dx += (tx - dot.dx) * ease;
        dot.dy += (ty - dot.dy) * ease;
        if (Math.abs(tx - dot.dx) + Math.abs(ty - dot.dy) > 0.11) moving = true;
        else {
          dot.dx = tx;
          dot.dy = ty;
        }
      }
      const displacement = Math.hypot(dot.dx, dot.dy);
      const group = displacement > 15 ? 3 : displacement > 6 ? 2 : displacement > 1 ? 1 : 0;
      groups[group].push(dot);
    }

    const dark = root.dataset.theme === "dark";
    const color = dark ? "169, 200, 123" : "71, 96, 48";
    const alpha = dark ? [0.20, 0.29, 0.46, 0.72] : [0.16, 0.26, 0.40, 0.64];
    ctx.clearRect(0, 0, width, height);

    // Batch dots by intensity rather than issuing a fill per dot.
    groups.forEach((group, i) => {
      if (!group.length) return;
      const size = i === 0 ? 0.9 : 0.9 + i * 0.24;
      ctx.fillStyle = "rgba(" + color + ", " + alpha[i] + ")";
      ctx.beginPath();
      for (const dot of group) {
        const x = dot.x + dot.dx, y = dot.y + dot.dy;
        ctx.moveTo(x + size, y);
        ctx.arc(x, y, size, 0, Math.PI * 2);
      }
      ctx.fill();
    });

    if (animate && (moving || ripple)) queue();
    else lastTime = 0;
  }

  function usable(event) {
    return !motion.matches && finePointer.matches && event.pointerType !== "touch";
  }

  window.addEventListener("pointermove", (event) => {
    if (!usable(event)) return;
    pointer.x = event.clientX;
    pointer.y = event.clientY;
    pointer.active = true;
    if (!(event.buttons & 1)) pointer.pressed = false;
    queue();
  }, { passive: true });

  window.addEventListener("pointerdown", (event) => {
    if (!usable(event) || event.button !== 0 || event.target.closest?.(interactive)) return;
    pointer.x = event.clientX;
    pointer.y = event.clientY;
    pointer.active = true;
    pointer.pressed = true;
    ripple = { x: pointer.x, y: pointer.y, start: performance.now() };
    queue();
  }, { passive: true });

  function release() {
    pointer.pressed = false;
    queue();
  }

  function leave() {
    reset();
    queue();
  }

  window.addEventListener("pointerup", release, { passive: true });
  window.addEventListener("pointercancel", leave, { passive: true });
  window.addEventListener("pointerout", (event) => {
    if (!event.relatedTarget) leave();
  }, { passive: true });
  window.addEventListener("blur", leave);
  window.addEventListener("resize", resize, { passive: true });
  motion.addEventListener("change", leave);
  finePointer.addEventListener("change", leave);
  new MutationObserver(queue).observe(root, { attributes: true, attributeFilter: ["data-theme"] });

  document.addEventListener("visibilitychange", () => {
    if (document.hidden) {
      cancelAnimationFrame(frame);
      frame = lastTime = 0;
      reset();
    } else queue();
  });

  resize();
})();
