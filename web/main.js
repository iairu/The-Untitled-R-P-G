// Starts the game and keeps the page around it up to date.
import init, * as game from "./game.js";
import { settings, change, onChange } from "./settings.js";
import * as input from "./input.js";
import * as menu from "./menu.js";
import * as debug from "./debug.js";
import * as tones from "./tones.js";
import { warmUp } from "./warm.js";
import * as places from "./places.js";
import * as zones from "./zones.js";
import * as title from "./title.js";
import { characterChoice } from "./ui/choice/character-choice.js";
import { introduction } from "./ui/intro/introduction.js";
import { pause, chat, withKeys, compass } from "./windows.js";
import { play, wake, music, hush, silence } from "./sound.js";

const SAVE = "untitled-rpg.save";
const $ = (s) => document.querySelector(s);
const root = document.documentElement;
let playing = false;
let view = null;
let mapOpen = false;
/// The size of the game file, filled in by the build.
const GAME_SIZE = Number("__GAME_SIZE__");
const GAME_FILE = "game_bg.wasm";
/// Every drawing of the interface, filled in by the build.
const DRAWINGS = [__DRAWINGS__];
let loaded = false;

const setText = (e, text) => { if (e.textContent !== text) e.textContent = text; };

/// Phones with very fine screens draw fewer pixels, which keeps them fast.
let scale = 1;
/// How much a slower device gives up to stay near 60 pictures a second: first detail in
/// the distance, then a few pixels. 0 is nothing, 4 is the most.
let eased = 0;
function fit() {
  scale = settings.sharp ? 1 : Math.min(1, 1.5 / devicePixelRatio) * [1, 1, 1, 0.88, 0.77][eased];
  const s = $("#stage").style;
  s.width = s.height = `${100 * scale}%`;
  s.transform = `scale(${1 / scale})`;
}

/// How the world is painted.
function look() {
  const s = settings;
  game.set_look(mapOpen, s.base, s.step, s.strokes, s.rich, debug.reds(), s.blur, s.contrast, s.calm, s.bars, s.colours === "map", s.view === "3D", s.far, s.glow);
}

/// A setting: nobody in a town can be struck.
let gentle;

function apply() {
  if (loaded && gentle !== !settings.strike) game.command(JSON.stringify({ do: "gentle", on: gentle = !settings.strike }));
  fit();
  look();
  const s = settings;
  root.classList.toggle("contrast", settings.contrast);
  $("#rate").hidden = !settings.rate;
  root.classList.toggle("calm", settings.calm);
  root.classList.toggle("mirror", settings.mirror);
  root.style.setProperty("--size", settings.size);
  root.classList.toggle("bars", settings.bars);
  root.classList.toggle("map", mapOpen);
  $("#mapButton").setAttribute("aria-pressed", mapOpen);
  $("#viewButton").setAttribute("aria-pressed", s.view === "3D");
  setText($("#viewButton"), s.view === "3D" ? "3D" : "2.5D");
  game.set_zoom(s.zoom);
  input.deep(s.view === "3D" && !mapOpen);
  debug.send();
  pace();
}

/// Something lies over the game and takes the keys.
const busy = () => menu.isOpen() || debug.isOpen() || tones.isOpen() || pause.isOpen() || chat.isOpen();
/// True from the pause menu on, through every page opened from it, until the game goes on.
let paused = false;
/// The drawn letters have a curled apostrophe and quotes as wide as a whole letter.
const plain = (json) => json.replace(/[‘’]/g, "'").replace(/[“”]/g, '\\"');

/// True while a painting hides the world, so that the brush has the graphics card for itself.
let unseen = false;
let hiding;
const cover = (on) => { clearTimeout(hiding); unseen = on; pace(); };
/// Hides it once the painting is there. Loading can be quicker than that: then it never hides.
const coverSoon = () => { clearTimeout(hiding); hiding = setTimeout(cover, 300, true); };
const pace = () => loaded && game.set_pace(settings.speed * (view?.yard?.on ? settings.yardSpeed : 1), !playing || mapOpen || busy() || travelling || document.hidden, unseen || (!playing && !places.isOpen()), playing && (menu.isOpen() || paused || chat.isOpen()));

/// Waits in game time: while the game rests, so does this.
const waits = new Set();
function later(ms, does) {
  const wait = { ms, does };
  waits.add(wait);
  return wait;
}
/// Called twice a second. Three slow seconds in a row, or one very slow one, ease the picture one step, and a
/// long smooth stretch takes a step back. A step that had to be taken again stays.
let [slow, smooth, rest] = [0, 0, 60];
function keepUp(rate) {
  if (!loaded || !playing || unseen || travelling || mapOpen || document.hidden || busy()) { slow = 0; return; }
  slow = rate < 53 ? slow + (rate < 40 ? 3 : 1) : Math.max(0, slow - 1);
  smooth = rate < 53 ? 0 : smooth + 1;
  const to = slow >= 6 && eased < 4 ? eased + 1 : smooth >= rest && eased ? eased - 1 : eased;
  if (to === eased) return;
  // Came back too early: wait much longer before the next try.
  if (to > eased) rest = Math.min(rest * 2, 2000);
  [eased, slow, smooth] = [to, 0, 0];
  game.set_ease(Math.min(1, eased / 2));
  fit();
}

