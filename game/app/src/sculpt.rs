//! The trial of a more detailed look: the blacksmith's corner of Noonstead, and piece by
//! piece what stands around it, as sculpted models that wear pictures of their own colour
//! and relief. They are made by `scripts/sculpt/`, and the page hands them over. Only the
//! WebGPU build has them.

use crate::Game;
use crate::bridge::with;
use crate::fine::Fine;
use crate::flame::Burns;
use crate::look::{Look, MEADOW_LIGHT, Paint, sheet, smooth};
use crate::places::{Tree, Wood};
use crate::stage::Stands;
use bevy::asset::{RenderAssetUsages, embedded_asset};
use bevy::camera::Hdr;
use bevy::light::{NotShadowCaster, NotShadowReceiver};
use bevy::mesh::{Indices, PrimitiveTopology};
use bevy::pbr::{ExtendedMaterial, MaterialExtension};
use bevy::platform::collections::HashMap;
use bevy::post_process::bloom::{Bloom, BloomCompositeMode, BloomPrefilter};
use bevy::prelude::*;
use bevy::render::render_resource::*;
use bevy::shader::ShaderRef;
use rpg_core::land::NOONSTEAD;
use rpg_core::math::{V2, v2};

pub type SculptMaterial = ExtendedMaterial<StandardMaterial, Sculpted>;

#[derive(Asset, AsBindGroup, TypePath, Clone)]
pub struct Sculpted {
    /// What shade multiplies with, and how far from the camera things begin to blur.
    #[uniform(100)]
    shade: Vec4,
    /// How sunlight tints, and how rich the air is.
    #[uniform(100)]
    sun: Vec4,
    /// How flat the view is, how pale a spirit sees it, whether the leaves' wind blows, and
    /// 1 for the soft shade that lies on the ground.
    #[uniform(100)]
    more: Vec4,
    #[texture(101)]
    #[sampler(102)]
    relief: Handle<Image>,
    #[texture(103)]
    stuff: Handle<Image>,
    #[texture(104)]
    dabs: Handle<Image>,
}

impl MaterialExtension for Sculpted {
    fn fragment_shader() -> ShaderRef {
        "embedded://rpg_app/sculpt.wesl".into()
    }
}

/// One thing as the page read it: the mesh, then its colours, its relief and what it is made of.
pub struct Raw {
    pub name: String,
    pub mesh: Vec<u8>,
    pub pictures: [(u32, Vec<u8>); 3],
}

#[derive(Resource, Default)]
struct Models {
    all: HashMap<String, (Handle<Mesh>, Handle<SculptMaterial>)>,
    /// Where something sculpted stands in place of something simple.
    standing: Vec<V2>,
    shown: Option<(bool, usize)>,
}

/// Everything that belongs to the new look of the corner.
#[derive(Component)]
struct New;

/// The arm with the hammer, and the head.
#[derive(Component)]
enum Moves {
    Arm,
    Head,
    Body,
}

/// The light of the coals.
#[derive(Component)]
struct Coals(f32);

/// What the simple corner has where the sculpted one stands.
const OLD: [V2; 5] =
    [v2(10.0, -22.86), v2(6.1, -27.0), v2(4.9, -25.0), v2(8.6, -27.4), v2(3.4, -25.6)];
const SMITH: V2 = v2(4.99, -25.60);
/// From Noonstead's own metres to those of the whole world.
fn home(at: V2) -> V2 {
    NOONSTEAD.mid + at
}

/// The smith's corner appears all at once, when this much of it is here.
const CORNER: [&str; 9] =
    ["house", "forge", "anvil", "rack", "yard", "shade", "smith_body", "smith_head", "smith_arm"];
/// What stands by itself, each with a sheet of its own shade, as in `scripts/sculpt/homes.py`.
const HOMES: [(&str, V2); 7] = [
    ("home_w", v2(-10.0, -22.86)),
    ("tower", v2(0.0, 0.71)),
    ("home_e", v2(24.0, -14.29)),
    ("well", v2(-4.0, 8.57)),
    ("home_e2", v2(24.0, -2.86)),
    ("home_w2", v2(-24.0, -14.29)),
    ("home_w3", v2(-24.0, -2.86)),
];

