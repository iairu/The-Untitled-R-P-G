//! The only place where the page and the game talk to each other.
//!
//! The page sends inputs, menu choices and settings in; it reads one small
//! JSON picture of the player and a list of things that just happened.

use crate::filter::Filter;
use crate::look::Look;
use rpg_core::math::v2;
use rpg_core::world::Save;
use rpg_core::{Command, Input};
use std::cell::RefCell;
use wasm_bindgen::prelude::*;

#[derive(Default)]
pub struct Bridge {
    pub input: Input,
    pub commands: Vec<Command>,
    pub look: Option<Look>,
    pub filter: Option<Filter>,
    pub speed: f32,
    pub paused: bool,
    /// How much detail the distance gives up, from 0 to 1.
    pub ease: f32,
    /// Something covers the whole world, so it need not be drawn.
    pub covered: bool,
    /// A menu is open: nothing at all moves, not even the leaves.
    pub still: bool,
    pub start_from: Option<Save>,
    /// The paintings of a place, as the page read them: width and pixels.
    pub sheets: Vec<(u32, Vec<u8>)>,
    /// What one sees through the gateways: the number of the place each leads to, width
    /// and pixels.
    pub gates: Vec<(usize, u32, Vec<u8>)>,
    /// The sculpted things of the trial, and whether they are shown.
    #[cfg(feature = "rich")]
    pub sculpted: Vec<crate::sculpt::Raw>,
    #[cfg(feature = "rich")]
    pub detailed: bool,
    /// Where the 3D camera looks: around, and down.
    pub turn: (f32, f32),
    /// How much further away the camera stands than usual, less one.
    pub zoom: f32,
    pub view: String,
    pub notes: Vec<String>,
    pub save: String,
}

thread_local! {
    pub static BRIDGE: RefCell<Bridge> = RefCell::new(Bridge {
        speed: 1.0,
        paused: true,
        ..Default::default()
    });
}

pub fn with<T>(f: impl FnOnce(&mut Bridge) -> T) -> T {
    BRIDGE.with_borrow_mut(f)
}

/// Held buttons, one bit each. The page uses the same numbers.
const ATTACK: u32 = 1;
const GUARD: u32 = 2;
const SPRINT: u32 = 4;
const DODGE: u32 = 8;
const INTERACT: u32 = 16;
const EAT: u32 = 32;
/// The first of seven bits, one per ability.
const ABILITY: u32 = 64;
const THROW: u32 = ABILITY << 7;
const JUMP: u32 = ABILITY << 8;

/// `pressed` holds buttons that went down since the last call; they stay set
/// until the rules have seen them, so a quick tap is never lost.
#[wasm_bindgen]
pub fn set_input(mx: f32, my: f32, aim_x: f32, aim_y: f32, held: u32, pressed: u32) {
    with(|b| {
        let i = &mut b.input;
        let mv = v2(mx, my);
        i.mv = if mv.is_finite() { mv } else { v2(0.0, 0.0) };
        let aim = v2(aim_x, aim_y);
        i.aim = (aim.is_finite() && aim.len() > 0.01).then_some(aim);
        i.attack = (held | pressed) & ATTACK != 0;
        i.guard = (held | pressed) & GUARD != 0;
        i.sprint = held & SPRINT != 0;
        i.dodge |= pressed & DODGE != 0;
        i.jump |= pressed & JUMP != 0;
        i.interact |= pressed & INTERACT != 0;
        i.eat |= pressed & EAT != 0;
        i.throw |= pressed & THROW != 0;
        i.ability =
            (0..rpg_core::abilities::COUNT).find(|n| pressed & (ABILITY << n) != 0).or(i.ability);
    });
}

/// A menu choice, for example `{"do":"equip","id":4}`.
#[wasm_bindgen]
pub fn command(json: &str) -> Result<(), JsError> {
    let c: Command = serde_json::from_str(json)?;
    with(|b| b.commands.push(c));
    Ok(())
}

#[wasm_bindgen]
pub fn set_look(
    map: bool,
    blend: u32,
    step: u32,
    strokes: f32,
    rich: f32,
    reds: f32,
    blur: f32,
    contrast: bool,
    calm: bool,
    bars: bool,
    mapped: bool,
    deep: bool,
    far: bool,
    glow: bool,
) {
    let near = |v: f32, low: f32, high: f32| if v.is_finite() { v.clamp(low, high) } else { 1.0 };
    with(|b| {
        b.look = Some(Look {
            flat_goal: map as u32 as f32,
            flat: 0.0,
            blend: blend.min(2),
            step: step.min(2),
            strokes: near(strokes, 0.0, 2.0),
            rich: near(rich, 0.0, 2.0),
            reds: near(reds, 0.0, 1.0),
            blur: near(blur, 0.3, 3.0),
            contrast,
            calm,
            bars,
            far,
            glow,
            mapped,
            deep_goal: deep as u32 as f32,
            ..Look::default()
        })
    });
}

