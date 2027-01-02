# Making a piece of the world more detailed

The blacksmith's corner of Noonstead was the first (2 January 2027). Ondrej tried it on their own
computer: the picture rate is slightly higher overall, lower at the blacksmith, and stable. The
rest of the game follows piece by piece, in the same way.

1. **Sculpt twice.** `smithy.py` and `people.py` build each thing from the same code as a fine
   sculpture and as a lean mesh (`clay.Thing.fine`). People are made from distance fields.
   Nothing is downloaded. `homes.py` reads a town's simple houses from the game's own data and
   builds the detailed one around the same walls, roofs, windows, doors and colours, so the next
   house only needs its place in `HOMES` (and in `sculpt.rs` and `web/trial/trial.js`). What only
   the fine sculpture has, such as the tower's bricks, comes last, so that chance falls alike.
2. **Bake.** `make.py <folder> <names>` needs Blender as a Python module. It lays the fine relief
   onto the lean mesh and writes four files: `-paint.webp` (colours repainted with Ondrej's own
   brush strokes), `-relief.jpg` (slope in red and green, shade in corners in blue), `-stuff.webp`
   (rough, metal, glowing) and `.mesh`. Gaps between the pieces are filled with what is nearest,
   or things turn dark from afar. `make.py --look` takes a quick picture.
3. **Shade on the ground.** `make.py <folder> shade` bakes one soft sheet for the whole corner,
   `make.py <folder> <name>_shade` one for a thing that stands by itself.
4. **Place.** `game/app/src/sculpt.rs` stands everything up in the town and hides the simple
   things at the same spots. Places are in the town's own metres, `home` turns them into the world's.
5. **Light.** `game/app/src/sculpt.wesl`: the game's own sun, a sky from above and warm ground from
   below, a sunlit edge in strokes, and glow (HDR and bloom) for coals and hot iron. Sunlight is
   1.7 times as strong as on painted things, or plaster looks grey.
6. **Compare.** `SCULPTED=<folder> scripts/build.sh trial` builds `dist-trial/` with both looks and
   a button that counts pictures a second.

## Ground and trees

`ground.py <folder> web/ui/land/01.webp` draws the tiles with numpy alone: grass, road, cobbles,
dug earth and leaves, blade by blade and stone by stone. Each is a picture of how much lighter or
darker a dot is (half grey changes nothing) and one of its slope and height. `where-paint.webp`
says what lies where, read from the town's own painting, so every colour stays the painting's.

The game (`fine.rs`) stacks all tiles into one picture with layers, with smaller copies for afar.
`blob.wesl` mixes them only where they lie, lets the higher one win at the border, and draws one
coat of painted strokes instead of three, which pays for most of it. No triangle is added.

Crowns keep their shape: their stroke cards carry leaves instead. `trees.py` sculpts one trunk
with bark, roots and limbs, and every round tree shares it, turned and sized its own way. Bushes
carry the same leaves. Another town needs its own `where` picture.

What one thing may cost: a house 40,000 faces and 2048 dots, a person 23,000 faces, a small thing
1,000 to 15,000. The finished pictures of this corner lie in the project's files under
`browser-game/trial/`, not in the repository.

WebGPU is stricter than WebGL: no texture may have more smaller copies than its size allows, and a
shader may not measure a dot inside a branch without saying so (`web/trial/trial.js`).

Turning the camera must never change a thing. What it wears depends on how far the *player* is
from it (`detail.rs`), and nothing in 3D may write to `Look` while the camera moves, since that
repaints every material.