fn mesh(raw: &[u8]) -> Option<Mesh> {
    let mut at = 0;
    let mut take = |n: usize| {
        let part = raw.get(at..at + n);
        at += n;
        part
    };
    let word = |b: &[u8]| u32::from_le_bytes([b[0], b[1], b[2], b[3]]);
    let short = |b: &[u8]| u16::from_le_bytes([b[0], b[1]]) as f32 / 65535.0;
    let head = take(8)?;
    let (corners, faces) = (word(head) as usize, word(&head[4..]) as usize);
    let sides: Vec<f32> =
        take(24)?.as_chunks::<4>().0.iter().map(|b| f32::from_le_bytes(*b)).collect();
    let (low, high) = (Vec3::from_slice(&sides), Vec3::from_slice(&sides[3..]));
    let places: Vec<[f32; 3]> = (take(corners * 6)?.as_chunks::<6>().0.iter())
        .map(|b| (low + (high - low) * Vec3::new(short(b), short(&b[2..]), short(&b[4..]))).into())
        .collect();
    let uvs: Vec<[f32; 2]> =
        take(corners * 4)?.as_chunks::<4>().0.iter().map(|b| [short(b), short(&b[2..])]).collect();
    let signed = |b: u8| b as i8 as f32 / 127.0;
    let normals: Vec<[f32; 3]> = (take(corners * 3)?.as_chunks::<3>().0.iter())
        .map(|b| Vec3::from(b.map(signed)).normalize_or(Vec3::Y).into())
        .collect();
    let tangents: Vec<[f32; 4]> =
        take(corners * 4)?.as_chunks::<4>().0.iter().map(|b| b.map(signed)).collect();
    take((4 - (8 + 24 + corners * 17) % 4) % 4)?;
    let faces = take(faces * 4)?.as_chunks::<4>().0.iter().map(|b| word(b)).collect();
    Some(
        Mesh::new(PrimitiveTopology::TriangleList, RenderAssetUsages::RENDER_WORLD)
            .with_inserted_attribute(Mesh::ATTRIBUTE_POSITION, places)
            .with_inserted_attribute(Mesh::ATTRIBUTE_NORMAL, normals)
            .with_inserted_attribute(Mesh::ATTRIBUTE_UV_0, uvs)
            .with_inserted_attribute(Mesh::ATTRIBUTE_TANGENT, tangents)
            .with_inserted_indices(Indices::U32(faces)),
    )
}

/// Takes what the page has read, one thing a frame, so that nothing stands still.
fn take(
    mut models: ResMut<Models>,
    mut fine: ResMut<Fine>,
    paint: Res<Paint>,
    mut images: ResMut<Assets<Image>>,
    mut meshes: ResMut<Assets<Mesh>>,
    mut materials: ResMut<Assets<SculptMaterial>>,
) {
    let Some(raw) = with(|b| b.sculpted.pop()) else { return };
    if raw.mesh.is_empty() {
        fine.add(raw, &mut images);
        return;
    }
    let Some(shape) = mesh(&raw.mesh) else { return };
    let [colours, mut relief, mut stuff] = raw.pictures.map(|(wide, pixels)| sheet(wide, pixels));
    for plain in [&mut relief, &mut stuff] {
        plain.texture_descriptor.format = TextureFormat::Rgba8Unorm;
    }
    let shade = raw.name.ends_with("shade");
    let material = materials.add(SculptMaterial {
        base: StandardMaterial {
            base_color_texture: Some(images.add(colours)),
            alpha_mode: if shade { AlphaMode::Multiply } else { AlphaMode::Opaque },
            depth_bias: if shade { 20.0 } else { 0.0 },
            ..default()
        },
        extension: Sculpted {
            shade: Vec4::ONE,
            sun: Vec4::ONE,
            more: Vec4::new(0.0, 0.0, 1.0, shade as u32 as f32),
            relief: images.add(relief),
            stuff: images.add(stuff),
            dabs: paint.dabs.clone(),
        },
    });
    models.all.insert(raw.name, (meshes.add(shape), material));
}