/// One painting of the next place, as plain pixels: first the ground, then the sky.
#[wasm_bindgen]
pub fn add_sheet(wide: u32, pixels: Vec<u8>) {
    if wide > 0 && !pixels.is_empty() && pixels.len().is_multiple_of(wide as usize * 4) {
        with(|b| b.sheets.push((wide, pixels)));
    }
}

/// The view through a gateway to the place with this number.
#[wasm_bindgen]
pub fn add_gate(place: usize, wide: u32, pixels: Vec<u8>) {
    if wide > 0 && !pixels.is_empty() && pixels.len().is_multiple_of(wide as usize * 4) {
        with(|b| b.gates.push((place, wide, pixels)));
    }
}

/// One sculpted thing: its mesh and its three pictures, as plain pixels.
#[cfg(feature = "rich")]
#[wasm_bindgen]
pub fn add_sculpted(
    name: String,
    mesh: Vec<u8>,
    wide: u32,
    paint: Vec<u8>,
    relief: Vec<u8>,
    small: u32,
    stuff: Vec<u8>,
) {
    let pictures = [(wide, paint), (wide, relief), (small, stuff)];
    with(|b| b.sculpted.push(crate::sculpt::Raw { name, mesh, pictures }));
}

#[cfg(feature = "rich")]
#[wasm_bindgen]
pub fn set_detailed(on: bool) {
    with(|b| b.detailed = on);
}

/// How far the camera stands away: 1 is the usual distance.
#[wasm_bindgen]
pub fn set_zoom(far: f32) {
    if far.is_finite() {
        with(|b| b.zoom = far.clamp(0.7, 2.4) - 1.0);
    }
}

/// Turns the 3D camera: radians around the player, and down onto them.
#[wasm_bindgen]
pub fn set_turn(around: f32, down: f32) {
    if around.is_finite() && down.is_finite() {
        with(|b| b.turn = (around, down.clamp(-0.1, 1.2)));
    }
}

/// Colour curves for the whole picture: red, green and blue for each step from
/// black to white. Then its three layers, blurred up and down, left and right, and
/// up and down again: channel, size, opacity, saturation, strength of the gradient map and the
/// map's dark, middle and light colour. Anything else is ignored.
#[wasm_bindgen]
pub fn set_filter(table: &[f32], layers: &[f32]) {
    if let Some(filter) = Filter::read(table, layers) {
        with(|b| b.filter = Some(filter));
    }
}

#[wasm_bindgen]
pub fn set_pace(speed: f32, paused: bool, covered: bool, still: bool) {
    with(|b| {
        b.speed = if speed.is_finite() { speed.clamp(0.3, 1.0) } else { 1.0 };
        b.paused = paused;
        b.covered = covered;
        b.still = still;
    });
}

/// How much detail distant things give up, so that a slower device keeps up.
#[wasm_bindgen]
pub fn set_ease(ease: f32) {
    with(|b| b.ease = if ease.is_finite() { ease.clamp(0.0, 1.0) } else { 0.0 });
}

#[wasm_bindgen]
pub fn view() -> String {
    with(|b| b.view.clone())
}

/// Takes everything that happened since the last call, as a JSON list.
#[wasm_bindgen]
pub fn take_notes() -> String {
    with(|b| format!("[{}]", std::mem::take(&mut b.notes).join(",")))
}

/// The newest save, or an empty text when nothing changed.
#[wasm_bindgen]
pub fn take_save() -> String {
    with(|b| std::mem::take(&mut b.save))
}

/// Starts the game from a save. An unreadable or newer save is refused, so the
/// page can keep it instead of writing over it.
#[wasm_bindgen]
pub fn start(save: &str) -> Result<(), JsError> {
    if !save.is_empty() {
        let s: Save = serde_json::from_str(save)?;
        if s.version != rpg_core::world::SAVE_VERSION {
            return Err(JsError::new("this save is from another version of the game"));
        }
        with(|b| b.start_from = Some(s));
    }
    crate::run();
    Ok(())
}
