//! Raises the town or road around the player from the plan of its map.
//!
//! Only one place stands at a time. Its ground is the map's own painting, bent
//! over the map's hills, and everything on it is put together from a few shapes
//! of brush strokes in the map's colours.

use crate::Game;
use crate::brushwork;
use crate::look::{BlobMaterial, Grows, Paint};
use crate::look::{Plain, Put};
use crate::ripples::Ripples;
use crate::stage::{Border, Hangs, Hilly, Sky, Stands, campfire, ground, sky};
use bevy::asset::RenderAssetUsages;
use bevy::light::{NotShadowCaster, NotShadowReceiver};
use bevy::mesh::{Indices, PrimitiveTopology};
use bevy::prelude::*;
use rpg_core::land::{Land, MEADOW, Prop, hard};
use rpg_core::math::{Rng, V2, v2};
use std::f32::consts::TAU;

pub struct PlacesPlugin;

impl Plugin for PlacesPlugin {
    fn build(&self, app: &mut App) {
        app.add_systems(Update, raise);
    }
}

/// Where these are in `Shapes::parts`.
const HULL: usize = 11;
pub const BOARD: usize = 16;

/// Belongs to the place that stands now, and goes with it.
#[derive(Component)]
pub struct Built;

/// The simple wood of a tree, and the tree it belongs to: its size, if it is one of the round
/// ones. The trial puts sculpted trunks in their place.
#[derive(Component)]
pub struct Wood;
#[derive(Component)]
#[cfg_attr(not(feature = "rich"), expect(dead_code))]
pub struct Tree(pub f32);

/// What everything is put together from.
#[derive(Resource)]
pub struct Shapes {
    pub leaves: Handle<Mesh>,
    pub stone: Handle<Mesh>,
    pub trunk: Handle<Mesh>,
    pub slab: Handle<Mesh>,
    /// In the order of `SHAPES` in `scripts/towns.py`.
    pub parts: [Handle<Mesh>; 18],
    pub crowns: [Handle<Mesh>; 4],
    pub bush: Handle<Mesh>,
    /// A hewn stone, one unit wide.
    pub block: Handle<Mesh>,
    sky: Handle<Mesh>,
}

impl Shapes {
    pub fn new(meshes: &mut Assets<Mesh>) -> Shapes {
        let [roof, ends] = brushwork::roof();
        let [hull, rim] = brushwork::boat();
        let round = Cylinder::new(1.0, 1.0).mesh().resolution(20).segments(3).build();
        let stone = meshes.add(brushwork::stone());
        let slab = meshes.add(brushwork::beam());
        let capsule = Capsule3d::new(0.25, 1.4).mesh().longitudes(12).latitudes(6).build();
        let mut add = |mesh: Mesh| meshes.add(mesh);
        Shapes {
            parts: [
                add(brushwork::lit_box(brushwork::walls(Cuboid::new(1.0, 1.0, 1.0).into()))),
                slab.clone(),
                add(roof),
                add(brushwork::hip()),
                add(ends),
                add(brushwork::walls(round)),
                add(brushwork::walls(Cone::new(1.0, 1.0).mesh().resolution(20).build())),
                add(brushwork::post(Cylinder::new(1.0, 0.12).mesh().resolution(20).build())),
                // A smooth ring. Strokes would stick out of something this thin.
                add(Cylinder::new(1.0, 0.34).mesh().resolution(24).build()),
                add(brushwork::ball()),
                stone.clone(),
                add(hull),
                add(rim),
                add(brushwork::pennant(1.0)),
                add(brushwork::pennant(0.5)),
                add(brushwork::stick()),
                add(brushwork::board(60)),
                // For a window or a door, a few strokes are enough.
                add(brushwork::board(12)),
            ],
            crowns: brushwork::crowns().map(&mut add),
            block: add(brushwork::block()),
            bush: add(brushwork::bush()),
            leaves: add(brushwork::leaves()),
            trunk: add(brushwork::pole(capsule)),
            sky: add(sky(230.0, 130.0)),
            stone,
            slab,
        }
    }
}

