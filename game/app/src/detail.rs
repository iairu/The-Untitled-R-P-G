//! Far things need fewer strokes. Every painted shape also comes thinner: a half, a quarter
//! and an eighth of its strokes, each of them larger, so that it stays covered. Which of them
//! a thing wears depends on how large one of its strokes is on the screen.

use crate::look::Look;
use bevy::asset::RenderAssetUsages;
use bevy::mesh::{Indices, VertexAttributeValues};
use bevy::platform::collections::HashMap;
use bevy::prelude::*;
use serde::Deserialize;
use std::sync::LazyLock;

pub struct DetailPlugin;

impl Plugin for DetailPlugin {
    fn build(&self, app: &mut App) {
        app.init_resource::<Thinner>()
            .add_systems(PostStartup, thin_all)
            .add_systems(PreUpdate, (wear, change).chain());
        #[cfg(feature = "measure")]
        app.add_systems(Last, count);
    }
}

const LEVELS: usize = 4;
/// How far from the player an ordinary tree changes, as Ondrej set it: in 2.5D and in 3D.
const LINES: [[f32; LEVELS - 1]; 2] = [[29.0, 48.0, 114.0], [50.0, 75.0, 103.0]];
/// How far the camera usually is from the player, and how long a stroke of such a tree is.
const USUAL: [f32; 2] = [18.1, 6.2];
const STROKE: f32 = 2.4;
/// Metres from where things begin to blur to where they are as soft as they get.
const BLURRED: f32 = 22.0;
/// Shapes with fewer strokes stay as they are.
const FEW: usize = 24;
/// Each frame looks at one part of all things.
const TURNS: u32 = 12;

/// Every painted shape with its thinner ones, and how long its strokes are.
#[derive(Resource, Default)]
struct Thinner(HashMap<AssetId<Mesh>, (f32, [Handle<Mesh>; LEVELS])>);

#[derive(Component)]
struct Wears {
    shape: AssetId<Mesh>,
    level: usize,
}

fn thin_all(mut meshes: ResMut<Assets<Mesh>>, mut thinner: ResMut<Thinner>) {
    let all: Vec<AssetId<Mesh>> = meshes.ids().collect();
    for id in all {
        let Some(mesh) = meshes.get(id) else { continue };
        let Some((long, less)) = thin(mesh) else { continue };
        let Some(own) = meshes.get_strong_handle(id) else { continue };
        let [a, b, c] = less.map(|m| meshes.add(m));
        thinner.0.insert(id, (long, [own, a, b, c]));
    }
}

/// The thinner ones of a shape, or nothing if it has no strokes to spare.
fn thin(mesh: &Mesh) -> Option<(f32, [Mesh; LEVELS - 1])> {
    let Some(VertexAttributeValues::Float32x4(cards)) = mesh.attribute(Mesh::ATTRIBUTE_COLOR)
    else {
        return None;
    };
    let faces: Vec<usize> = mesh.indices()?.iter().collect();
    let body: Vec<u32> =
        faces.chunks(3).filter(|f| cards[f[0]][2] < 0.5).flatten().map(|&i| i as u32).collect();
    let strokes: Vec<usize> =
        faces.chunks(6).filter(|f| cards[f[0]][2] > 0.5).map(|f| f[0]).collect();
    // The few strokes of teal light come last. They stay until a thing is truly far.
    let (glints, strokes): (Vec<usize>, Vec<usize>) =
        strokes.into_iter().partition(|&i| cards[i][2] > 4.5);
    // A stroke is four corners in a row.
    if strokes.len() < FEW || (faces.len() - body.len()) != (strokes.len() + glints.len()) * 6 {
        return None;
    }
    let long = strokes.iter().map(|&i| cards[i][0].abs() * 2.0).sum::<f32>();
    let less = [2, 4, 8].map(|every| {
        let mut mesh = mesh.clone();
        mesh.asset_usage = RenderAssetUsages::RENDER_WORLD;
        let kept: Vec<usize> = strokes.iter().copied().step_by(every).collect();
        if let Some(VertexAttributeValues::Float32x4(cards)) =
            mesh.attribute_mut(Mesh::ATTRIBUTE_COLOR)
        {
            let grow = (every as f32).sqrt();
            for c in kept.iter().flat_map(|&i| i..i + 4) {
                cards[c][0] *= grow.min(2.0);
                cards[c][1] *= grow;
            }
        }
        let light = glints.iter().filter(|_| every < 8);
        let quads =
            kept.iter().chain(light).flat_map(|&i| [0, 1, 2, 0, 2, 3].map(|k| i as u32 + k));
        pack(mesh, body.iter().copied().chain(quads).collect())
    });
    Some((long / strokes.len() as f32, less))
}

/// What `scripts/models.py` found: the corners of the solid body, three to a face, and the
/// strokes that are needed for a shape to look the same from everywhere.
#[derive(Deserialize)]
struct Few {
    body: Vec<u32>,
    strokes: Vec<u32>,
}

static FEWEST: LazyLock<HashMap<String, Few>> = LazyLock::new(|| {
    serde_json::from_str(include_str!("../data/models.json"))
        .expect("models.json is made by a script")
});

