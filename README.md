# Silence

A small action RPG drawn in brush strokes, switchable between 2.5D and 3D while playing
(key V). Only the map is 2D. It runs in the browser, on phones too, and works offline once installed.

**The idea to test:** a parry stores an *echo* of the attack you stopped. Your next
heavy attack lets every stored echo out in the shape of the attack it came from.

## Where things are

| Folder | What is in it |
| --- | --- |
| `game/core` | The rules: fighting, items, skills, saving. No graphics, fully tested. |
| `game/app` | The picture: draws the rules with Bevy and WebGL 2. |
| `game/desktop` | The Windows program: the finished game in a window of its own, and its installer. |
| `web` | The page: bars, menus, settings, input, sound, offline copy. |
| `tests` | Plays the finished game in a real browser. |
| `scripts` | Builds the game. |

Where to change something:

- How hard the game is: `game/core/src/tuning.rs`
- Enemies and their attack patterns: `game/core/src/enemy.rs`
- Quests and their answers: `game/core/src/quest.rs`; written by `scripts/quests.py` from the game design into `game/core/data/quests.json`. What people have heard about big encounters comes from the same script, in `rumours.json`
- The first big enemy, and how it falls apart: `game/core/src/stook.rs`
- How bees choose whom to follow: `game/core/src/swarm.rs`
- What the third blow of each character does: `game/core/src/thirds.rs`
- The places, and everything that stands in them: `game/core/src/land.rs`; the 25 towns and 43 roads are written from Ondrej's maps by `scripts/towns.py` and `scripts/roads.py` into `game/core/data`, their grounds by `scripts/ground.py` into `web/ui/land`, and raised as 3D things in `game/app/src/places.rs`
- The colours of the maps, and the earlier look kept beside them: `LOOK` in `web/settings.js`
- Spirit healers, what they say, their hidden price and their deaths: `game/core/src/healer.rs`
- What the page shows, and when health is felt: `web/main.js`, `web/style.css`
- The seven abilities: `game/core/src/abilities.rs`; their keys: `web/settings.js`
- Nights in a town, and the white tower: `game/core/src/night.rs`, `game/core/src/tower.rs`; what they look like in the files of the same name in `game/app/src`
- Weapons and echoes: `game/core/src/combat.rs`
- Gradient maps, patterns and blend modes of each thing: `game/app/src/recipes.rs`
- Things built out of strokes, edges included: `game/app/src/brushwork.rs`
- The paintings that draw themselves while loading, travelling and leaving: `web/places.js`, `web/draw-in.js`, `web/places.css`; their files in `web/ui/places` come from `scripts/screens.py`
- The music, a tune for each town and each kind of road: `web/sound.js`, `web/music`, taken over by `scripts/music.py`
- The main menu "By the fire": `web/title.js`, `web/title.css`, `web/ui/title`
- The character choice and introductions, taken over as drawn by `scripts/screens.sh`: `web/ui/choice`, `web/ui/intro`
- The twelve characters: what they carry in `game/core/src/who.rs`, what they wear in `game/app/src/dress.rs`
- The menu screens: `web/menu.js`, `web/menu.css`; the drawn look of everything else: `web/drawn.css`; all drawings in `web/ui` come from `scripts/interface.py`
- How few corners each 3D model needs to look the same: `scripts/models.py` measures it, `game/app/data/models.json` keeps it, `game/app/src/detail.rs` uses it, and gives far things fewer strokes
- Brush strokes cut from Ondrej's art: `scripts/strokes.py` (sheets) and `scripts/dabs.py` (single ones)
- The trial of a more detailed look on WebGPU, which today's game does not use: `scripts/sculpt` sculpts the blacksmith's corner and takes its pictures, `game/app/src/sculpt.rs` shows it (feature `rich`), `web/trial` compares; built by `scripts/build.sh trial`
- Colour curves, blurred layers and their gradient maps over the whole picture: `web/debug.js` (debug panel, F2), `game/app/src/filter.rs`
- Blur masks and how they are drawn: `game/app/src/look.rs`, `game/app/src/blob.wesl`

## Run it

```sh
cargo install wasm-bindgen-cli --version 0.2.132 --locked   # once
./scripts/build.sh
python3 -m http.server -d dist 8000                          # open http://localhost:8000
```

Tests: `cargo test -p rpg-core` for the rules, and after a build `node tests/browser.mjs`
for the browser (needs `npm install --no-save playwright`).

Windows installer: the workflow "Windows installer" makes an MSI with WiX, installs it, opens the
game and removes it again. The zip is at the bottom of the run's page.
