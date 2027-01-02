"""Turns a copy of the finished page into the page of the trial: python3 page.py <folder>"""
import pathlib
import sys

at = pathlib.Path(sys.argv[1])
page = (at / "main.js").read_text()


def put(old, new):
    global page
    assert page.count(old) == 1, old
    page = page.replace(old, new)


put('import init, * as game from "./game.js";\n', 'import { trial, which, most } from "./trial/trial.js";\n')
put('import { play, wake, music, hush, silence } from "./sound.js";\n', """import { play, wake, music, hush, silence } from "./sound.js";

await most();
const NEW = (await which()) === "new";
const game = await import(NEW ? "./new.js" : "./game.js");
const init = game.default;
let held = false;
""")
put('const GAME_FILE = "game_bg.wasm";', 'const GAME_FILE = NEW ? "new_bg.wasm" : "game_bg.wasm";')
put("    keepUp(rate);", "    if (!held) keepUp(rate);")
put("  await places.done(showTitle);\n", """  await places.done(showTitle);
  trial(game, {
    playing: () => playing,
    look: (around, down) => { if (settings.view !== "3D") change({ view: "3D" }); input.turn[0] = around; input.turn[1] = down; },
    arrived: async () => { while (travelling || document.querySelector("#place.on")) await new Promise((r) => setTimeout(r, 200)); },
    busy: () => busy() || travelling || Boolean(document.querySelector("#place.on")),
    enter: async () => {
      if (stored()) return login();
      wake();
      title.close();
      game.command(JSON.stringify({ do: "begin", who: "fighter" }));
      waiting = true;
      begin();
    },
    hold: (on) => { held = on; eased = 0; game.set_ease(0); fit(); },
  });
""")
sizes = [(at / name).stat().st_size for name in ("new_bg.wasm", "game_bg.wasm")]
put(f'const GAME_SIZE = Number("{sizes[1]}");', f"const GAME_SIZE = NEW ? {sizes[0]} : {sizes[1]};")
(at / "main.js").write_text(page)
# No offline copy: the trial is only looked at.
(at / "sw.js").unlink()
