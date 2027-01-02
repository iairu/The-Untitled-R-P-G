//! The browser game: draws the rules from `rpg-core` and listens to the page.
#![recursion_limit = "256"]

mod actors;
mod air;
mod bridge;
mod brushwork;
mod detail;
mod dress;
mod edges;
mod face;
mod far;
mod filter;
#[cfg(feature = "rich")]
mod fine;
mod fishing;
mod flame;
mod garden;
mod hunter;
mod look;
mod loot;
mod night;
mod papers;
mod places;
mod props;
mod recipes;
mod ripples;
#[cfg(feature = "rich")]
mod sculpt;
mod sky;
mod stage;
mod tower;

use bevy::prelude::*;
use bevy::window::WindowResolution;
use bridge::with;
use look::{Look, smooth};
use rpg_core::abilities::{ABILITIES, LEVELS};
use rpg_core::hunter::HABITS;
use rpg_core::items::{FIRST, RARITIES};
use rpg_core::math::V2;
use rpg_core::skills::{SKILLS, open};
use rpg_core::weapons::weapon;
use rpg_core::who::Who;
use rpg_core::{Event, STEP, World as Rules};
use serde_json::{Value, json};

/// The rules, and what happened during this frame.
#[derive(Resource)]
pub struct Game {
    pub rules: Rules,
    pub events: Vec<Event>,
    left_over: f32,
    /// Seconds of slow motion left, after a parry.
    slow: f32,
}

fn run() {
    let rules = match with(|b| b.start_from.take()) {
        Some(save) => Rules::from_save(save),
        None => Rules::new(2026),
    };
    let mut app = App::new();
    app.insert_resource(Game { rules, events: vec![], left_over: 0.0, slow: 0.0 })
        .insert_resource(ClearColor(Color::srgb_u8(168, 190, 200)))
        .add_plugins(DefaultPlugins.set(WindowPlugin {
            primary_window: Some(Window {
                canvas: Some("#game".into()),
                fit_canvas_to_parent: true,
                // The page handles keys, mouse and touch.
                prevent_default_event_handling: false,
                resolution: WindowResolution::default(),
                ..default()
            }),
            ..default()
        }))
        .add_plugins((
            look::LookPlugin,
            detail::DetailPlugin,
            filter::FilterPlugin,
            stage::StagePlugin,
            places::PlacesPlugin,
            edges::EdgesPlugin,
            flame::FlamePlugin,
            sky::SkyPlugin,
            air::AirPlugin,
            far::FarPlugin,
            ripples::RipplesPlugin,
            (
                actors::ActorsPlugin,
                fishing::FishingPlugin,
                hunter::HunterPlugin,
                night::NightPlugin,
                tower::TowerPlugin,
            ),
            (garden::GardenPlugin, papers::PapersPlugin),
        ))
        .add_systems(PreUpdate, advance)
        .add_systems(Update, rest_eyes)
        .add_systems(Last, tell_page);
    #[cfg(feature = "rich")]
    app.add_plugins((sculpt::SculptPlugin, fine::FinePlugin));
    app.run();
}

fn advance(mut time: ResMut<Time<Virtual>>, mut game: ResMut<Game>, mut look: ResMut<Look>) {
    let still = with(|b| b.still);
    if still != time.is_paused() {
        if still { time.pause() } else { time.unpause() }
    }
    let game = &mut *game;
    game.events.clear();
    let (mut input, commands, new_look, ease) =
        with(|b| (b.input, std::mem::take(&mut b.commands), b.look.take(), b.ease));
    let (speed, paused) = with(|b| (b.speed, b.paused));
    if let Some(l) = new_look {
        let Look { flat, pale, deep, light, away, .. } = *look;
        look.set_if_neq(Look { flat, pale, deep, light, away, ease, ..l });
    } else if look.ease != ease {
        look.ease = ease;
    }
    for c in commands {
        game.rules.command(c);
    }
    if !paused {
        let mut dt = time.delta_secs().min(0.1) * speed;
        if game.slow > 0.0 && !look.calm {
            game.slow -= time.delta_secs();
            dt *= 0.35;
        }
        game.left_over += dt;
        let mut stepped = false;
        while game.left_over >= STEP {
            game.left_over -= STEP;
            game.rules.step(input);
            input.taken();
            stepped = true;
        }
        if stepped {
            with(|b| {
                b.input.taken();
            });
        }
    }
    game.events = std::mem::take(&mut game.rules.events);
    if game.events.iter().any(|e| matches!(e, Event::Parried { .. })) {
        game.slow = 0.14;
    }
}

