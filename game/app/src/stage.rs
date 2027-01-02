//! Everything that stays put: ground, pond, light and camera. Also the trick
//! that folds the 2.5D world into its own 2D map.
//!
//! For the map the camera rises, looks straight down through a very long lens, and every
//! figure tips onto its back so that its front faces up, like a page of a
//! pop-up book being closed. One set of models serves both.

use crate::Game;
use crate::bridge::with;
use crate::brushwork;
use crate::filter::Scene;
use crate::flame::Burns;
use crate::look::{BlobMaterial, Grows, Light, Look, Paint, smooth};
use crate::look::{Plain, Put};
use crate::places::Shapes;
use bevy::asset::RenderAssetUsages;
use bevy::camera::Exposure;
use bevy::core_pipeline::tonemapping::{DebandDither, Tonemapping};
use bevy::light::{
    CascadeShadowConfigBuilder, DirectionalLightShadowMap, NotShadowCaster, NotShadowReceiver,
};
use bevy::mesh::{Indices, PrimitiveTopology};
use bevy::prelude::*;
use bevy::render::render_resource::{Extent3d, TextureDimension, TextureFormat};
use rpg_core::healer::Speaker;
use rpg_core::land::{Land, MEADOW, Prop, top};
use rpg_core::math::{Rng, V2, v2};
use std::f32::consts::{FRAC_PI_2, TAU};

/// Where somebody's feet are, hills and bridges included.
pub fn ground(p: V2) -> Vec3 {
    Vec3::new(p.x, Land::at(p).floor(p), p.y)
}

/// Something that stands on the ground and folds flat on the map.
#[derive(Component)]
#[require(Transform, Visibility)]
pub struct Stands(pub V2);

/// A thing of a place that does not simply stand on its ground.
#[derive(Component)]
pub struct Hangs {
    /// Its zero in metres.
    pub level: f32,
    /// How far up its middle is: on the map it moves north by that much.
    pub lift: f32,
    /// Lies on the map as it is, such as a bridge.
    pub flat: bool,
}

/// The ground of a place. A map has no hills.
#[derive(Component)]
pub struct Hilly;

/// Sun shafts, hidden on the map.
#[derive(Component)]
struct Shaft(f32);

/// The painted sky, seen only in 3D.
#[derive(Component)]
pub struct Sky;

/// Trees that only close the view. A map has no use for them.
#[derive(Component)]
pub struct Border;

pub struct StagePlugin;

impl Plugin for StagePlugin {
    fn build(&self, app: &mut App) {
        app.insert_resource(DirectionalLightShadowMap {
            size: if cfg!(feature = "rich") { 4096 } else { 2048 },
        })
        .insert_resource(GlobalAmbientLight {
            color: Color::srgb(0.75, 0.82, 1.0),
            brightness: 650.0,
            ..default()
        })
        .add_systems(PreStartup, mix_paint)
        .add_systems(Startup, build)
        .add_systems(PostUpdate, (fold, aim_camera, flicker).before(TransformSystems::Propagate));
    }
}

fn mix_paint(
    mut commands: Commands,
    mut images: ResMut<Assets<Image>>,
    mut meshes: ResMut<Assets<Mesh>>,
    mut materials: ResMut<Assets<BlobMaterial>>,
) {
    commands.insert_resource(Paint::mix(&mut images, &mut materials));
    commands.insert_resource(Shapes::new(&mut meshes));
}

/// A round sheet. The points inside let it take real waves later on.
fn disc(radius: f32) -> Mesh {
    let (rings, spokes) = (14u32, 48u32);
    let mut points = vec![[0.0, 0.0, 0.0]];
    for r in 1..=rings {
        for s in 0..spokes {
            let (d, a) = (radius * r as f32 / rings as f32, TAU * s as f32 / spokes as f32);
            points.push([d * a.cos(), 0.0, d * a.sin()]);
        }
    }
    let mut faces = vec![];
    for s in 0..spokes {
        let next = (s + 1) % spokes;
        faces.extend([0, 1 + next, 1 + s]);
        for r in 0..rings - 1 {
            let (a, b) = (1 + r * spokes, 1 + (r + 1) * spokes);
            faces.extend([a + s, a + next, b + s, a + next, b + next, b + s]);
        }
    }
    let uvs: Vec<[f32; 2]> =
        points.iter().map(|p| [p[0] / radius * 0.5 + 0.5, p[2] / radius * 0.5 + 0.5]).collect();
    let normals = vec![[0.0, 1.0, 0.0]; points.len()];
    Mesh::new(PrimitiveTopology::TriangleList, RenderAssetUsages::RENDER_WORLD)
        .with_inserted_attribute(Mesh::ATTRIBUTE_POSITION, points)
        .with_inserted_attribute(Mesh::ATTRIBUTE_NORMAL, normals)
        .with_inserted_attribute(Mesh::ATTRIBUTE_UV_0, uvs)
        .with_inserted_indices(Indices::U32(faces))
}

