'use strict';
const $ = (s) => document.querySelector(s);
const calm = matchMedia('(prefers-reduced-motion: reduce)').matches;

/* The robot at the top turns its head towards the pointer. Each position is its own render:
   21 turns from 75 degrees left to 75 right, at three tilts. */
{
  const TURNS = 21, STEP = 7.5, TILTS = [-15, 0, 24], FILES = [1, 0, 2];   // FILES: tilt to folder name
  const BOX = [208, 48, 666, 528];   // where the head goes, in pixels
  const bot = $('#bot'), ctx = bot.querySelector('canvas').getContext('2d'), base = bot.querySelector('img');
  const touch = matchMedia('(hover: none)').matches, pics = {};
  const load = (src) => new Promise((ok, no) => { const i = new Image(); i.onload = () => ok(i); i.onerror = no; i.src = src; });
  let now = [10, 1], want = [10, 1], lastMove = 0;

  const draw = () => {
    const pic = pics[now[1] + '-' + now[0]];
    if (!pic) return;
    ctx.clearRect(0, 0, 1040, 960);
    ctx.drawImage(base, 0, 0, 1040, 960);
    ctx.clearRect(...BOX);
    ctx.drawImage(pic, ...BOX);
  };
  const aim = (x, y) => {
    const r = bot.getBoundingClientRect(), k = r.width * 0.75;
    const side = Math.atan2(x - (r.left + r.width * 0.47), k) * 57.3 * 1.5 + 26;     // the camera sits 26 degrees round
    const up = Math.atan2(r.top + r.height * 0.24 - y, k) * 57.3;
    want = [Math.max(0, Math.min(TURNS - 1, Math.round(side / STEP) + 10)), touch ? 1 : up < -24 ? 0 : up > 10 ? 2 : 1];
  };
  const tick = () => {
    if (now[0] === want[0] && now[1] === want[1]) return;
    now = [now[0] + Math.sign(want[0] - now[0]), want[1]];
    draw();
  };
  const start = async () => {
    await base.decode().catch(() => {});
    const jobs = [];
    for (let t = 0; t < 3; t++) {
      if (touch && t !== 1) continue;
      for (let p = 0; p < TURNS; p++) jobs.push(load(`head/${FILES[t]}-${String(p).padStart(2, '0')}.webp`).then((i) => { pics[t + '-' + p] = i; }));
    }
    await Promise.all(jobs);
    draw();
    bot.classList.add('live');
    addEventListener('pointermove', (e) => { lastMove = Date.now(); aim(e.clientX, e.clientY); }, {passive: true});
    addEventListener('pointerdown', (e) => { lastMove = Date.now(); aim(e.clientX, e.clientY); }, {passive: true});
    setInterval(tick, 38);
    const glances = [[3, 1], [13, 1], [17, 1], [10, 1]];
    let g = 0;
    setInterval(() => { if (Date.now() - lastMove > 5000 && !document.hidden) want = glances[g++ % glances.length]; }, 2600);
  };
  const save = navigator.connection && navigator.connection.saveData;
  if (!calm && !save) addEventListener('load', () => setTimeout(() => start().catch(() => {}), 200));
}