/// How many pictures a second the game really shows, twice a second.
let [drawn, since] = [0, performance.now()];
requestAnimationFrame(function count(now) {
  drawn++;
  if (now - since > 500) {
    const rate = drawn * 1000 / (now - since);
    $("#rate").textContent = `${Math.round(rate)} fps`;
    keepUp(rate);
    [drawn, since] = [0, now];
  }
  requestAnimationFrame(count);
});

let ticked = 0;
function tick() {
  const now = performance.now();
  const gone = Math.min(100, now - ticked);
  ticked = now;
  if (playing && busy()) return;
  for (const w of waits) if ((w.ms -= gone) <= 0) { waits.delete(w); w.does(); }
}

/// The save on this device, or null. Some private windows refuse to answer.
function stored() {
  try { return localStorage.getItem(SAVE); } catch { return null; }
}

function store(text) {
  try { localStorage.setItem(SAVE, text); } catch { say("Progress can't be saved in this window"); }
}

function say(text, kind = "") {
  if (kind !== "wait") chat.add("", text);
  if (kind) $(`#feed [data-kind="${kind}"]`)?.remove();
  const line = document.createElement("div");
  line.dataset.kind = kind;
  line.textContent = text;
  $("#feed").append(line);
  if ($("#feed").children.length > 4) $("#feed").firstChild.remove();
  later(3500, () => line.remove());
}

function float(at, text, kind) {
  if (!at) return;
  const s = document.createElement("span");
  s.textContent = text;
  s.className = kind;
  s.style.left = at[0] / scale + "px";
  s.style.top = at[1] / scale + "px";
  s.addEventListener("animationend", () => s.remove());
  $("#numbers").append(s);
}

function happened(n) {
  play(n.k);
  switch (n.k) {
    case "hit": return float(n.at, n.n, n.heavy ? "heavy" : "");
    case "struck": return navigator.vibrate?.(60);
    case "combo": return navigator.vibrate?.(30 + n.n);
    case "hurt": navigator.vibrate?.(40); return float(n.at, "−" + n.n, "hurt");
    case "parry": navigator.vibrate?.(20); return float(n.at, "Parry: " + n.text, "word");
    case "gateway": return void distance(places.byNumber(n.place), places.byNumber(n.to)).then((p) => game.add_gate(n.to, ...p), () => {});
    case "got": return say("Found " + n.text);
    case "wait": {
      const a = view.abilities[n.n];
      return say(n.left ? `${a.name}: ready in ${n.left} s` : a.name === "Let go" ? "No echo to let go" : "Too tired", "wait");
    }
    case "level": {
      say(`Level ${n.n}. You have a skill point`);
      const a = !view.demo && view.abilities.find((a) => a.from === n.n);
      return a && say(`You learned ${a.name}. Key ${a.keys}`);
    }
    case "taught": {
      const a = view?.abilities[n.n];
      return a && say(`You learned ${a.name}. Key ${a.keys}`);
    }
    case "leave": return void travel(n.n).catch(() => {
      game.command('{"do":"stay"}');
      travelling = false;
      cover(false);
      places.done();
      say("The way could not be loaded. Try again");
    });
    case "arrived": return arrived?.();
    case "say": return say(n.text);
    case "late": return say("Too late. Ask once more, and you can try again");
    case "clue": return say(n.n ? "Now you know a way out of here" : "You found something out about a road");
    case "rest": return say("Rested");
    case "caught": {
      $("#notice").classList.remove("on");
      const [name, size] = [document.createElement("strong"), document.createElement("small")];
      const img = Object.assign(new Image(), { src: menu.caught(n.text), alt: "" });
      name.textContent = n.text;
      size.textContent = n.long ? `${n.long} cm` : "";
      $("#caught").replaceChildren(img, name, size);
      return later(2600, () => name.isConnected && $("#caught").replaceChildren());
    }
    // First one sees the shadow fall, then Bertil has something to say.
    case "yard": return later(view?.yard?.time ? 900 : 150, () => view?.yard && !view.yard.on && !busy() && openMenu("Yard"));
    case "stole": return say("A crow took a meal. Hit it to get it back");
    case "law": {
      const lines = n.words.map((w) => Object.assign(document.createElement("strong"), { textContent: w }));
      $("#caught").replaceChildren(...lines);
      return later(3200, () => lines[0].isConnected && $("#caught").replaceChildren());
    }
    case "obeyed": return float(n.at, n.text, "word");
    case "nailed": return say("Everybody close to it obeys now. You too");
    case "torn": return say("You tore it down");
    case "lost": return say("A healer has died");
    case "began": meals = null; chat.forget(); return say("A new journey begins");
    case "deep": return say("The water is deep here. Get out");
    case "drowned": drowned = true; return;
    case "fell": if (drowned) { drowned = false; return say("You drowned. Your things are safe"); }
      return say("You fell. Your things are safe");
    case "died": return ["The Warden", "The last stook"].includes(n.text) ? say(`${n.text} is defeated`) : null;
  }
}