fn build(
    mut commands: Commands,
    mut images: ResMut<Assets<Image>>,
    mut meshes: ResMut<Assets<Mesh>>,
    mut plain: ResMut<Assets<Plain>>,
    paint: Res<Paint>,
    shapes: Res<Shapes>,
) {
    commands.spawn((
        Camera3d::default(),
        Projection::Perspective(PerspectiveProjection::default()),
        Tonemapping::None,
        DebandDither::Disabled,
        Exposure { ev100: 9.7 },
        Msaa::Sample4,
    ));
    commands.spawn((
        DirectionalLight {
            illuminance: 3000.0,
            color: Color::srgb(1.0, 0.93, 0.8),
            shadow_maps_enabled: true,
            ..default()
        },
        CascadeShadowConfigBuilder { num_cascades: 1, maximum_distance: 60.0, ..default() }.build(),
        Transform::from_xyz(-6.0, 10.0, 4.5).looking_at(Vec3::ZERO, Vec3::Y),
    ));

    let (ball, stone, trunk) = (&shapes.leaves, &shapes.stone, &shapes.trunk);
    let hill = meshes.add(Sphere::new(1.0).mesh().uv(24, 14));
    let part = |mesh: &Handle<Mesh>, name: &str, at: Vec3, scale: Vec3| {
        (
            Mesh3d(mesh.clone()),
            MeshMaterial3d(paint.get(name)),
            Transform::from_translation(at).with_scale(scale),
        )
    };

    commands.spawn((
        Mesh3d(meshes.add(Plane3d::default().mesh().size(400.0, 400.0))),
        MeshMaterial3d(paint.get("ground")),
    ));

    // The pond: still water with a sandy shore over its edge.
    let (pond, radius) = MEADOW.pond.unwrap();
    commands.spawn((
        Mesh3d(meshes.add(disc(radius))),
        MeshMaterial3d(plain.put(StandardMaterial {
            base_color: Color::srgb(0.30, 0.52, 0.62),
            perceptual_roughness: 0.25,
            ..default()
        })),
        Transform::from_translation(ground(pond) + Vec3::Y * 0.62),
        NotShadowCaster,
    ));
    let shore = meshes.add(brushwork::shore(0.42, radius - 0.1));
    commands.spawn(part(&shore, "sand", ground(pond), Vec3::new(1.0, 0.45, 1.0)));

    // Trees and rocks.
    let things = &MEADOW.props;
    for (n, &(prop, at, size)) in things.iter().enumerate() {
        commands.spawn(Stands(at)).with_children(|p| match prop {
            Prop::Tree => tree(p, &part, ball, trunk, "leaf", size),
            Prop::Rock => {
                p.spawn(part(
                    stone,
                    "rock",
                    Vec3::new(0.0, size * 0.45, 0.0),
                    Vec3::new(size, size * 0.85, size),
                ));
                p.spawn(part(
                    stone,
                    "rock",
                    Vec3::new(size * 0.7, size * 0.25, size * 0.35),
                    Vec3::splat(size * 0.45),
                ));
            }
            Prop::Fence => {
                let tall = 1.0 + 0.12 * (n as f32 * 2.7).sin();
                p.spawn(part(
                    &shapes.slab,
                    "wood",
                    Vec3::new(0.0, tall * 0.5, 0.0),
                    Vec3::new(0.17, tall, 0.17),
                ));
                // Two rails to the next post, if it is near enough.
                let next = things.get(n + 1).filter(|p| p.0 == Prop::Fence).map(|p| p.1 - at);
                if let Some(to) = next.filter(|to| to.len() < 1.5) {
                    for y in [0.42, 0.78] {
                        let mut rail = part(
                            &shapes.slab,
                            "wood",
                            Vec3::new(to.x * 0.5, y, to.y * 0.5),
                            Vec3::new(0.07, 0.13, to.len() + 0.1),
                        );
                        rail.2.rotation = Quat::from_rotation_y(to.x.atan2(to.y));
                        p.spawn(rail);
                    }
                }
            }
            // Drawn with the enemy that copies it.
            Prop::Scarecrow => {}
        });
    }
    // A loose ring of trees shows where the meadow ends.
    for i in 0..52 {
        let a = TAU * i as f32 / 52.0;
        let wobble = 1.0 + 0.05 * (i as f32 * 2.4).sin();
        let at =
            v2(a.cos() * (MEADOW.half.x + 9.0) * wobble, a.sin() * (MEADOW.half.y + 8.0) * wobble);
        commands.spawn(Stands(at)).with_children(|p| {
            tree(p, &part, ball, trunk, "leaf", 1.1 + 0.3 * (i as f32 * 1.7).cos())
        });
    }
    // Grass grows in patches, and thickest around the feet of trees and rocks:
    // there the ground's strokes cut back into the thing, as in the paintings.
    let tuft = meshes.add(brushwork::tuft());
    let mut rng = Rng::new(0x6EA55);
    let feet = MEADOW.props.iter().flat_map(|&(_, at, size)| [(at, size * 1.1); 5]);
    let patches: Vec<_> = (0..42)
        .map(|_| {
            let (x, y) = (rng.unit() * 2.0 - 1.0, rng.unit() * 2.0 - 1.0);
            (v2(x * MEADOW.half.x, y * MEADOW.half.y), 1.3)
        })
        .collect();
    for (near, spread) in feet.chain(patches.iter().flat_map(|&p| [p; 5])) {
        let a = rng.unit() * TAU;
        let at = v2(near.x + a.cos() * spread, near.y + a.sin() * spread * rng.unit());
        let size = 0.7 + 0.7 * rng.unit();
        if at.dist(pond) < radius + 0.6 || at.dist(MEADOW.camp) < 1.6 {
            continue;
        }
        commands.spawn(Stands(at)).with_children(|p| {
            let mut blades = part(&tuft, "grass", Vec3::ZERO, Vec3::splat(size));
            blades.2.rotation = Quat::from_rotation_y(a.sin() * 0.5);
            p.spawn((blades, NotShadowCaster, Grows));
        });
    }
    // Far hills: only the widest blur, so they read as distance.
    for i in 0..18 {
        let a = TAU * i as f32 / 18.0;
        let far = 62.0 + 8.0 * (i as f32 * 2.1).sin();
        commands.spawn((
            part(
                &hill,
                "far",
                Vec3::new(a.cos() * far, -3.0, a.sin() * far),
                Vec3::new(17.0, 9.0, 12.0),
            ),
            NotShadowCaster,
        ));
    }

    campfire(&mut commands.spawn(Stands(MEADOW.camp)), &paint, &shapes);

    // Sun shafts for the browser. Bevy's own volumetric light needs WebGPU,
    // which not every phone has, so these are soft additive sheets.
    let soft = images.add(soft_sheet());
    let shaft = meshes.add(Plane3d::new(Vec3::Z, Vec2::new(1.6, 7.2)));
    for i in 0..7 {
        let x = -20.0 + i as f32 * 7.0;
        let z = -3.0 + 9.0 * (i as f32 * 1.9).sin();
        commands.spawn((
            Mesh3d(shaft.clone()),
            MeshMaterial3d(plain.put(StandardMaterial {
                base_color: Color::linear_rgb(0.26, 0.21, 0.11),
                base_color_texture: Some(soft.clone()),
                unlit: true,
                alpha_mode: AlphaMode::Add,
                cull_mode: None,
                ..default()
            })),
            Transform::from_xyz(x, 6.0, z).with_rotation(Quat::from_rotation_z(0.6)),
            Shaft(i as f32),
            NotShadowCaster,
            NotShadowReceiver,
        ));
    }
}