/// The rail of a fence goes from its own post to the next one, which may stand higher or
/// lower. Anything else stays as it is.
fn railed(post: V2, part: [f32; 11]) -> [f32; 11] {
    let [shape, colour, x, y, z, w, h, d, yaw, pitch, roll] = part;
    let flat = 2.0 * x.hypot(z);
    if (h, d) != (0.13, 0.07) || flat < 0.8 || (w * roll.cos() - flat).abs() > 0.5 {
        return part;
    }
    let rise = ground(post + v2(x, z) * 2.0).y - ground(post).y;
    let y = y + (rise - roll.tan() * flat) * 0.5;
    let w = flat.hypot(rise) + 0.1;
    [shape, colour, x, y, z, w, h, d, yaw, pitch, rise.atan2(flat)]
}

/// The ground, a point each metre, and beyond the edge of the map as in a mirror.
fn hills(land: &Land) -> Mesh {
    let steps = |half: f32| {
        let inside = (half * 2.0).round() as i32;
        let far = 36;
        let out = |i: i32| half + 4.0 * i as f32;
        (1..=far)
            .rev()
            .map(|i| -out(i))
            .chain((0..=inside).map(move |i| -half + 2.0 * half * i as f32 / inside as f32))
            .chain((1..=far).map(out))
            .collect::<Vec<f32>>()
    };
    let (xs, ys) = (steps(land.half.x), steps(land.half.y));
    let (mut points, mut normals, mut uvs, mut wet) = (vec![], vec![], vec![], vec![]);
    for y in &ys {
        for x in &xs {
            let at = |dx: f32, dy: f32| land.high(land.mid + v2(x + dx, y + dy));
            points.push([*x, at(0.0, 0.0), *y]);
            let slope = Vec3::new(at(-0.6, 0.0) - at(0.6, 0.0), 1.2, at(0.0, -0.6) - at(0.0, 0.6));
            normals.push(slope.normalize().to_array());
            wet.push([land.depth(land.mid + v2(*x, *y)), 0.0]);
            uvs.push([x / (2.0 * land.half.x) + 0.5, y / (2.0 * land.half.y) + 0.5]);
        }
    }
    let wide = xs.len() as u32;
    let faces = (0..ys.len() as u32 - 1)
        .flat_map(|j| (0..wide - 1).map(move |i| j * wide + i))
        .flat_map(|a| [a, a + wide, a + 1, a + 1, a + wide, a + wide + 1])
        .collect();
    Mesh::new(PrimitiveTopology::TriangleList, RenderAssetUsages::RENDER_WORLD)
        .with_inserted_attribute(Mesh::ATTRIBUTE_POSITION, points)
        .with_inserted_attribute(Mesh::ATTRIBUTE_NORMAL, normals)
        .with_inserted_attribute(Mesh::ATTRIBUTE_UV_0, uvs)
        .with_inserted_attribute(Mesh::ATTRIBUTE_UV_1, wet)
        .with_inserted_indices(Indices::U32(faces))
}

/// A bush with leaves of this paint. Every third one carries berries or blossom.
fn bush(
    commands: &mut Commands,
    (shapes, paint): (&Shapes, &Paint),
    at: V2,
    (leaves, size): (usize, f32),
    (turn, berry): (f32, f32),
) -> Entity {
    let mut root = commands.spawn((Stands(at), Built));
    root.with_children(|p| {
        p.spawn((
            Mesh3d(shapes.bush.clone()),
            MeshMaterial3d(paint.of_place(leaves)),
            Transform::from_rotation(Quat::from_rotation_y(turn * TAU)).with_scale(Vec3::new(
                size,
                size * (0.8 + 0.3 * berry),
                size,
            )),
            Grows,
        ));
        let name = ["crimson", "cream", "gold"][(berry * 9.0) as usize % 3];
        for i in 0..if berry < 0.35 { 7 } else { 0 } {
            let a = i as f32 * 2.4 + turn;
            let up = 0.3 + 0.07 * i as f32;
            let out = 0.42 * (1.0 - (up - 0.3).powi(2));
            p.spawn((
                Mesh3d(shapes.parts[9].clone()),
                MeshMaterial3d(paint.get(name)),
                Transform::from_xyz(a.cos() * out * size, up * size, a.sin() * out * size)
                    .with_scale(Vec3::splat(0.07)),
                NotShadowCaster,
            ));
        }
    });
    root.id()
}