fn raise(mut commands: Commands, mut models: ResMut<Models>) {
    // Only when something new has come: touching it repaints every material.
    if !models.is_changed() {
        return;
    }
    let Models { all, standing, .. } = &mut *models;
    let wears = |name: &str| {
        let (mesh, material) = all[name].clone();
        (Mesh3d(mesh), MeshMaterial3d(material), New)
    };
    for (name, at) in HOMES {
        let shade = format!("{name}_shade");
        if standing.contains(&at) || !all.contains_key(name) || !all.contains_key(&shade) {
            continue;
        }
        standing.push(at);
        commands.spawn((Stands(home(at)), wears(name)));
        commands.spawn((Stands(home(at)), wears(&shade), NotShadowCaster, NotShadowReceiver));
    }
    if standing.contains(&OLD[0]) || !CORNER.iter().all(|n| all.contains_key(*n)) {
        return;
    }
    standing.extend(OLD);
    for (name, at) in [
        ("house", v2(10.0, -22.86)),
        ("forge", v2(6.1, -27.0)),
        ("anvil", v2(4.9, -25.0)),
        ("rack", v2(8.6, -27.4)),
        ("yard", v2(4.6, -25.3)),
    ] {
        commands.spawn((Stands(home(at)), wears(name)));
    }
    commands.spawn((
        Stands(home(v2(7.0, -24.5))),
        wears("shade"),
        NotShadowCaster,
        NotShadowReceiver,
    ));
    commands.spawn((Stands(home(SMITH)), New)).with_children(|p| {
        p.spawn((wears("smith_body"), Moves::Body)).with_children(|p| {
            p.spawn((Transform::from_xyz(0.0, 1.5, 0.0), Visibility::default(), Moves::Head))
                .with_child((wears("smith_head"), Transform::from_xyz(0.0, -1.5, 0.0)));
            let joint = Vec3::new(-0.262, 1.455, -0.005);
            p.spawn((Transform::from_translation(joint), Visibility::default(), Moves::Arm))
                .with_child((wears("smith_arm"), Transform::from_translation(-joint)));
        });
    });
    // Fire over the coals, and its light on everything around.
    commands.spawn((Stands(home(v2(6.1, -27.0))), New)).with_children(|p| {
        for (x, z, size) in [(-0.24, 0.02, 0.34), (0.06, -0.08, 0.42), (0.30, 0.06, 0.30)] {
            p.spawn((Transform::from_xyz(x, 0.95, z), Visibility::default(), Burns::new(size)));
        }
        p.spawn((
            PointLight {
                color: Color::srgb(1.0, 0.46, 0.14),
                intensity: 60_000.0,
                range: 9.0,
                radius: 0.3,
                shadow_maps_enabled: false,
                ..default()
            },
            Transform::from_xyz(0.0, 1.35, 0.35),
            Coals(60_000.0),
        ));
    });
}

/// Shows either the sculpted corner or the simple one, never both.
fn show(
    mut models: ResMut<Models>,
    look: Res<Look>,
    new: Query<Entity, (With<New>, Without<ChildOf>)>,
    fresh: Query<(), Added<Stands>>,
    roots: Query<(Entity, &Stands), Without<New>>,
    mut seen: Query<&mut Visibility>,
) {
    let wanted = with(|b| b.detailed) && look.flat < 0.5;
    let now = Some((wanted, models.standing.len()));
    if models.shown == now && fresh.is_empty() {
        return;
    }
    models.shown = now;
    let mut set = |e: Entity, on: bool| {
        if let Ok(mut v) = seen.get_mut(e) {
            v.set_if_neq(if on { Visibility::Inherited } else { Visibility::Hidden });
        }
    };
    new.iter().for_each(|e| set(e, wanted));
    for (e, _) in
        roots.iter().filter(|(_, s)| models.standing.iter().any(|o| home(*o).dist(s.0) < 0.06))
    {
        set(e, !wanted);
    }
}

/// The sculpted trunk of a tree.
#[derive(Component)]
struct Bark;

/// Gives every round tree a trunk with bark, roots and limbs, and hides its simple wood.
fn timber(
    mut commands: Commands,
    models: Res<Models>,
    look: Res<Look>,
    mut shown: Local<Option<bool>>,
    bare: Query<(Entity, &Tree, &Stands), Without<Bark>>,
    trees: Query<&Children, With<Bark>>,
    kinds: Query<(Has<Wood>, Has<New>)>,
    mut seen: Query<&mut Visibility>,
) {
    let Some((mesh, material)) = models.all.get("trunk") else { return };
    let wanted = with(|b| b.detailed) && look.flat < 0.5;
    for (e, tree, at) in &bare {
        let turn = Quat::from_rotation_y(at.0.x * 2.3 + at.0.y * 1.1);
        commands.entity(e).insert(Bark).with_child((
            New,
            Mesh3d(mesh.clone()),
            MeshMaterial3d(material.clone()),
            Transform::from_rotation(turn).with_scale(Vec3::splat(tree.0)),
        ));
        // The new ones are looked at in the next frame.
        *shown = None;
    }
    if !bare.is_empty() || *shown == Some(wanted) {
        return;
    }
    *shown = Some(wanted);
    for child in trees.iter().flatten() {
        let Ok((wood, new)) = kinds.get(*child) else { continue };
        if let Ok(mut v) = seen.get_mut(*child)
            && (wood || new)
        {
            let on = if new { wanted } else { !wanted };
            v.set_if_neq(if on { Visibility::Inherited } else { Visibility::Hidden });
        }
    }
}