/// Three logs and a flame.
pub fn campfire(at: &mut EntityCommands, paint: &Paint, shapes: &Shapes) {
    at.with_children(|p| {
        for turn in [0.4, 1.5, 2.6] {
            p.spawn((
                Mesh3d(shapes.trunk.clone()),
                MeshMaterial3d(paint.get("wood")),
                Transform::from_xyz(0.0, 0.15, 0.0)
                    .with_rotation(Quat::from_rotation_y(turn) * Quat::from_rotation_z(FRAC_PI_2))
                    .with_scale(Vec3::new(0.5, 0.65, 0.5)),
            ));
        }
        for i in 0..7 {
            let (s, c) = (i as f32 * TAU / 7.0).sin_cos();
            p.spawn((
                Mesh3d(shapes.stone.clone()),
                MeshMaterial3d(paint.get("stone")),
                Transform::from_xyz(s * 0.72, 0.08, c * 0.72)
                    .with_rotation(Quat::from_rotation_y(i as f32 * 1.9))
                    .with_scale(Vec3::new(0.24, 0.17, 0.2)),
            ));
        }
        p.spawn((Burns::new(0.62), Transform::from_xyz(0.0, 0.28, 0.0), Visibility::default()));
    });
}

type Part = (Mesh3d, MeshMaterial3d<BlobMaterial>, Transform);

