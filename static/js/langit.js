// A slow star field shared by every page. Coordinates stay relative to the viewport.
const sky = document.querySelector("#langit-situs");
const canvas = sky.querySelector("canvas");
const ctx = canvas.getContext("2d");
const root = document.documentElement;
const reduced = matchMedia("(prefers-reduced-motion: reduce)");
const control = document.querySelector(".sky-toggle");
const checkbox = document.querySelector(".sky-control input");
const stars = Array.from({length: 112}, () => ({
  x: Math.random(), y: Math.random(), depth: .2 + Math.random() * .8, phase: Math.random() * 6.28
}));
let width, height, time = 0, frame = 0, last = 0, paused = false;
let px = 0, py = 0, targetX = 0, targetY = 0;

function draw() {
  if (!ctx) return;
  ctx.clearRect(0, 0, width, height);
  const light = root.dataset.tema === "terang";
  ctx.fillStyle = light ? "#51417e" : "#e5e7ff";
  for (const s of stars) {
    const x = ((s.x * width + time * (.5 + s.depth) + 24 + px * s.depth) % (width + 48)) - 24;
    const y = s.y * height + py * s.depth + 2 * Math.sin(time * .12 + s.phase);
    ctx.globalAlpha = (.42 + .27 * Math.sin(time * .7 + s.phase)) * (.42 + s.depth * .58);
    ctx.beginPath(); ctx.arc(x, y, .4 + s.depth * 1.15, 0, 2 * Math.PI); ctx.fill();
    if (s.depth > .95) { ctx.fillRect(x - 3, y - .35, 6, .7); ctx.fillRect(x - .35,y - 3,.7,6); }
  }
  const cycle = Math.floor((time + .8) / 9);
  const progress = ((time + .8) % 9) / 2.5;
  if (progress < 1 && !reduced.matches) {
    const x = ((cycle * .31) % .63 + .07 + progress * .42) * width;
    const y = (.08 + (cycle * .17) % .50 + progress * .22) * height;
    const dx = Math.min(95, width * .13), dy = dx * (.22 * height) / (.42 * width);
    const trail = ctx.createLinearGradient(x-dx,y-dy,x,y);
    trail.addColorStop(0, "transparent"); trail.addColorStop(1, light ? "#63518f" : "#e2f9ff");
    ctx.globalAlpha = Math.sin(progress * Math.PI) * .8;
    ctx.strokeStyle = trail; ctx.lineWidth = 1.7;
    ctx.beginPath();ctx.moveTo(x-dx,y-dy);ctx.lineTo(x,y);ctx.stroke();
  }
  ctx.globalAlpha = 1;
}
function step(now) {
  frame = requestAnimationFrame(step);
  if (now - last < 32) return;
  time += last ? Math.min((now - last) / 1000, .08) : 0;
  last = now;
  px += (targetX-px)*.12; py += (targetY-py)*.12;
  if (Math.abs(targetX-px)+Math.abs(targetY-py) > .05) {
    root.style.setProperty("--sky-x", px.toFixed(1)+"px");
    root.style.setProperty("--sky-y", py.toFixed(1)+"px");
  }
  draw();
}
function refresh() {
  cancelAnimationFrame(frame); last = 0;
  const stopped = paused || reduced.matches || document.body.dataset.ambient === "paused";
  root.toggleAttribute("data-sky-paused", stopped);
  if (control) {
    control.hidden = reduced.matches;
    control.setAttribute("aria-pressed", String(stopped));
    control.textContent = stopped ? "Gerakkan langit" : "Jeda langit";
  }
  if (checkbox) checkbox.checked = stopped;
  draw();
  if (ctx && !stopped && !document.hidden) frame = requestAnimationFrame(step);
}
function resize() {
  width = sky.clientWidth || 1; height = sky.clientHeight || 1;
  const scale = Math.min(devicePixelRatio || 1, 2);
  canvas.width = Math.round(width*scale); canvas.height = Math.round(height*scale);
  ctx?.setTransform(scale,0,0,scale,0,0); draw();
}
function toggle() {
  if (document.body.dataset.ambient === "paused") document.querySelector("[data-scene-toggle]")?.click();
  else paused = !paused;
  refresh();
}
control?.addEventListener("click", toggle);
checkbox?.addEventListener("change", toggle);
document.addEventListener("orbit:ambientchange", () => { paused = false; refresh(); });
document.addEventListener("pointermove", e => {
  if (e.pointerType === "touch" || root.hasAttribute("data-sky-paused")) return;
  targetX = 16 * (e.clientX / width - .5); targetY = 12 * (e.clientY / height - .5);
}, {passive:true});
new ResizeObserver(resize).observe(sky);
new MutationObserver(draw).observe(root,{attributes:true,attributeFilter:["data-tema"]});
document.addEventListener("visibilitychange", refresh);
reduced.addEventListener("change", refresh);
window.addEventListener("pagehide", () => cancelAnimationFrame(frame));
window.addEventListener("pageshow", refresh);
resize(); refresh();