let drowned = false;

/// The next goal shows for a moment, then leaves the picture alone.
let goalTimer;
function showGoal() {
  $("#goal").classList.add("shown");
  waits.delete(goalTimer);
  goalTimer = later(7000, () => $("#goal").classList.remove("shown"));
}

/// Health is never shown, only felt: the edges redden once it runs low.
let low = 0;
function feel(v) {
  const was = low;
  low = v.spirit || v.yard?.bet?.id === "Blind" ? 0 : Math.min(1, Math.max(0, 1 - v.health / v.maxHealth / 0.4));
  $("#low").style.setProperty("--low", low.toFixed(2));
  if (!was !== !low) {
    setText($("#lowText"), low ? "Your health is low" : "");
    hush(Boolean(low));
  }
}
(function beat() {
  if (low && playing && !mapOpen && !busy() && !document.hidden) play("beat");
  setTimeout(beat, 1200 - 600 * low);
})();

/// The training yard: only here do numbers say how it goes.
let counted = false;
function practice(y, hunt) {
  const on = Boolean(y?.on && settings.yardNumbers);
  if (on !== counted) { counted = on; root.classList.toggle("counted", on); }
  if (pacedFor !== y?.on) { pacedFor = y?.on; pace(); }
  const left = y?.bet?.id === "Ten" ? `${Math.max(0, y.limit - y.time).toFixed(0)} s of tea left` : "";
  if (hunt) {
    setText($("#yard"), ["Written down", ...hunt.log.map(([id, n]) => `${menu.habit(id)}: ${n}`), "", "Brings an answer to", ...hunt.brings.map(menu.habit)].join("\n"));
    return;
  }
  setText($("#yard"), !y?.on ? "" : [
    y.bet ? `${y.bet.name}: ${y.bet.stake} coins` : "", left,
    ...(on ? [`${y.time.toFixed(0)} s`, `${y.dealt} damage`, y.beat ? `Last guard: ${y.beat}` : ""] : []),
  ].filter(Boolean).join("\n"));
}
let pacedFor;

/// Ability buttons, for touch and for players who want bars. Built once.
let resting = [];
function spells(v) {
  const box = $("#spells");
  if (!box.children.length) {
    box.append(...v.abilities.map((a, i) => {
      const b = document.createElement("button");
      b.type = "button";
      b.append(menu.art(menu.ABILITY[i]), Object.assign(document.createElement("b"), { textContent: a.keys.replace(" or ", "/") }), a.name);
      b.addEventListener("click", () => { input.tap("ability" + i); $("#game").focus(); });
      return b;
    }));
  }
  v.abilities.forEach((a, i) => {
    box.children[i].hidden = !a.can;
    box.children[i].classList.toggle("resting", a.left > 0);
    // Nothing on the screen says so, so a quiet sound does.
    if (resting[i] && !a.left && a.rest > 5) play("ready");
    resting[i] = a.left > 0;
  });
}

/// The combo counter. Each hit thuds through it, more at every milestone.
let combo = 0;
function count(n) {
  const box = $("#combo");
  if (n === combo) return;
  if (n >= 3) {
    setText(box.firstChild, String(n));
    const tier = [10, 25, 50, 100].filter((m) => n >= m).length;
    box.dataset.tier = tier;
    const far = 1.25 + 0.15 * tier;
    if (!settings.calm) box.firstChild.animate([{ transform: `scale(${far})` }, { transform: "scale(.94)", offset: .6 }, { transform: "none" }], { duration: 200 });
  }
  box.classList.toggle("on", n >= 3);
  combo = n;
}

/// Stays a moment after the player has walked on, so it can be read.
let noticed;
function notice(text) {
  const box = $("#notice");
  if (text) {
    setText(box.lastChild, text);
    box.classList.add("on");
    waits.delete(noticed);
    noticed = null;
  } else noticed ??= later(2200, () => box.classList.remove("on"));
}