/// Where a tree meets the ground: roots, a hollow now and then, and rings on the water if
/// it stands in some.
fn foot(
    p: &mut ChildSpawnerCommands,
    (shapes, paint, ripples): (&Shapes, &Paint, &Ripples),
    (n, size, slim): (usize, f32, f32),
    wet: bool,
    toward: f32,
) {
    let mut root =
        |a: Vec3, b: Vec3, thick: f32| {
            let turn = Quat::from_rotation_arc(Vec3::Y, (b - a).normalize_or(Vec3::Y));
            p.spawn((
                Wood,
                Mesh3d(shapes.trunk.clone()),
                MeshMaterial3d(paint.get("trunk")),
                Transform::from_translation((a + b) / 2.0)
                    .with_rotation(turn)
                    .with_scale(Vec3::new(thick, a.distance(b) / 1.8, thick)),
            ));
        };
    let count = if wet { 5 } else { 4 };
    for i in 0..count {
        let a = (i as f32 + 0.35 * (n as f32 * 1.7 + i as f32 * 2.3).sin()) * TAU / count as f32;
        let out = Vec3::new(a.cos(), 0.0, a.sin());
        let bend = Vec3::new(-a.sin(), 0.0, a.cos()) * 0.22 * (i as f32 * 2.9 + n as f32).sin();
        let reach = if wet { 1.15 } else { 0.72 };
        let knee = out * reach * 0.55 + Vec3::Y * if wet { 0.34 } else { 0.13 };
        let high = if wet { 0.85 } else { 0.42 };
        root((out * 0.1 * slim + Vec3::Y * high) * size, knee * size, 0.34 * slim * size);
        root(knee * size, (out * reach + bend - Vec3::Y * 0.16) * size, 0.22 * slim * size);
    }
    if n % 5 == 2 && slim > 0.85 {
        let face = Quat::from_rotation_y(toward);
        for (name, wide, tall, far) in
            [("bark", 0.155, 0.235, 0.205), ("dark", 0.105, 0.175, 0.235)]
        {
            p.spawn((
                Mesh3d(shapes.parts[9].clone()),
                MeshMaterial3d(paint.get(name)),
                Transform::from_translation(face * Vec3::new(0.0, 0.95, far) * size)
                    .with_rotation(face)
                    .with_scale(Vec3::new(wide, tall, 0.05) * size),
                NotShadowCaster,
            ));
        }
    }
    if wet {
        ripples.around(p, Vec3::Y * 0.1, 0.95 * size);
    }
}

/// Bushes stand where the map has grass, clear of everything one walks up to. They are
/// soft: one can walk through them. Each takes the colour of the nearest tree.
fn bushes(commands: &mut Commands, land: &Land, shapes: &Shapes, paint: &Paint) {
    let mut rng = Rng::new(0xB054 + land.index() as u32);
    if let Some(placed) = &land.drawn.bushes {
        for &(x, y, size, leaves) in placed {
            let chance = (rng.unit(), rng.unit());
            bush(commands, (shapes, paint), land.mid + v2(x, y), (leaves, size), chance);
        }
        return;
    }
    let mut stood: Vec<V2> = vec![];
    for (colour, size, x, y, spots) in &land.drawn.grow {
        for &[dx, dy] in spots.0.as_chunks::<2>().0 {
            let here = v2(x + dx * size, y + dy * size);
            let at = land.mid + here;
            let (pick, grow, turn, berry) = (rng.unit(), rng.unit(), rng.unit(), rng.unit());
            let crowded = || {
                let busy = land.people.iter().map(|p| p.at).chain(land.healers.iter().copied());
                let busy = busy.chain(land.exits.iter().map(|e| e.at)).chain([land.camp]);
                busy.chain(rpg_core::quest::things(land).map(|t| t.2)).any(|b| b.dist(at) < 3.0)
                    || stood.iter().any(|b| b.dist(at) < 5.0)
            };
            if pick > 0.12 || hard(at, 0.7) || land.wet(at) || crowded() {
                continue;
            }
            stood.push(at);
            let tree = land.drawn.trees.iter().filter(|t| t.0 < 2);
            let far = |t: &&(u8, usize, f32, f32, f32)| v2(t.2, t.3).dist(here);
            let leaves = tree.min_by(|a, b| far(a).total_cmp(&far(b))).map_or(*colour, |t| t.1);
            let size = 1.1 + 0.9 * grow;
            bush(commands, (shapes, paint), at, (leaves, size), (turn, berry));
        }
    }
}

