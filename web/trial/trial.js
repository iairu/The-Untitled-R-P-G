// The trial of a more detailed look: brings the sculpted things of Noonstead,
// switches between the old and the new look, and counts pictures a second for both.
const NAMES = ["house", "forge", "anvil", "rack", "yard", "shade", "smith_body", "smith_head", "smith_arm", "trunk",
  ...["home_w", "tower", "home_e", "well", "home_e2", "home_w2", "home_w3"].flatMap((n) => [`${n}_shade`, n])];
const KEY = "silence-trial";
const SECONDS = 6;
/// Where one stands for the comparison, in the town's own metres, and where one looks.
const SPOT = { place: 1, at: { x: 1.7, y: -22.7 } };

const state = JSON.parse(sessionStorage.getItem(KEY) ?? "{}");
const keep = () => sessionStorage.setItem(KEY, JSON.stringify(state));
const wait = (ms) => new Promise((r) => setTimeout(r, ms));

/// Which of the two games this page runs: the new one needs WebGPU.
export async function which() {
  const card = await navigator.gpu?.requestAdapter().catch(() => null);
  if (!card) state.missing = true;
  return state.old || !card ? "old" : "new";
}

/// Where the work for the graphics card goes, to see how long it takes.
let card = null;
/// The shaders measure a dot's size inside branches, which WebGL never minded. WebGPU has to
/// be told that this is meant.
if (globalThis.GPUDevice) {
  const made = GPUDevice.prototype.createShaderModule;
  GPUDevice.prototype.createShaderModule = function (m) {
    return made.call(this, { ...m, code: `diagnostic(off, derivative_uniformity);\n${m.code}` });
  };
  const sent = GPUQueue.prototype.submit;
  GPUQueue.prototype.submit = function (work) { card = this; return sent.call(this, work); };
}

async function pixels(src) {
  const picture = await createImageBitmap(await (await fetch(src)).blob(), { colorSpaceConversion: "none" });
  const canvas = Object.assign(document.createElement("canvas"), { width: picture.width, height: picture.height });
  const pen = canvas.getContext("2d", { willReadFrequently: true });
  pen.drawImage(picture, 0, 0);
  return [picture.width, new Uint8Array(pen.getImageData(0, 0, picture.width, picture.height).data.buffer)];
}

/// The tiles of the fine ground, and the leaves. These have no mesh, and some no relief.
const FLAT = { leaves: false, where: false, grass: true, road: true, cobble: true, soil: true, foliage: true };

async function bring(game) {
  const none = new Uint8Array();
  for (const [name, relief] of Object.entries(FLAT)) {
    const [paint, high] = await Promise.all([pixels(`trial/${name}-paint.webp`), relief ? pixels(`trial/${name}-relief.webp`) : [0, none]]);
    game.add_sculpted(name, none, paint[0], paint[1], high[1], 0, none);
  }
  for (const name of NAMES) {
    const at = `trial/${name}`;
    const [mesh, paint, relief, stuff] = await Promise.all([
      fetch(`${at}.mesh`).then((a) => a.arrayBuffer()), pixels(`${at}-paint.webp`), pixels(`${at}-relief.jpg`), pixels(`${at}-stuff.webp`),
    ]);
    game.add_sculpted(name, new Uint8Array(mesh), paint[0], paint[1], relief[1], stuff[0], stuff[1]);
  }
}

/// Pictures a second, counted over some seconds after the view has settled, and how many
/// milliseconds the graphics card works on one: a screen hides everything above its own rate.
async function count() {
  await wait(1500);
  const works = [];
  const [frames, began] = await new Promise((done) => {
    const began = performance.now();
    let n = 0;
    requestAnimationFrame(function next(now) {
      n++;
      const t = performance.now();
      card?.onSubmittedWorkDone().then(() => works.push(performance.now() - t));
      if (now - began > SECONDS * 1000) return done([n, began]);
      requestAnimationFrame(next);
    });
  });
  const middle = works.sort((a, b) => a - b)[works.length >> 1];
  return `${Math.round(frames * 1000 / (performance.now() - began))} fps${middle === undefined ? "" : `, about ${Math.max(1, Math.round(middle))} ms a picture`}`;
}