/// Draws nothing while the main menu covers the world. That saves the battery.
fn rest_eyes(mut camera: Single<&mut Camera, With<Camera3d>>) {
    let open = with(|b| !b.covered);
    if camera.is_active != open {
        camera.is_active = open;
    }
}

/// Turns what happened into notes the page can show, play and read out.
fn note(event: &Event, screen: &dyn Fn(V2) -> Value) -> Option<Value> {
    Some(match event {
        Event::Swing { heavy, round } => {
            json!({"k": if *heavy { "heavy" } else if *round { "round" } else { "swing" }})
        }
        Event::Struck { .. } => json!({"k": "struck"}),
        Event::Splash { deep } => json!({"k": if *deep { "deep" } else { "wade" }}),
        Event::Jumped => json!({"k": "jump"}),
        Event::Landed => json!({"k": "land"}),
        Event::Drowned => json!({"k": "drowned"}),
        Event::Dash => json!({"k": "dash"}),
        Event::Combo { count } => json!({"k": "combo", "n": count}),
        Event::Flow => json!({"k": "flow"}),
        Event::Crash { .. } => json!({"k": "crash"}),
        Event::Caw => json!({"k": "caw"}),
        Event::Toll => json!({"k": "toll"}),
        Event::Stole => json!({"k": "stole"}),
        Event::Hit { at, amount, heavy } => {
            json!({"k": "hit", "at": screen(*at), "n": amount, "heavy": heavy})
        }
        Event::Hurt { at, amount } => json!({"k": "hurt", "at": screen(*at), "n": amount}),
        Event::Blocked { .. } => json!({"k": "block"}),
        Event::Parried { at, shape } => {
            json!({"k": "parry", "at": screen(*at), "text": shape.name()})
        }
        Event::Released { shapes, .. } => {
            json!({"k": "release", "n": shapes.len()})
        }
        Event::Ring { friendly, .. } => json!({"k": if *friendly { "ring" } else { "slam" }}),
        Event::Died { foe, .. } => json!({"k": "died", "text": foe.stats().name}),
        Event::LevelUp { level } => json!({"k": "level", "n": level}),
        Event::Got { text } => json!({"k": "got", "text": text}),
        Event::Rested => json!({"k": "rest"}),
        Event::Yard => json!({"k": "yard"}),
        Event::Fishing { sign, .. } => json!({"k": format!("fish{sign:?}")}),
        Event::Caught { text, long } => json!({"k": "caught", "text": text, "long": long}),
        Event::Nailed { .. } => json!({"k": "nailed"}),
        Event::Torn { .. } => json!({"k": "torn"}),
        Event::Law { words } => json!({"k": "law", "words": words}),
        Event::Obeyed { at, words } => json!({"k": "obeyed", "at": screen(*at), "text": words}),
        Event::Lifted { .. } => json!({"k": "lifted"}),
        Event::Fell => json!({"k": "fell"}),
        Event::Over => json!({"k": "over"}),
        Event::Began => json!({"k": "began"}),
        Event::HealerHurt { died, .. } => json!({"k": if *died { "lost" } else { "healerHurt" }}),
        Event::Cast { ability, .. } => json!({"k": "cast", "n": ability}),
        Event::NotReady { ability, left } => {
            json!({"k": "wait", "n": ability, "left": left.ceil()})
        }
        Event::Ate => json!({"k": "eat"}),
        Event::Leave { place } => json!({"k": "leave", "n": place}),
        Event::Arrived => json!({"k": "arrived"}),
        Event::Say { text } => json!({"k": "say", "text": text}),
        Event::Burst { .. } => json!({"k": "burst"}),
        Event::TooLate => json!({"k": "late"}),
        Event::Clue { opens } => json!({"k": "clue", "n": *opens as u32}),
        Event::Learned => json!({"k": "learned"}),
        Event::Taught { ability } => json!({"k": "taught", "n": ability}),
        Event::Puff { .. } => json!({"k": "puff"}),
        Event::Saved => return None,
    })
}