pub fn raise(
    mut commands: Commands,
    game: Res<Game>,
    (shapes, ripples): (Res<Shapes>, Res<Ripples>),
    mut standing: Local<Option<usize>>,
    old: Query<Entity, With<Built>>,
    mut paint: ResMut<Paint>,
    mut images: ResMut<Assets<Image>>,
    mut meshes: ResMut<Assets<Mesh>>,
    mut materials: ResMut<Assets<BlobMaterial>>,
    mut plain: ResMut<Assets<Plain>>,
) {
    let land = game.rules.land();
    // The test level always stands, and the place one left for it waits.
    if std::ptr::eq(land, *MEADOW) || *standing == Some(land.index()) {
        return;
    }
    *standing = Some(land.index());
    old.iter().for_each(|e| commands.entity(e).despawn());
    paint.of(land, &mut images, &mut materials);

    let mid = Vec3::new(land.mid.x, 0.0, land.mid.y);
    commands.spawn((
        Mesh3d(meshes.add(hills(land))),
        MeshMaterial3d(paint.ground()),
        Transform::from_translation(mid),
        NotShadowCaster,
        Hilly,
        Built,
    ));
    if let Some(sheet) = paint.sheets.get(1) {
        commands.spawn((
            Mesh3d(shapes.sky.clone()),
            MeshMaterial3d(plain.put(StandardMaterial {
                base_color_texture: Some(sheet.clone()),
                unlit: true,
                cull_mode: None,
                ..default()
            })),
            Visibility::Hidden,
            Sky,
            NotShadowCaster,
            NotShadowReceiver,
            Built,
        ));
    }
    for thing in &land.drawn.things {
        let mut root = commands.spawn((Stands(thing.at), Built));
        if let Some(level) = thing.level.or(thing.flat.then_some(0.0)) {
            root.insert(Hangs { level, lift: thing.lift, flat: thing.flat });
        }
        root.with_children(|p| {
            for part in thing.parts.as_chunks::<11>().0 {
                let part = if thing.level.is_none() { railed(thing.at, *part) } else { *part };
                let [shape, colour, x, y, z, w, h, d, yaw, pitch, roll] = part;
                // Boats and the posts of a pier stand in rings on the water.
                let under = land.high(thing.at + v2(x, z));
                let post = thing.flat && shape as usize == BOARD && h > 1.5;
                if under < -0.5 && (shape as usize == HULL || post) {
                    let wide = if post { 0.34 } else { 0.45 * w.max(d) };
                    ripples.around(p, Vec3::new(x, if post { under + 0.1 } else { 0.1 }, z), wide);
                }
                let mesh = &shapes.parts[(shape as usize).min(shapes.parts.len() - 1)];
                p.spawn((
                    Mesh3d(mesh.clone()),
                    MeshMaterial3d(paint.of_place(colour as usize)),
                    Transform::from_xyz(x, y, z)
                        .with_rotation(Quat::from_euler(EulerRot::YXZ, yaw, pitch, roll))
                        .with_scale(Vec3::new(w, h, d)),
                ));
            }
        });
    }
    let drawn = &land.drawn;
    let trees = drawn.trees.iter().map(|t| (*t, false));
    // Behind the trees around the place stand more of them, further up the slopes.
    let border = drawn.border.iter().enumerate().flat_map(|(i, t)| {
        (0..3).map(move |row| {
            let turn = 0.05 * row as f32 * if i % 2 == 0 { 1.0 } else { -1.0 };
            let at = v2(t.2, t.3);
            let out = 1.0 + (0.13 + 0.03 * (i % 3) as f32) * row as f32;
            let (s, c) = turn.sin_cos();
            let size = t.4 * (1.0 + 0.16 * row as f32);
            let at = v2(at.x * c - at.y * s, at.x * s + at.y * c) * out;
            ((t.0, t.1, at.x, at.y, size), true)
        })
    });
    let mut rng = Rng::new(0xF007 + land.index() as u32);
    let rows = drawn.trees.len() + drawn.border.len() * 3;
    for (n, ((kind, colour, x, y, size), border)) in trees.chain(border).enumerate() {
        let at = land.mid + v2(x, y);
        let wet = land.high(at) < -0.5;
        // Bushes grow at the foot of most trees, except where many trees already hide it.
        let last = border && !(n - drawn.trees.len()).is_multiple_of(3);
        let placed = !border && land.drawn.bushes.is_some();
        for _ in 0..if wet || last || placed || rows > 900 { 0 } else { 2 } {
            let (a, far, grow) = (rng.unit() * TAU, 0.75 + 0.4 * rng.unit(), rng.unit());
            let (pick, berry) = (rng.unit(), rng.unit());
            let to = at + v2(a.cos(), a.sin()) * (far * size);
            let clear =
                land.people.iter().map(|p| p.at).chain([land.camp]).all(|b| b.dist(to) > 2.2);
            if pick < 0.72 && clear && land.high(to) > -0.3 {
                let it = (colour, size * (0.75 + 0.6 * grow));
                let it = bush(&mut commands, (&shapes, &paint), to, it, (a, berry));
                if border {
                    commands.entity(it).insert(Border);
                }
            }
        }
        let mut root = commands.spawn((Stands(at), Built));
        if border {
            root.insert(Border);
        }
        let sculptable = kind % 4 == 0 && !last && !wet;
        if sculptable {
            root.insert(Tree(size));
        }
        // Palms and bare trees show most of their trunk.
        let tall = [1.0, 0.8, 1.15, 1.45][kind as usize % 4];
        let slim = [1.0, 0.9, 0.7, 0.6][kind as usize % 4];
        root.with_children(|p| {
            if !last || wet {
                let to = land.mid - at;
                foot(p, (&shapes, &paint, &ripples), (n, size, slim), wet, to.x.atan2(to.y));
            }
            let mut trunk = p.spawn((
                Mesh3d(shapes.trunk.clone()),
                MeshMaterial3d(paint.get("trunk")),
                Transform::from_xyz(0.0, 0.8 * size * tall, 0.0)
                    .with_scale(Vec3::new(slim, tall, slim) * size),
            ));
            if sculptable {
                trunk.insert(Wood);
            }
            p.spawn((
                Grows,
                Mesh3d(shapes.crowns[kind as usize % 4].clone()),
                MeshMaterial3d(paint.of_place(colour)),
                Transform::from_rotation(Quat::from_rotation_y(x * 1.7 + y))
                    .with_scale(Vec3::splat(size)),
            ));
        });
    }
    for (colour, size, x, y, spots) in &drawn.grow {
        let at = land.mid + v2(*x, *y);
        let here = land.high(at);
        let spots: Vec<Vec3> = (spots.0.as_chunks::<2>().0.iter())
            .map(|&[x, z]| {
                let up = land.high(at + v2(x, z) * *size) - here;
                Vec3::new(x, up / size, z)
            })
            .collect();
        if let Some(mesh) = brushwork::tufts(&spots) {
            commands.spawn((Stands(at), Built)).with_child((
                Mesh3d(meshes.add(mesh)),
                MeshMaterial3d(paint.of_place(*colour)),
                Transform::from_scale(Vec3::splat(*size)),
                NotShadowCaster,
                Grows,
            ));
        }
    }
    bushes(&mut commands, land, &shapes, &paint);
    for &(_, at, size) in land.props.iter().filter(|p| p.0 == Prop::Rock) {
        commands.spawn((Stands(at), Built)).with_children(|p| {
            for (x, y, z, r) in [(0.0, 0.45, 0.0, 1.0), (0.7, 0.25, 0.35, 0.45)] {
                p.spawn((
                    Mesh3d(shapes.stone.clone()),
                    MeshMaterial3d(paint.get("stone")),
                    Transform::from_translation(Vec3::new(x, y, z) * size)
                        .with_scale(Vec3::new(r, r * 0.85, r) * size),
                ));
            }
        });
    }
    if land.fire {
        campfire(&mut commands.spawn((Stands(land.camp), Built)), &paint, &shapes);
    }
}