let meals = null;
let goalWas = "";
let named = input.device;
function hud() {
  named = input.device;
  const v = view;
  count(v.combo);
  feel(v);
  practice(v.yard, v.hunt);
  spells(v);
  if (meals !== null && v.meals < meals) say(v.meals ? `Meals left: ${v.meals}` : "That was your last meal");
  meals = v.meals;
  $("#menuButton").classList.toggle("news", v.points > 0);
  $("#menuButton").setAttribute("aria-label", v.points ? "Menu, skill points to spend" : "Menu");
  const goal = withKeys(v.goal, input.device) + (v.hurry ? ` (${v.hurry})` : "");
  if (goalWas !== v.goal || v.hurry) { goalWas = v.goal; showGoal(); }
  $("#throw").hidden = !v.seeds.length;
  $(".health i").style.transform = `scaleX(${Math.max(0, v.health / v.maxHealth)})`;
  setText($("#healthText"), `${Math.max(0, v.health)} / ${v.maxHealth}`);
  $(".stamina i").style.transform = `scaleX(${Math.max(0, v.stamina / 100)})`;
  setText($("#level"), `Level ${v.level}${v.points ? ` · ${v.points} to spend` : ""}`);
  setText($("#meals"), `Meals ${v.meals}`);
  setText($("#goal"), goal);
  const names = Array.from({ length: v.echoSlots }, (_, i) => v.echoes[i] ?? "");
  const key = names.join();
  const box = $("#echoes");
  if (box.dataset.key !== key) {
    box.dataset.key = key;
    box.replaceChildren(...names.map((n) => {
      const s = document.createElement("span");
      s.textContent = n || "echo";
      if (n) s.className = "full";
      return s;
    }));
  }
  box.classList.toggle("primed", v.primed);
  $("#talk").hidden = !v.talk;
  setText($("#talk b"), v.speaker ?? "");
  const talk = withKeys(v.talk ?? "", input.device);
  const note = withKeys(v.notice ?? "", input.device);
  setText($("#talk span"), talk);
  chat.add(v.speaker || "Somebody", talk);
  answers(v.asks ?? [], v.old ?? []);
  if (note) $("#notice").classList.toggle("hint", v.hint);
  notice(note);
  root.classList.toggle("spirit", v.spirit);
  $("#over").hidden = !v.over;
  root.classList.toggle("over", v.over);
  $("#near").hidden = !v.near;
  if (v.near) setText($("#near"), v.near);
  $("#boss").hidden = !v.boss;
  if (v.boss) {
    setText($("#boss span"), v.boss.name);
    $("#boss i").style.transform = `scaleX(${v.boss.health})`;
  }
}

/// The names of places, as one walks into them.
function zone() {
  const quiet = playing && !travelling && !view.talk && !view.pressed && !view.over && !view.spirit && !mapOpen && !busy() && !document.querySelector("#place.on");
  zones.walk(view, places.byNumber(view.place)?.name ?? "", quiet, settings.zones && !view.demo);
}

/// The mouse is free from the first word of a talk to its last, not only while there is something to pick.
let talking = false;
function talks() {
  const now = Boolean(view.talk);
  if (now === talking) return;
  talking = now;
  document.body.classList.toggle("choosing", now);
  if (now) input.free();
  else if (playing && !busy() && !mapOpen) input.hold();
}

let took = false;
/// In 3D the cross stands ahead. In 2.5D it is where the mouse is, or a few steps before the player.
function cross() {
  const box = $("#cross");
  const hide = !playing || view.talk || view.over || mapOpen || busy() || travelling || document.querySelector("dialog[open], #place.on");
  // Wherever there is something to click on, the cursor shows and is the player's.
  if (hide) took = true;
  if (hide && document.pointerLockElement) input.free();
  if (!hide && took) { took = false; input.hold(); }
  box.hidden = hide;
  const mouse = settings.view !== "3D" && input.device === "keys" && input.aimed();
  // Hidden at once, even while the browser does not yet let the page hold the mouse.
  root.classList.toggle("aiming", Boolean(!hide && (mouse || settings.view === "3D" && input.device === "keys")));
  if (hide) return;
  const [x, y] = mouse || (settings.view === "3D" ? [0, -innerHeight * 0.13] : view.facing.map((v) => v * 110));
  box.style.transform = `translate(${x}px, ${y * (settings.view === "3D" ? 1 : 0.74)}px)`;
}

let shown = "";
function frame() {
  requestAnimationFrame(frame);
  tick();
  if (view) { compass(settings.view === "3D" && !mapOpen ? input.turn[0] : 0, view.facing); talks(); cross(); zone(); }
  if (document.querySelector("dialog[open]")) input.menuPad(document.querySelector("dialog[open]"), () => document.querySelector("dialog[open]").close());
  if (playing && view && named !== input.device) hud();
  if (playing && !busy() && !travelling) {
    const now = input.read();
    if (!mapOpen) {
      game.set_input(...now);
      game.set_turn(...input.turn);
    }
  }
  for (const n of JSON.parse(plain(game.take_notes()))) happened(n);
  const save = game.take_save();
  if (save) { store(save); left?.(); }
  const now = game.view();
  if (now && now !== shown) {
    const first = !view;
    const v0 = view;
    shown = now;
    view = JSON.parse(plain(now));
    hud();
    if (first) entered();
    if (!travelling) music(view.demo ? null : places.tune(places.byNumber(view.place)));
    if (v0?.place !== view.place || v0?.ways.join() !== view.ways.join()) lookAhead([view.place, ...view.ways].map(places.byNumber).filter(Boolean));
    // The test level keeps its own colours.
    if (v0?.demo !== view.demo) debug.send();
    if (waiting) { waiting = false; menu.draw(); }
  }
}

/// The first picture of the world is there.
let entered;
const world = new Promise((done) => { entered = done; });

const place = () => { try { return JSON.parse(stored()).place; } catch { return ""; } };