/* The demo: scripted replies, in the same form as the real control page. */
{
  const DANCE = "from robot import Robot\nr = Robot()\nfor _ in range(3):\n    r.turn(25)\n    r.turn(-25)\nprint('Happy wiggle done')";
  const WIGGLE = [[25, 450], [-25, 450], [25, 450], [-25, 450], [25, 450], [-25, 450]];
  const look = {tool: 'Looking: pan 0, tilt 0', photo: true, face: 'curious'};
  const ASKS = {
    red: [
      {say: "I'll take a look first."}, look,
      {say: "There's a red ball on a blue rug, a bit to my left. Rug edges can stop my wheels, so I'll park just in front of it."},
      {tool: 'Going: turn degrees -12', turn: -12, face: 'thinking', text: 'Going over there'},
      {tool: 'Going: forward cm 70', go: 70},
      {say: 'Found it! That deserves a little dance.'},
      {tool: 'Running a program', code: DANCE, moves: WIGGLE, face: 'happy', text: 'Wiggling!'},
      {tool: 'Showing on the screen: happy, I found the red ball!', face: 'happy', text: 'I found the red ball!'},
      {say: "It's a red ball on the blue rug, just ahead of me."}],
    dance: [
      {say: "I'll write a quick program, so the moves run smoothly."},
      {tool: 'Running a program', code: DANCE, moves: WIGGLE, face: 'happy', text: 'Wiggling!'},
      {say: 'Ta-da! That was three wiggles, 25 degrees each way.'}],
    see: [
      {say: 'Let me look.'}, look,
      {say: "I'm on a wooden floor, facing a blue rug with a red ball, a white mug and a cardboard box on it. Behind them are a bookshelf, a plant and a blue sofa with a yellow cushion."},
      {tool: 'Showing on the screen: happy, Nice room!', face: 'happy', text: 'Nice room!'}]
  };
  const MOUTH = {happy: 'M12 25Q20 33 28 25', curious: 'M17 27a3 3.4 0 1 0 6 0a3 3.4 0 1 0-6 0', thinking: 'M13 28L27 26'};
  const log = $('#log'), rover = $('#rover'), cone = $('#cone'), buttons = [...document.querySelectorAll('[data-ask]')];
  let run = 0, at;

  const place = (ms) => { rover.style.transitionDuration = ms + 'ms'; rover.style.transform = `translate(${at.x}px,${-at.y}px) rotate(${at.a}deg)`; };
  const face = (name, text) => { $('#mouth').setAttribute('d', MOUTH[name]); if (text) $('#says').textContent = text; };
  const add = (tag, cls, text) => { const e = document.createElement(tag); e.className = cls; if (text) e.textContent = text; log.append(e); log.scrollTop = log.scrollHeight; return e; };
  const wait = (ms, id, now) => now ? null : new Promise((ok, no) => setTimeout(() => id === run ? ok() : no(new Error('stopped')), ms));

  async function play(key, now) {
    const id = ++run;
    buttons.forEach((b) => b.setAttribute('aria-pressed', b.dataset.ask === key));
    log.replaceChildren();
    at = {x: 0, y: 0, a: 0};
    place(now ? 0 : 500); face('happy', 'Hello!'); cone.style.opacity = 0;
    add('p', 'me', buttons.find((b) => b.dataset.ask === key).textContent);
    try {
      await wait(700, id, now);
      for (const s of ASKS[key]) {
        if (s.say) { add('p', '', s.say); await wait(700 + s.say.length * 16, id, now); continue; }
        add('p', 'tool', s.tool);
        if (s.face) face(s.face, s.text);
        if (s.code) add('pre', '', s.code);
        if (s.photo) {
          cone.style.opacity = .55; await wait(700, id, now); cone.style.opacity = 0;
          const i = add('img', ''); i.width = 640; i.height = 360; i.alt = 'Photo from the robot: a red ball, a mug and a box on a blue rug, with a bookshelf, a plant and a sofa behind'; i.src = 'img/view.jpg';
          log.scrollTop = log.scrollHeight;
        }
        if (s.turn) { at.a += s.turn; place(600); await wait(650, id, now); }
        if (s.go) { const r = at.a / 57.3; at.x += Math.sin(r) * s.go; at.y += Math.cos(r) * s.go; place(now ? 0 : 1900); await wait(2000, id, now); }
        for (const [deg, ms] of now ? [] : s.moves || []) { at.a += deg; place(ms); await wait(ms, id, now); }
        await wait(650, id, now);
      }
      if (now) log.scrollTop = 0;
    } catch (e) {
      if (e.message !== 'stopped') throw e;
    }
  }
  const stop = () => {
    run++;
    const m = new DOMMatrix(getComputedStyle(rover).transform);      // freeze it where it is
    at = {x: m.e, y: -m.f, a: Math.atan2(m.b, m.a) * 57.3};
    place(0); cone.style.opacity = 0; face('happy', 'Stopped');
    add('p', 'tool', 'Stopped');
  };
  buttons.forEach((b) => b.addEventListener('click', () => play(b.dataset.ask, calm)));
  $('#stop').addEventListener('click', stop);

  const colours = ['#a6281b', '#1f5a73', '#d9a13a', '#3c7a3a', '#e8e0cf', '#5b3a66'];
  let x = -247, out = '';
  for (let i = 0; x < -146; i++) { const w = 4 + (i * 7) % 5; out += `<rect x="${x}" y="${-404 + (i * 5) % 4}" width="${w - .8}" height="${22 + (i * 3) % 4}" fill="${colours[(i * 5 + (i >> 2)) % 6]}"/>`; x += w; }
  $('#books').innerHTML = out;
  play('red', true);
}