fn tell_page(
    game: Res<Game>,
    camera: Single<(&Camera, &GlobalTransform), With<Camera3d>>,
    mut frame: Local<u32>,
) {
    let (camera, eye) = *camera;
    let screen = |p: V2| -> Value {
        match camera.world_to_viewport(eye, stage::ground(p) + Vec3::Y * 1.4) {
            Ok(v) => json!([v.x as i32, v.y as i32]),
            Err(_) => Value::Null,
        }
    };
    let rules = &game.rules;
    let notes: Vec<String> =
        game.events.iter().filter_map(|e| note(e, &screen)).map(|v| v.to_string()).collect();
    let save = (game.events.contains(&Event::Saved))
        .then(|| serde_json::to_string(&rules.save()).unwrap_or_default());

    // Bars do not need more than twenty updates a second.
    *frame += 1;
    let view = (*frame % 3 == 1 || !game.events.is_empty()).then(|| picture(rules).to_string());
    with(|b| {
        b.notes.extend(notes);
        // A page in the background does not collect notes. Keep only the newest.
        let extra = b.notes.len().saturating_sub(200);
        b.notes.drain(..extra);
        if let Some(s) = save {
            b.save = s;
        }
        if let Some(v) = view {
            b.view = v;
        }
    });
}

fn item(i: &rpg_core::items::Item, who: Who) -> Value {
    json!({
        "id": i.id,
        "name": if i.id == FIRST { who.carries().0.into() } else { i.name() },
        "own": i.id == FIRST,
        "kind": i.kind.name(),
        "rarity": i.rarity as usize,
        "junk": i.junk,
        "sign": i.past.as_ref().map(|p| p.story.sign()),
        "past": i.past.as_ref().filter(|p| p.told() && !p.story.large()).map(|p| p.story.name()),
        "power": i.power,
        "trait": i.special.map(|t| t.text()),
        "moves": i.kind.fights().then(|| {
            let w = weapon(i.kind);
            json!({"idea": w.idea, "ways": [w.normal, w.charged, w.sprinting]})
        }),
    })
}

/// The training yard: who can stand there, how the fight goes, and what Bertil says.
fn yard(w: &Rules, y: &rpg_core::yard::Yard) -> Value {
    use rpg_core::yard::{ALL_BETS, Beat, STAKE};
    let (coins, bets) = w.purse();
    json!({
        "on": y.on,
        "said": y.said,
        "met": w.met().iter().map(|f| json!({"id": f, "name": f.stats().name})).collect::<Vec<_>>(),
        "shadow": y.shadow,
        "time": y.time, "dealt": y.dealt.round(), "hits": y.hits,
        "beat": y.beat.map(|b| match b {
            Beat::Early(t) => format!("{t:.2} s too early"),
            Beat::Right(t) => format!("right, {t:.2} s before the blow"),
            Beat::Late(t) => format!("{t:.2} s too late"),
        }),
        "bet": y.bet.map(|b| json!({"id": b.0, "name": b.0.about().0, "stake": b.1})),
        "limit": y.limit,
        "coins": coins, "bets": bets, "most": STAKE,
        "kinds": ALL_BETS.map(|b| json!({
            "id": b, "name": b.about().0, "rule": b.about().1, "pays": b.about().2,
        })),
    })
}

/// The slips one has found, the law in hand, and what hangs here.
fn laws(w: &Rules) -> Option<Value> {
    use rpg_core::laws::{Slip, found};
    let (who, must) = found(&w.heard.slips);
    (!w.heard.slips.is_empty()).then(|| {
        json!({
            "who": who.iter().map(|x| json!([x, Slip::Who(*x).words()])).collect::<Vec<_>>(),
            "must": must.iter().map(|x| json!([x, Slip::Must(*x).words()])).collect::<Vec<_>>(),
            "hand": w.hero.law,
            "up": w.laws().map(|n| n.words()).collect::<Vec<_>>(),
            "nails": w.nails(),
            "counts": w.lawful(),
        })
    })
}