/// A blow every second or so: up slowly, down fast, and a short rest on the iron.
fn work(
    time: Res<Time>,
    game: Res<Game>,
    look: Res<Look>,
    mut parts: Query<(&Moves, &mut Transform), Without<Coals>>,
    mut coals: Query<(&Coals, &mut PointLight)>,
) {
    let t = time.elapsed_secs();
    let to = game.rules.body.at - home(SMITH);
    let near = to.len() < 4.5;
    let beat = (t / 1.25).fract();
    // Somebody one talks with puts the hammer down for a while.
    let up = if near || look.calm {
        0.0
    } else if beat < 0.62 {
        smooth(beat / 0.62)
    } else {
        (1.0 - smooth(((beat - 0.62) / 0.13).min(1.0))).max(0.0)
    };
    let ease = 1.0 - (-6.0 * time.delta_secs()).exp();
    for (what, mut at) in &mut parts {
        match what {
            Moves::Arm => {
                at.rotation = Quat::from_rotation_x(-0.95 * up) * Quat::from_rotation_y(0.18 * up)
            }
            Moves::Body => {
                at.rotation =
                    Quat::from_rotation_x(0.05 * (1.0 - up)) * Quat::from_rotation_y(-0.05 * up);
                at.scale.y = 1.0 + 0.004 * (t * 1.7).sin();
            }
            Moves::Head => {
                let (turn, nod) =
                    if near { (to.x.atan2(to.y).clamp(-1.0, 1.0), -0.02) } else { (0.12, 0.30) };
                let goal = Quat::from_rotation_y(turn) * Quat::from_rotation_x(nod);
                at.rotation = at.rotation.slerp(goal, ease);
            }
        }
    }
    for (c, mut light) in &mut coals {
        let waver = 0.5 * (t * 7.3).sin() + 0.3 * (t * 13.1 + 1.0).sin() + 0.2 * (t * 23.7).sin();
        light.intensity = c.0 * if look.calm { 1.0 } else { 1.0 + 0.16 * waver };
    }
}

/// The same light and air as everything else has.
fn follow(look: Res<Look>, models: Res<Models>, mut materials: ResMut<Assets<SculptMaterial>>) {
    if !look.is_changed() && !models.is_changed() {
        return;
    }
    let light = if look.mapped { look.light } else { MEADOW_LIGHT };
    for (_, handle) in models.all.values() {
        if let Some(mut m) = materials.get_mut(handle) {
            let e = &mut m.extension;
            e.shade = light.shade.extend(look.blurs_from());
            e.sun = light.sun.extend(look.airy());
            e.more = Vec4::new(smooth(look.flat), look.pale, !look.calm as u32 as f32, e.more.w);
        }
    }
}

/// What shines brighter than paper spreads a little into the air around it.
fn glow(mut commands: Commands, camera: Query<Entity, Added<Camera3d>>) {
    for camera in &camera {
        commands.entity(camera).insert((
            Hdr,
            Bloom {
                intensity: 0.32,
                prefilter: BloomPrefilter { threshold: 1.0, threshold_softness: 0.25 },
                composite_mode: BloomCompositeMode::Additive,
                ..Bloom::NATURAL
            },
        ));
    }
}

pub struct SculptPlugin;

impl Plugin for SculptPlugin {
    fn build(&self, app: &mut App) {
        embedded_asset!(app, "sculpt.wesl");
        app.init_resource::<Models>()
            .add_plugins(MaterialPlugin::<SculptMaterial>::default())
            .add_systems(PreUpdate, glow)
            .add_systems(Update, (take, raise, show, timber, work, follow).chain());
    }
}