/// `page` can turn the view, hold the detail still and say whether one is playing.
export async function trial(game, page) {
  const rich = Boolean(game.add_sculpted);
  const box = Object.assign(document.createElement("div"), { id: "trial" });
  box.innerHTML = `<style>
    #trial { position: fixed; left: .6rem; bottom: .6rem; z-index: 60; display: grid; gap: .35rem; max-width: 17rem; font: 700 1rem Gaegu, sans-serif; color: #f4ead2; }
    #trial button { all: unset; cursor: inherit; box-sizing: border-box; padding: .45rem .8rem; border-radius: .4rem; background: #14252bee; border: 2px solid #b98a52; text-align: center; }
    #trial button:focus-visible, #trial button:hover { background: #24424bee; }
    #trial p { margin: 0; padding: .5rem .8rem; border-radius: .4rem; background: #14252bee; white-space: pre-line; }
    #trial[hidden], #trial [hidden] { display: none; }
    #trial p:empty { display: none; }
  </style><p role="status"></p><button data-go>Go to the blacksmith</button><button data-look></button><button data-count>Compare fps</button>`;
  document.body.append(box);
  const say = (text) => { box.querySelector("p").textContent = text; };
  const button = (name) => box.querySelector(`[data-${name}]`);
  let detailed = rich;
  const show = (on) => {
    detailed = on;
    game.set_detailed?.(on);
    button("look").textContent = on ? "New look: on (N)" : "New look: off (N)";
  };
  show(rich);
  if (!rich) button("look").hidden = true;
  const go = async () => {
    if (!page.playing()) await page.enter();
    game.command(JSON.stringify({ do: "go", ...SPOT }));
    await wait(700);
    await page.arrived();
    await wait(300);
    await page.arrived();
    page.look(1.25, 0.05);
  };
  const result = () => {
    const { a, b, c } = state.seen ?? {};
    return [`Old look, WebGL: ${a ?? "–"}`, `Old look, WebGPU: ${b ?? "–"}`, `New look, WebGPU: ${c ?? "–"}`, `(Your screen shows at most ${state.most ?? "?"} a second.)`].join("\n");
  };
  const compare = async () => {
    box.querySelectorAll("button").forEach((b) => { b.hidden = true; });
    page.hold(true);
    state.seen ??= {};
    if (rich) {
      say("Counting. Please leave the mouse and the keys alone for half a minute.");
      await brought;
      await go();
      show(false);
      state.seen.b = await count();
      show(true);
      state.seen.c = await count();
      // The older way to the graphics card needs a page of its own.
      Object.assign(state, { old: true, next: true });
      keep();
      location.reload();
    } else {
      say("Counting the old look.");
      await go();
      state.seen.a = await count();
      Object.assign(state, { old: false, next: false, tell: true });
      keep();
      location.reload();
    }
  };
  button("go").onclick = go;
  button("look").onclick = () => show(!detailed);
  button("count").onclick = compare;
  addEventListener("keydown", (e) => { if (rich && e.code === "KeyN" && !e.repeat && !/INPUT|TEXTAREA/.test(document.activeElement?.tagName)) show(!detailed); });
  for (const e of ["pointerdown", "mousedown", "click"]) box.addEventListener(e, (x) => x.stopPropagation());
  if (state.missing) say("This browser has no WebGPU, so this is the old look. A current Chrome or Edge has it.");
  // Small screens have no room for it beside the main menu, a talk or a loading picture.
  const small = matchMedia("(max-width: 700px), (max-height: 520px)");
  setInterval(() => { box.hidden = small.matches && (!page.playing() || page.busy()); }, 300);
  const brought = rich && bring(game).catch((e) => say(`The sculpted things did not arrive: ${e}`));
  if (state.next && !rich) {
    await compare();
  }
  if (state.tell) {
    state.tell = false;
    keep();
    say(result());
  }
}

/// How many pictures a second this screen shows at all: counted before the game is drawn.
export async function most() {
  if (state.most) return;
  const times = [];
  await new Promise((done) => requestAnimationFrame(function next(now) {
    times.push(now);
    if (times.length > 30) return done();
    requestAnimationFrame(next);
  }));
  const gaps = times.slice(1).map((t, i) => t - times[i]).sort((a, b) => a - b);
  state.most = Math.round(1000 / gaps[gaps.length >> 1]);
  keep();
}