/// Takes away what nobody can see. `body` is how many corners come before the strokes.
pub fn decimate(mesh: Mesh, name: &str, body: u32) -> Mesh {
    let Some(few) = FEWEST.get(name) else { return mesh };
    let solid = mesh.indices().is_some_and(|i| i.iter().next().is_some_and(|i| (i as u32) < body));
    let quads = few.strokes.iter().flat_map(|s| [0, 1, 2, 0, 2, 3].map(|k| body + 4 * s + k));
    let faces = few.body.iter().copied().filter(|_| solid).chain(quads).collect();
    pack(mesh, faces)
}

/// Only the corners that are used.
fn pack(mut mesh: Mesh, faces: Vec<u32>) -> Mesh {
    let mut new = vec![u32::MAX; mesh.count_vertices()];
    let mut used = vec![];
    let faces = faces
        .into_iter()
        .map(|i| {
            if new[i as usize] == u32::MAX {
                new[i as usize] = used.len() as u32;
                used.push(i as usize);
            }
            new[i as usize]
        })
        .collect();
    for (_, values) in mesh.attributes_mut() {
        match values {
            VertexAttributeValues::Float32x2(v) => *v = used.iter().map(|&i| v[i]).collect(),
            VertexAttributeValues::Float32x3(v) => *v = used.iter().map(|&i| v[i]).collect(),
            VertexAttributeValues::Float32x4(v) => *v = used.iter().map(|&i| v[i]).collect(),
            _ => {}
        }
    }
    mesh.insert_indices(Indices::U32(faces));
    mesh
}

fn wear(
    mut commands: Commands,
    thinner: Res<Thinner>,
    new: Query<(Entity, &Mesh3d), (Added<Mesh3d>, Without<Wears>)>,
) {
    for (e, mesh) in &new {
        if thinner.0.contains_key(&mesh.id()) {
            commands.entity(e).insert(Wears { shape: mesh.id(), level: 0 });
        }
    }
}

/// A distance, made longer where the blur lets a thing do with fewer strokes still.
fn soft(x: f32, begins: f32, ease: f32) -> f32 {
    x * (1.0 + ((x - begins) / BLURRED).clamp(0.0, 1.0) * (0.8 + ease))
}

fn change(
    mut turn: Local<u32>,
    thinner: Res<Thinner>,
    game: Res<crate::Game>,
    look: Res<Look>,
    mut all: Query<(Entity, &GlobalTransform, &mut Mesh3d, &mut Wears)>,
) {
    *turn = (*turn + 1) % TURNS;
    // Measured from the player: the camera swings around them, and turning it must not change
    // what anything wears.
    let here = crate::stage::ground(game.rules.body.at);
    let begins = look.blurs_from();
    let deep = usize::from(look.deep_goal > 0.5);
    let plain = Look { ease: 0.0, flat_goal: 0.0, ..*look }.blurs_from();
    let borders = LINES[deep].map(|line| soft(USUAL[deep] + line, plain, 0.0));
    for (e, at, mut mesh, mut wears) in &mut all {
        if e.index_u32() % TURNS != *turn {
            continue;
        }
        let Some((long, shapes)) = thinner.0.get(&wears.shape) else { continue };
        let size = at.affine().matrix3.x_axis.length().max(at.affine().matrix3.y_axis.length());
        let far = soft(USUAL[deep] + here.distance(at.translation()), begins, look.ease);
        // It changes back only a little past the border, or it would go to and fro.
        let level = borders
            .iter()
            .enumerate()
            .filter(|(i, border)| {
                let back = if *i < wears.level { 1.06 } else { 1.0 };
                far * back > **border * long * size / STROKE
            })
            .count();
        if level != wears.level {
            wears.level = level;
            mesh.0 = shapes[level].clone();
        }
    }
}

/// Which shapes cost the most, drawn now: corners, how often, and how long a stroke is.
#[cfg(feature = "measure")]
fn count(
    mut frames: Local<u32>,
    meshes: Res<Assets<Mesh>>,
    all: Query<(&Mesh3d, &ViewVisibility, Option<&Wears>)>,
    lights: Query<(&DirectionalLight, &GlobalTransform)>,
) {
    *frames += 1;
    if *frames % 40 != 0 {
        return;
    }
    let mut sums: HashMap<(usize, usize, usize), (usize, usize)> = HashMap::default();
    for (mesh, seen, wears) in &all {
        let Some(m) = meshes.get(&mesh.0) else { continue };
        let corners = |m: &Mesh| {
            let kept = m.asset_usage.contains(RenderAssetUsages::MAIN_WORLD);
            if kept { m.count_vertices() } else { 0 }
        };
        let own = wears.and_then(|w| meshes.get(w.shape)).unwrap_or(m);
        let at = sums.entry((corners(own), corners(m), wears.map_or(9, |w| w.level))).or_default();
        at.0 += 1;
        at.1 += usize::from(seen.get());
    }
    info!("LIGHTS {} COUNTS {:?}", lights.iter().count(), sums);
}