/// Asks over the main menu. Without `yes` it only tells something.
function ask(text, yes, no) {
  const box = $("#ask");
  setText($("#askText"), text);
  $("#askYes").hidden = !yes;
  setText($("#askYes"), yes ?? "");
  setText($("#askNo"), no);
  box.showModal();
  $("#askNo").focus();
  return new Promise((done) => {
    const answer = (sure) => { box.onclose = null; box.close(); done(sure); };
    $("#askYes").onclick = () => answer(true);
    $("#askNo").onclick = () => answer(false);
    box.onclose = () => done(false);
  });
}

let intro;
const apple = /iPhone|iPad/.test(navigator.userAgent) || (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);
let install = null;

/// The main menu. It is built anew each time, and gone while the game is played.
function showTitle() {
  music("menu");
  title.open({
    place: stored() && (places.PLACES[place()] ?? places.byNumber(1)).name,
    offline: Boolean(install) || (apple && navigator.standalone !== true),
    choose: {
      continue: login,
      new: fresh,
      settings: () => openMenu("Settings"),
      offline: async () => {
        if (!install) return ask("To play offline, tap Share and then Add to Home Screen.", null, "All right");
        const asked = install;
        install = null;
        await asked.prompt();
        showTitle();
      },
    },
  });
}

/// A player who comes back sees the place they left first.
async function login() {
  wake();
  places.show(place(), "login");
  pace();
  await places.done(begin);
}

/// A new journey: who will it be, then how they came here.
function fresh() {
  wake();
  title.close();
  $("#choice").hidden = false;
  const close = () => { choice.remove(); $("#choice").hidden = true; };
  const choice = characterChoice($("#choice"), {
    base: "ui/choice/",
    back: () => { close(); showTitle(); },
    choose: async (who) => {
      if (stored() && !await ask("Start a new journey? The one you have will be lost.", "Start anew", "Keep mine")) return choice.focus();
      $("#intro").hidden = false;
      const told = intro.show(who);
      setTimeout(close, 500);
      await told;
      // The old journey is only gone now, at the very end.
      game.command(JSON.stringify({ do: "begin", who }));
      waiting = true;
      begin();
      setTimeout(() => { $("#intro").hidden = true; $("#intro .in").replaceChildren(); }, 500);
    },
  });
  // Phones show only the faces; screen readers still get the names.
  for (const r of choice.el.querySelectorAll("input")) r.ariaLabel = r.parentElement.textContent;
  choice.focus();
}

/// From one place to the next. The world waits until the next one can be drawn.
/// How long a part of loading took on this device the last time, so that the bar can move
/// at the right speed through what cannot be counted.
function lasted(part, guess, took) {
  let all = {};
  try { all = JSON.parse(localStorage.getItem("silence.loading")) ?? {}; } catch {}
  if (took) {
    all[part] = Math.round(took);
    try { localStorage.setItem("silence.loading", JSON.stringify(all)); } catch {}
  }
  return Math.min(30000, Math.max(300, all[part] || guess));
}

let arrived = null;
let travelling = false;
async function travel(number) {
  const to = places.byNumber(number);
  const from = places.byNumber(view.place).key;
  const ends = to.key.split("-");
  travelling = true;
  for (const box of [debug, tones]) if (box.isOpen()) box.close();
  input.letGo();
  music(places.tune(to));
  places.show(to.key, ends[1] ? "road" : "arrive", ends.find((e) => e !== from));
  coverSoon();
  await bring(to, (share) => places.progress(0.5 * share));
  places.progress(0.98, lasted("travel", 1500), true);
  const began = performance.now();
  await places.moving();
  const there = new Promise((done) => { arrived = done; });
  cover(false);
  game.command('{"do":"arrive"}');
  await there;
  arrived = null;
  // A few pictures of the new place are drawn under the painting before it fades.
  for (let i = 0; i < 4; i++) await new Promise(requestAnimationFrame);
  lasted("travel", 0, performance.now() - began);
  travelling = false;
  await places.done(pace);
  $("#game").focus();
  showGoal();
}

/// What one sees through the gateway from one place to another: its painting. At the edge
/// of a town that is the road, with the town it leads to small at its end.
async function distance(from, to) {
  const canvas = new OffscreenCanvas(480, 270);
  const c = canvas.getContext("2d", { willReadFrequently: true });
  const painting = async (p) => createImageBitmap(await (await fetch(places.files(p)[1])).blob(), { resizeWidth: 480, resizeHeight: 270, resizeQuality: "high" });
  const end = to.look && places.around(to).find((p) => p !== from);
  if (end) {
    c.drawImage(await painting(end), 150, 88, 180, 101);
    c.globalCompositeOperation = "destination-in";
    const soft = c.createRadialGradient(0, 0, 0.25, 0, 0, 1);
    soft.addColorStop(0, "#000");
    soft.addColorStop(1, "#0000");
    c.setTransform(76, 0, 0, 46, 240, 140);
    c.fillStyle = soft;
    c.fillRect(-9, -9, 18, 18);
    c.resetTransform();
    c.globalCompositeOperation = "destination-over";
  }
  c.drawImage(await painting(to), 0, 0);
  const d = c.getImageData(0, 0, 480, 270);
  return [480, new Uint8Array(d.data.buffer)];
}