/// Bright in the middle, fading to nothing at every edge.
fn soft_sheet() -> Image {
    const N: usize = 64;
    let bump = |i: usize| (std::f32::consts::PI * (i as f32 + 0.5) / N as f32).sin();
    let data = (0..N * N)
        .flat_map(|i| {
            let v = (bump(i % N).powi(3) * bump(i / N) * 255.0) as u8;
            [v, v, v, 255]
        })
        .collect();
    Image::new(
        Extent3d { width: N as u32, height: N as u32, depth_or_array_layers: 1 },
        TextureDimension::D2,
        data,
        TextureFormat::Rgba8Unorm,
        RenderAssetUsages::RENDER_WORLD,
    )
}

fn tree(
    p: &mut ChildSpawnerCommands,
    part: &impl Fn(&Handle<Mesh>, &str, Vec3, Vec3) -> Part,
    ball: &Handle<Mesh>,
    trunk: &Handle<Mesh>,
    leaves: &str,
    size: f32,
) {
    p.spawn(part(trunk, "bark", Vec3::Y * 0.8 * size, Vec3::splat(size)));
    for (x, y, z, r) in [(0.0, 2.3, 0.0, 1.05), (0.7, 1.9, 0.2, 0.7), (-0.65, 2.0, -0.1, 0.75)] {
        p.spawn(part(ball, leaves, Vec3::new(x, y, z) * size, Vec3::splat(r * size)));
    }
}

/// A tall drum of sky with a closed top, painted on the inside.
pub fn sky(radius: f32, height: f32) -> Mesh {
    const ROUND: u32 = 32;
    let (mut points, mut uvs, mut faces) = (vec![], vec![], vec![]);
    for i in 0..=ROUND {
        let a = TAU * i as f32 / ROUND as f32;
        for (r, y, v) in [(1.0, -0.08, 1.0), (1.0, 0.42, 0.45), (0.55, 0.9, 0.08), (0.0, 1.0, 0.0)]
        {
            points.push([a.cos() * radius * r, height * y, a.sin() * radius * r]);
            uvs.push([6.0 * i as f32 / ROUND as f32, v]);
        }
        if i < ROUND {
            for k in 0..3 {
                let (a, b) = (i * 4 + k, (i + 1) * 4 + k);
                faces.extend([a, b, a + 1, b, b + 1, a + 1]);
            }
        }
    }
    let normals = vec![[0.0, 1.0, 0.0]; points.len()];
    Mesh::new(PrimitiveTopology::TriangleList, RenderAssetUsages::RENDER_WORLD)
        .with_inserted_attribute(Mesh::ATTRIBUTE_POSITION, points)
        .with_inserted_attribute(Mesh::ATTRIBUTE_NORMAL, normals)
        .with_inserted_attribute(Mesh::ATTRIBUTE_UV_0, uvs)
        .with_inserted_indices(Indices::U32(faces))
}