fn picture(w: &Rules) -> Value {
    let (h, b) = (&w.hero, &w.body);
    let item = |i: &rpg_core::items::Item| item(i, h.who);
    let boss = w
        .foes
        .iter()
        .find(|f| f.foe == rpg_core::enemy::Foe::Warden && f.in_fight())
        .map(|f| (f.foe, f.health / f.max_health))
        .or(w.straw_left().map(|left| (rpg_core::enemy::Foe::Stook, left)))
        .map(|(foe, left)| json!({"name": foe.stats().name, "health": left}));
    json!({
        "at": [b.at.x, b.at.y],
        // East and south, as on a map.
        "facing": [(b.facing.x * 100.0).round() / 100.0, (b.facing.y * 100.0).round() / 100.0],
        "health": b.health.ceil(),
        "maxHealth": h.max_health(),
        "stamina": b.stamina,
        "combo": b.combo,
        "xp": h.xp as f32 / h.xp_needed() as f32,
        "level": h.level,
        "points": h.points_left(),
        "meals": h.meals,
        "echoes": b.echoes.iter().map(|e| e.shape.name()).collect::<Vec<_>>(),
        "echoSlots": h.max_echoes(),
        "primed": b.primed > 0.0,
        "goal": w.goal(),
        "near": w.nearby(),
        // What somebody says. The price is never sent to the page.
        "talk": w.talk.as_ref().map(|t| t.now()),
        // Answers to pick from, once everything is said.
        "asks": w.talk.as_ref().filter(|t| t.last()).map(|t| &t.asks),
        // Which of them were said before.
        "old": w.talk.as_ref().filter(|t| t.last()).map(|t| &t.old),
        "speaker": w.speaker().map(|s| s.0),
        "place": w.land().index(),
        "part": w.part(),
        "under": rpg_core::zones::zone(&w.land().id).map_or("", |z| &z.under),
        "pressed": w.pressed(),
        // Why one cannot go on here, and the numbers of the places one can reach from here.
        "notice": w.notice,
        // Only a hint on how to fish, which stays out of the way.
        "hint": w.hint(),
        "ways": w.ways(),
        "spirit": b.spirit,
        "over": w.over(),
        "demo": w.in_demo(),
        "yard": w.yard.as_ref().map(|y| yard(w, y)),
        "laws": laws(w),
        // Only the test level shows what somebody has written down.
        "hunt": w.hunter.as_ref().filter(|_| w.in_demo()).map(|h| json!({
            "log": HABITS.map(|a| json!([a, w.heard.watched.iter().filter(|b| a == **b).count()])),
            "brings": h.brings, "seen": h.seen,
        })),
        "abilities": ABILITIES.iter().zip(b.rests).enumerate().map(|(i, (a, left))| json!({
            "can": w.can(i), "from": LEVELS[i],
            "keys": a.keys, "name": a.name, "text": a.text, "rest": a.rest, "left": left.ceil(),
        })).collect::<Vec<_>>(),
        "boss": boss,
        "who": h.who.name(),
        "third": h.who.third(),
        "weapon": item(&h.weapon),
        "armor": h.armor.as_ref().map(item),
        "charm": h.charm.as_ref().map(item),
        "tool": h.tool.as_ref().map(item),
        "catch": h.catch.iter().map(|c| json!({
            "name": rpg_core::fish::fish(&c.id).map_or("", |f| &f.name), "long": c.long,
        })).collect::<Vec<_>>(),
        "bag": h.bag.iter().map(item).collect::<Vec<_>>(),
        "scrap": h.scrap,
        "hurry": w.hurry().map(f32::ceil),
        "fire": w.by_the_fire(),
        "seeds": h.seeds.iter().map(|(s, n)| json!({
            "id": s, "name": s.name(), "count": n, "hand": h.hand == Some(*s),
            "thrown": s.thrown(), "eaten": s.eaten(),
        })).collect::<Vec<_>>(),
        "pockets": h.pockets,
        "supper": h.supper.and_then(|s| s.eaten()),
        "forgeCost": rpg_core::items::FORGE_COST,
        "rarities": RARITIES.map(|r| format!("{r:?}")),
        "kinds": ["Like yours", "Another weapon", "Armour", "Charm"],
        "skills": SKILLS.iter().enumerate().map(|(i, s)| json!({
            "id": s.id, "branch": s.branch, "name": s.name, "text": s.text,
            "known": h.knows(s.id), "open": open(i, &h.known),
        })).collect::<Vec<_>>(),
    })
}

/// How far the world has folded flat, from 0 (the game) to 1 (the map).
pub fn flatness(look: &Look) -> f32 {
    smooth(look.flat)
}