/// Hands the ground and the sky of a place to the game.
async function bring(place, tell) {
  let done = 0;
  const sheets = await Promise.all(places.grounds(place).map(async (f) => {
    const sheet = await pixels(f);
    tell(++done / 2);
    return sheet;
  }));
  for (const sheet of sheets) game.add_sheet(...sheet);
  for (const to of places.around(place)) game.add_gate(to.number, ...await distance(place, to));
}

/// Fetches what the next places need, so that the way there is short, one file at a time.
const ahead = new Set();
let busyAhead = false;
async function lookAhead(all) {
  for (const place of all) for (const f of [...places.files(place), ...places.grounds(place), `music/${places.tune(place)}.mp3`]) ahead.add(f);
  if (busyAhead) return;
  busyAhead = true;
  // What is fetched before the offline copy is in charge would not be kept.
  if (!navigator.serviceWorker?.controller) {
    await Promise.race([navigator.serviceWorker ? new Promise((r) => navigator.serviceWorker.addEventListener("controllerchange", r, { once: true })) : 0,
      new Promise((r) => setTimeout(r, 15000))]);
  }
  for (const f of ahead) {
    if (!lookedUp.has(f)) await fetch(f).then((a) => a.blob()).then(() => lookedUp.add(f), () => {});
  }
  busyAhead = false;
}
const lookedUp = new Set();

/// Saves, shows that, and goes back to the main menu.
let left;
async function leave() {
  playing = false;
  zones.clear();
  resume();
  menu.close();
  input.letGo();
  input.free();
  root.classList.remove("still");
  pace();
  places.show(places.byNumber(view.demo ? 0 : view.place)?.key ?? place(), "leave");
  coverSoon();
  const saved = new Promise((done) => { left = done; });
  // The test level is never saved. The journey is as it was before.
  if (view.demo) game.command('{"do":"return"}');
  game.command('{"do":"save"}');
  places.progress(0.5);
  await saved;
  await places.done(() => {
    $("#hud").hidden = true;
    showTitle();
  });
  cover(false);
}

function begin() {
  playing = true;
  title.close();
  $("#hud").hidden = false;
  $("#game").focus();
  input.hold();
  showGoal();
  navigator.storage?.persist?.();
  pace();
}

let waiting = false;
menu.setup({
  view: () => view,
  command: (c) => { if (["demo", "return", "yard", "face", "hunt"].includes(c.do)) resume(); game.command(JSON.stringify(c)); waiting = true; },
  closed: () => back(),
  debug: () => { resume(); menu.close(); openDebug(); },
  tones: () => { resume(); menu.close(); openTones(); },
  playing: () => playing,
  leave,
});

const openDebug = () => { input.letGo(); input.free(); debug.open(); pace(); };
/// Both panels fit side by side. On a narrow screen one makes room for the other.
const openTones = () => { input.letGo(); input.free(); if (innerWidth < 760 && debug.isOpen()) debug.close(); tones.open(); pace(); };
tones.setup({
  send: () => debug.send(),
  ready: () => playing && !menu.isOpen(),
  open: openTones,
  closed: () => { pace(); if (!debug.isOpen()) $("#game").focus(); },
});
debug.setup({
  tones: () => openTones(),
  look: () => look(),
  filter: (table, blur) => game.set_filter(table, blur),
  command: (c) => game.command(JSON.stringify(c)),
  ready: () => playing && !menu.isOpen(),
  open: openDebug,
  closed: () => { pace(); $("#game").focus(); },
  mapped: () => settings.colours === "map" && !view?.demo,
});

function setMap(open, last = true) {
  if (!playing || open === mapOpen) return;
  mapOpen = open;
  if (open) { input.letGo(); input.free(); }
  apply();
  showGoal();
  if (!open && last) back();
}

/// Something over the game has closed. What was opened from the pause menu goes back there.
function back() {
  pace();
  root.classList.toggle("still", playing && (paused || busy() || mapOpen));
  if (!playing || busy() || mapOpen) return;
  if (paused) return pause.open();
  $("#game").focus();
  input.hold();
}

/// Everything stops: the world, the letters on the screen, and every sound.
function stop(held) {
  if (!playing || busy() || travelling || mapOpen) return;
  paused = true;
  input.letGo();
  input.free();
  silence(true);
  pause.open(held);
  root.classList.add("still");
  pace();
}
function resume() {
  paused = false;
  silence(false);
}

/// Opens one thing over the game, and closes whatever was open before.
function openOver(open) {
  input.letGo();
  input.free();
  for (const box of [debug, tones]) if (box.isOpen()) box.close();
  const was = paused;
  paused = false;
  for (const box of [menu, chat, pause]) if (box.isOpen()) box.close();
  setMap(false, false);
  paused = was;
  open();
  root.classList.toggle("still", playing);
  pace();
}
const openMenu = (tab) => openOver(() => menu.open(tab));
const openMap = () => openOver(() => setMap(true));
const openChat = () => openOver(chat.open);