/// Tips everything that stands onto its back as the map opens. Things
/// further south end up higher, so they are drawn in front, as in any 2D game.
fn fold(
    look: Res<Look>,
    mut was: Local<f32>,
    mut standing: Query<(Ref<Stands>, Option<&Hangs>, &mut Transform), Without<Hilly>>,
    mut hills: Query<&mut Transform, With<Hilly>>,
) {
    let flat = crate::flatness(&look);
    let moved = *was != flat;
    *was = flat;
    for (s, hangs, mut t) in &mut standing {
        // Most things never move.
        if !moved && !s.is_changed() {
            continue;
        }
        let land = Land::at(s.0);
        let layer = 0.6 + ((s.0.y - land.mid.y) / (land.half.y + 12.0) * 0.5 + 0.5) * 16.0;
        let level = hangs.map_or_else(|| land.floor(s.0), |h| h.level);
        let lies = hangs.is_some_and(|h| h.flat);
        let north = hangs.map_or(0.0, |h| h.lift) * flat;
        let layer = if lies && north == 0.0 { 0.3 } else { layer };
        t.translation = Vec3::new(s.0.x, level * (1.0 - flat) + flat * layer, s.0.y - north);
        if lies {
            t.scale = Vec3::new(1.0, 1.0 - 0.9 * flat, 1.0);
        } else {
            t.rotation = Quat::from_rotation_x(-FRAC_PI_2 * flat);
            t.scale = Vec3::new(1.0, 1.0, 1.0 - 0.65 * flat);
        }
    }
    if moved {
        for mut t in &mut hills {
            t.scale.y = (1.0 - flat).max(0.01);
        }
    }
}