pause.setup([
  ["Continue"], ["Inventory", () => openMenu("Inventory")], ["Skills", () => openMenu("Skills")], ["Map", openMap],
  ["Chat", openChat], ["Settings", () => openMenu("Settings")], ["Controls", () => openMenu("Controls")],
  ["Save and leave", () => leave()],
], (by) => {
  if (by && by !== "Continue") return;
  if (!playing || !paused || busy() || mapOpen) return;
  resume();
  back();
});
chat.setup(() => back());

/// Each key opens its window from anywhere in the game, and closes it again.
const toggle = (name) => () => (menu.isOpen() && menu.at() === name ? menu.close() : openMenu(name));
const TOGGLES = {
  inventory: toggle("Inventory"), skills: toggle("Skills"), settings: toggle("Settings"), controls: toggle("Controls"),
  menu: () => (menu.isOpen() ? menu.close() : openMenu()),
  map: () => (mapOpen ? setMap(false) : openMap()),
  chat: () => (chat.isOpen() ? chat.close() : openChat()),
  pause: () => (pause.isOpen() ? pause.close() : stop()),
};
for (const name of ["pause", "map"]) input.on(name, TOGGLES[name]);
input.on("lost", () => stop(true));
addEventListener("keydown", (e) => {
  const name = input.named(e.code);
  if (!input.WINDOWS.has(name) || e.repeat || e.ctrlKey || e.metaKey || e.altKey || !playing || travelling || debug.isOpen() || tones.isOpen()) return;
  // Enter presses the button that has the focus. Tab goes on moving through an open window.
  if (e.code === "Enter" && e.target.closest?.("button, input")) return;
  if (e.code === "Tab" && busy()) return;
  e.preventDefault();
  TOGGLES[name]();
});
/// What the player can say now. Picked by touch, mouse, number keys or directional pad.
function answers(says, old) {
  const box = $("#asks");
  const key = says.join("|") + old.join();
  if (box.dataset.key === key) return;
  box.dataset.key = key;
  box.hidden = !says.length;
  document.querySelector("#hud").style.setProperty("--rows", says.length);
  box.replaceChildren(...says.map((text, n) => {
    const b = document.createElement("button");
    b.classList.toggle("old", old[n] === true);
    b.type = "button";
    b.textContent = text;
    b.dataset.n = n + 1;
    b.addEventListener("click", () => answer(n));
    return b;
  }));
}
function answer(n) {
  if (!$("#asks").children[n]) return false;
  chat.add("You", $("#asks").children[n].textContent);
  game.command(JSON.stringify({ do: "answer", n }));
  $("#game").focus();
  return true;
}
input.on("answer", answer);
addEventListener("keydown", (e) => {
  const n = /^(?:Digit|Numpad)([1-6])$/.exec(e.code)?.[1];
  if (!n || e.repeat || e.ctrlKey || e.metaKey || e.altKey || !playing || busy() || !answer(n - 1)) return;
  e.preventDefault();
  e.stopImmediatePropagation();
}, true);

/// 2.5D or 3D, at any moment.
/// The wheel, two fingers or two keys move the camera closer or further away.
function zoom(by) {
  const to = Math.min(2.2, Math.max(0.75, settings.zoom * by));
  if (to === settings.zoom || !playing || mapOpen || view?.talk) return;
  settings.zoom = to;
  game.set_zoom(to);
  clearTimeout(keep);
  keep = setTimeout(() => change({ zoom: to }), 400);
}
let keep;
input.on("zoom", zoom);
input.on("further", () => zoom(1.15));
input.on("closer", () => zoom(1 / 1.15));

const turnView = () => { change({ view: settings.view === "3D" ? "2.5D" : "3D" }); $("#game").focus(); input.hold(); };
input.on("view", () => { if (!menu.isOpen() && !mapOpen) turnView(); });
$("#viewButton").addEventListener("click", () => { setMap(false); turnView(); });
addEventListener("keydown", (e) => {
  if (e.code !== "Escape" || e.repeat || e.defaultPrevented || !playing || busy()) return;
  // Without this, the same press would close what it has just opened.
  e.preventDefault();
  if (mapOpen) setMap(false);
  else stop();
});
$("#game").addEventListener("pointerdown", () => setMap(false));
input.listen($("#game"), () => playing && !busy());
$("#menuButton").addEventListener("click", () => { setMap(false); stop(); });
$("#mapButton").addEventListener("click", TOGGLES.map);
$("#near").addEventListener("click", () => input.tap("interact"));
document.addEventListener("visibilitychange", () => { input.letGo(); if (document.hidden) stop(); pace(); });

$("#spellsButton").addEventListener("click", () => {
  const open = root.classList.toggle("spells");
  $("#spellsButton").setAttribute("aria-expanded", open);
});

// Touch controls appear with the first touch and leave with the first key.
const touching = (yes) => { $("#touch").hidden = !yes; };
touching(matchMedia("(pointer: coarse)").matches);
addEventListener("pointerdown", (e) => touching(e.pointerType === "touch"), true);
addEventListener("keydown", () => touching(false), true);
// Browsers stay silent until the first press or tap.
for (const e of ["pointerdown", "pointerup", "keydown"]) addEventListener(e, wake, true);