fn aim_camera(
    game: Res<Game>,
    mut look: ResMut<Look>,
    time: Res<Time>,
    mut closer: Local<f32>,
    mut higher: Local<f32>,
    mut wider: Local<f32>,
    mut sky: Query<
        (&mut Transform, &mut Visibility),
        (With<Sky>, Without<Camera3d>, Without<Shaft>, Without<Border>),
    >,
    mut shake: Local<f32>,
    mut zoom: Local<f32>,
    mut spot: Local<Option<Vec3>>,
    mut light: Single<&mut DirectionalLight>,
    camera: Single<(&mut Transform, &mut Projection, &Camera), With<Camera3d>>,
    mut shafts: Query<(&Shaft, &mut Visibility), Without<Border>>,
    mut border: Query<&mut Visibility, With<Border>>,
    mut scene: ResMut<Scene>,
    mut beside: Local<Option<(V2, Transform, f32)>>,
) {
    let (mut transform, mut projection, camera) = camera.into_inner();
    let flat = crate::flatness(&look);
    let dt = time.delta_secs();

    let goal = ground(game.rules.body.at);
    let spot = spot.get_or_insert(goal);
    *spot = spot.lerp(goal, 1.0 - (-7.0 * dt).exp());
    // From one place to another there is no way to walk.
    if spot.distance(goal) > 60.0 {
        *spot = goal;
    }
    let land = game.rules.land();

    use rpg_core::Event::*;
    for e in &game.events {
        *shake = match *e {
            Hurt { .. } | Released { .. } => 0.35,
            Parried { .. } | Ring { .. } => 0.22,
            // Every milestone of a combo is felt more than the one before.
            Combo { count } => 0.2 + 0.04 * (count as f32).sqrt(),
            Hit { heavy: true, .. } => shake.max(0.17),
            Hit { .. } => shake.max(0.06 + 0.001 * game.rules.body.combo.min(60) as f32),
            _ => *shake,
        };
    }
    *shake *= (-9.0 * dt).exp();
    let t = time.elapsed_secs() * 60.0;
    let jolt =
        if look.calm { Vec3::ZERO } else { Vec3::new(t.sin(), 0.0, (t * 1.3).cos()) * *shake };

    // From a normal lens to one so long that nothing shrinks with distance,
    // stepping back just enough to keep the player the same size.
    let aspect = camera.logical_viewport_size().map_or(1.6, |s| s.x / s.y.max(1.0));
    // One big enemy and what it falls apart into: a step back, to see all of it.
    let big = game.rules.straw_left().is_some() as u32 as f32;
    *wider += (big - *wider) * (1.0 - (-1.5 * dt).exp());
    let goal = 1.0 + with(|b| b.zoom);
    if *zoom == 0.0 || look.calm {
        *zoom = goal;
    }
    *zoom += (goal - *zoom) * (1.0 - (-9.0 * dt).exp());
    let close = (12.5f32).max(10.5 / aspect) * (1.0 + 0.28 * *wider) * *zoom;
    let whole = (land.half.y * 2.0 + 4.0).max((land.half.x * 2.0 + 4.0) / aspect);
    let tall = close + (whole - close) * flat;
    let fov = f32::to_radians(38.0) * (1.0 - flat) + f32::to_radians(2.5) * flat;
    let away = tall * 0.5 / (fov * 0.5).tan();
    let pitch = f32::to_radians(48.0) * (1.0 - flat) + FRAC_PI_2 * flat;

    // 3D: behind the shoulder, and turned by the player. The map always wins.
    let deep = smooth(look.deep) * (1.0 - flat);
    let (around, down) = with(|b| b.turn);
    let mix = |a: f32, b: f32| a + (b - a) * deep;
    let (pitch, turn, fov) = (mix(pitch, down), around * deep, mix(fov, f32::to_radians(56.0)));
    let wanted = mix(away, (6.2f32).max(5.0 / aspect) * *zoom);
    let middle = Vec3::new(land.mid.x, 0.0, land.mid.y);
    // Lift the aim a little: figures rise up the screen from their feet.
    let lift = Vec3::Y * mix(0.6, 1.5);
    let centre = middle + (*spot - middle + jolt + lift) * (1.0 - flat);
    // A wall behind the player pushes the camera closer, never through it.
    // Where that would be too close, it looks over the wall from higher up.
    let back = |pitch: f32| Quat::from_rotation_y(-turn) * Vec3::new(0.0, pitch.sin(), pitch.cos());
    let room = |pitch: f32| {
        let blocked = |step: &f32| {
            let at = centre + back(pitch) * *step;
            top(v2(at.x, at.z)) > at.y - 0.3
        };
        let steps = (3..).map(|i| i as f32 * 0.25).take_while(|s| *s < wanted);
        steps.into_iter().find(blocked).map_or(wanted, |s| (s - 0.4).max(0.9))
    };
    let (mut free, mut climb) = (wanted, 0.0);
    if deep > 0.5 {
        free = room(pitch);
        while free < 4.0 && pitch + climb < 1.3 {
            climb += 0.1;
            free = room(pitch + climb);
        }
    }
    *higher += (climb - *higher) * (1.0 - (-7.0 * dt).exp());
    let pitch = pitch + *higher * deep;
    if deep > 0.5 {
        free = room(pitch);
    }
    let up = Quat::from_rotation_y(-turn) * Vec3::new(0.0, pitch.cos(), -pitch.sin());
    *closer = if free < *closer || deep < 0.5 {
        free
    } else {
        *closer + (free - *closer) * (1.0 - (-4.0 * dt).exp())
    };
    let away = *closer;
    *transform = Transform::from_translation(centre + back(pitch) * away).looking_at(centre, up);
    // While somebody talks the camera goes to the two of them, and then back again.
    let who = game.rules.talk.as_ref().filter(|t| !matches!(t.who, Speaker::Spot(_)));
    let other = who.and_then(|_| game.rules.speaker()).map(|s| s.1).filter(|_| flat < 0.1);
    if let Some(other) = other
        && beside.is_none_or(|b| b.0 != other)
    {
        // The player is about to step back to where two people stand when they talk.
        let off = game.rules.body.at - other;
        let one = other + off.norm() * off.len().max(rpg_core::world::APART);
        let (place, lens) = next_to(one, other, transform.translation);
        *beside = Some((other, place, lens));
    }
    let step = if look.calm { 1.0 } else { dt * 1.7 };
    let amount = scene.amount + if other.is_some() { step } else { -step };
    let mut now = Scene { amount: amount.clamp(0.0, 1.0), ..*scene };
    let mut fov = fov;
    if let Some((other, place, lens)) = beside.filter(|_| now.amount > 0.0) {
        let t = smooth(now.amount);
        fov += (lens - fov) * t;
        transform.translation = transform.translation.lerp(place.translation, t);
        transform.rotation = transform.rotation.slerp(place.rotation, t);
        let view = transform.to_matrix().inverse();
        let tall = (fov * 0.5).tan();
        let seen = |p: Vec3| {
            let p = view.transform_point3(p);
            let far = (-p.z).max(0.1);
            Vec2::new(0.5 + p.x / far / tall / aspect * 0.5, 0.5 - p.y / far / tall * 0.5)
        };
        now.people = [*spot, ground(other)].map(|feet| {
            let (low, high) = (seen(feet + Vec3::Y * 0.3), seen(feet + Vec3::Y * 1.5));
            Vec4::new(low.x, low.y, high.x, high.y)
        });
        let far = transform.translation.distance((*spot + ground(other)) * 0.5);
        now.wide = 0.62 / far / tall * 0.5;
    } else {
        *beside = None;
    }
    scene.set_if_neq(now);
    if let Projection::Perspective(p) = &mut *projection {
        p.fov = fov;
        p.near = if now.amount > 0.0 {
            0.12f32.max((away - 45.0) * (1.0 - now.amount))
        } else {
            (away - 45.0).max(if deep > 0.5 { 0.12 } else { 0.5 })
        };
        p.far = away + mix(110.0, 420.0);
    }
    for (mut at, mut seen) in &mut sky {
        at.translation = middle;
        let show = deep > 0.01 && !std::ptr::eq(land, *MEADOW);
        seen.set_if_neq(if show { Visibility::Inherited } else { Visibility::Hidden });
    }
    let day = Light::of(land);
    let light_now = if game.rules.is_night() { day.by_night() } else { day };
    // Changing this repaints every material, so small steps are left out. In 3D nothing asks how
    // far away the camera is, and walls push it about whenever it turns.
    let away = if look.deep < 0.5 { away } else { look.away };
    if look.light != light_now || (look.away - away).abs() > 0.05 {
        let now = Look { light: light_now, away, ..*look };
        look.set_if_neq(now);
    }

    // Folded figures would cast odd shadows, so the shadows leave first.
    let shadows = flat < 0.35;
    if light.shadow_maps_enabled != shadows {
        light.shadow_maps_enabled = shadows;
    }
    for mut v in &mut border {
        v.set_if_neq(if flat < 0.5 { Visibility::Inherited } else { Visibility::Hidden });
    }
    for (_, mut v) in &mut shafts {
        v.set_if_neq(if flat < 0.5 && deep < 0.5 {
            Visibility::Inherited
        } else {
            Visibility::Hidden
        });
    }
}

/// The lens for a conversation.
const TALK_LENS: f32 = 0.66;

/// Where to look at two people from: from the side, the way that is free, and rather from
/// where the camera is already. They stand in the upper half, over what is said.
fn next_to(one: V2, other: V2, eye: Vec3) -> (Transform, f32) {
    let middle = (ground(one) + ground(other)) * 0.5;
    let between = Vec3::new(other.x - one.x, 0.0, other.y - one.y).normalize_or(Vec3::X);
    // On a slope one stands higher than the other, and both heads have to fit.
    let uneven = (ground(one).y - ground(other).y).abs();
    let near = 4.9 + 0.5 * (one.dist(other) - 1.5).max(0.0) + 1.6 * uneven;
    let to_eye = (eye - middle).with_y(0.0).normalize_or(Vec3::Z);
    let places = (0..24).map(|i| {
        let way = Quat::from_rotation_y(i as f32 * TAU / 24.0) * between;
        // One sees both only from the side.
        let behind = way.dot(between).abs();
        let side = 1.0 - behind - 5.0 * (behind - 0.4).max(0.0);
        // Between houses it goes as far back as there is room.
        let free = (4..=20).take_while(|i| {
            let at = middle + way * (near * (*i as f32 + 0.6) / 20.0);
            top(v2(at.x, at.z)) < middle.y + 0.9
        });
        let far = near * (3 + free.count()) as f32 / 20.0;
        let cramped = (1.0 - far / near) * if far < 1.9 { 9.0 } else { 2.0 };
        (1.2 * side + 0.5 * way.dot(to_eye) - cramped, way, far)
    });
    let best = places.max_by(|a, b| a.0.total_cmp(&b.0));
    let (way, far) = best.map_or((Vec3::Z, near), |p| (p.1, p.2));
    let mut at = middle + way * far + Vec3::Y * (1.0 + 0.75 * far / near);
    at.y = at.y.max(ground(v2(at.x, at.z)).y + 0.5);
    // From close by it takes a wider lens to show the same.
    let lens = 2.0 * ((TALK_LENS * 0.5).tan() * near / far).atan().min(0.55);
    (Transform::from_translation(at).looking_at(middle + Vec3::Y * 0.45, Vec3::Y), lens)
}

fn flicker(time: Res<Time>, look: Res<Look>, mut shafts: Query<(&Shaft, &mut Transform)>) {
    if look.calm {
        return;
    }
    let t = time.elapsed_secs();
    for (s, mut shaft) in &mut shafts {
        shaft.scale.x = 1.0 + 0.35 * (t * 0.5 + s.0 * 1.7).sin();
    }
}