// Offline play and installing.
if ("serviceWorker" in navigator && window.isSecureContext) {
  navigator.serviceWorker.register("sw.js").catch((e) => console.warn("offline copy:", e));
}
addEventListener("beforeinstallprompt", (e) => {
  e.preventDefault();
  install = e;
  if (title.isOpen()) showTitle();
});

/// A painting of the land as plain pixels, which is how the game wants it.
async function pixels(src) {
  const picture = await createImageBitmap(await (await fetch(src)).blob());
  const canvas = Object.assign(document.createElement("canvas"), { width: picture.width, height: picture.height });
  const pen = canvas.getContext("2d", { willReadFrequently: true });
  pen.drawImage(picture, 0, 0);
  return [picture.width, new Uint8Array(pen.getImageData(0, 0, picture.width, picture.height).data.buffer)];
}

async function boot() {
  // WebGPU needs neither this nor the shaders made ready below.
  const newer = Boolean(game.add_sculpted);
  if (!newer && !document.createElement("canvas").getContext("webgl2")) {
    throw new Error("This browser has no WebGL 2, which the game needs to draw.");
  }
  // One bar for everything: the drawings and letters of every screen, so none of
  // them appears late, then the game itself.
  // What arrives can be counted. Building the world cannot, so the bar takes as long for
  // that as it took the last time.
  const share = { drawings: 0, game: 0, shaders: 0 };
  const building = lasted("build", 3000);
  const fetching = lasted("fetch", 8000);
  const counted = Math.min(0.85, Math.max(0.35, 1 - building / (building + fetching)));
  const began = performance.now();
  const show = () => {
    // A large shader takes seconds, and the bar goes on slowly in the meantime.
    const waited = 0.97 * (1 - Math.exp(-2 * (performance.now() - began) / fetching));
    const sum = 0.15 * share.drawings + 0.35 * share.game + 0.5 * Math.max(share.shaders, waited);
    places.progress(counted * Math.min(0.99, sum));
  };
  const tell = (part, done) => { share[part] = done; show(); };
  const creeping = setInterval(show, 300);
  await places.first(place(), DRAWINGS);
  const download = async (cache) => {
    const answer = await fetch(new URL(GAME_FILE, import.meta.url), { cache });
    if (!answer.ok) throw new Error("The game could not be downloaded.");
    let bytes = 0;
    const passing = answer.body.pipeThrough(new TransformStream({
      transform(part, out) {
        bytes += part.length;
        tell("game", Math.min(1, bytes / GAME_SIZE));
        out.enqueue(part);
      },
    }));
    await init({ module_or_path: new Response(passing, { headers: { "content-type": "application/wasm" } }) });
  };
  let drawn = 0;
  const told = introduction($("#intro"), "ui/intro/").then((i) => { intro = i; });
  const pictures = DRAWINGS.filter((d) => d.endsWith(".webp"));
  await Promise.all([
    told,
    // A browser whose own store is full breaks off. Then it goes without that store.
    download("default").catch(() => download("no-store")),
    ...["400 1rem Gaegu", "700 1rem Gaegu", "700 1rem 'Gaegu as drawn'"].map((f) => document.fonts.load(f)),
    (newer ? Promise.resolve() : warmUp($("#game"), (done, all) => tell("shaders", done / all))).catch((e) => console.warn("shaders:", e)).then(() => tell("shaders", 1)),
    ...pictures.map((d) => places.fetched(d).then(() => tell("drawings", ++drawn / pictures.length))),
  ]);
  clearInterval(creeping);
  places.progress(0.98, building, true);
  lasted("fetch", 0, performance.now() - began);
  const built = performance.now();
  await places.moving();
  await bring(places.PLACES[place()] ?? places.byNumber(1), () => {});
  loaded = true;
  apply();
  onChange(() => { apply(); if (view && playing) hud(); });
  const saved = stored();
  try {
    game.start(saved ?? "");
  } catch (e) {
    if (!saved || !/save|JSON|missing|column/.test(String(e))) throw e;
    // Never throw an unreadable save away: set it aside and start fresh.
    localStorage.setItem(`${SAVE}.old-${Date.now()}`, saved);
    localStorage.removeItem(SAVE);
    game.start("");
  }
  gentle = null;
  apply();
  frame();
  await world;
  // The first pictures take the longest, so the painting stays until they are drawn.
  for (let i = 0; i < 4; i++) await new Promise(requestAnimationFrame);
  lasted("build", 0, performance.now() - built);
  await places.done(showTitle);
  pace();
  // On a home screen every place has to work offline. In a plain browser window that
  // would only cost a phone's data.
  const everything = () => navigator.serviceWorker?.ready.then(() => lookAhead([places.PLACES.noonstead, ...Object.values(places.PLACES)]));
  if (navigator.standalone || matchMedia("(display-mode: standalone)").matches) everything();
  addEventListener("appinstalled", everything);
}

boot().catch((e) => {
  console.error(e);
  places.done();
  $("#loading").hidden = false;
  setText($("#loading"), "The game could not start. " + (e?.message ?? e));
});
