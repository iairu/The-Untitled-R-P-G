//! Fine ground and real leaves for the trial: tiles drawn blade by blade and stone by stone by
//! `scripts/sculpt/ground.py`. They only add relief and detail. The colours stay those of the
//! place's own painting, and the leaves lie where the brush strokes of the crowns lie.

use crate::Game;
use crate::bridge::with;
use crate::look::{BlobMaterial, Look, Paint, sheet, with_smaller};
use crate::sculpt::Raw;
use bevy::asset::RenderAssetUsages;
use bevy::image::{ImageAddressMode, ImageFilterMode, ImageSampler, ImageSamplerDescriptor};
use bevy::platform::collections::HashMap;
use bevy::prelude::*;
use bevy::render::render_resource::*;
use rpg_core::land::NOONSTEAD;

/// In the order `blob.wesl` counts them: first how each is painted, then the relief of each.
const TILES: [&str; 5] = ["grass", "road", "cobble", "soil", "foliage"];
const GROUND: f32 = 1.0;
const LEAVES: f32 = 2.0;

#[derive(Resource, Default)]
pub struct Fine {
    waits: HashMap<String, Raw>,
    tiles: Option<Handle<Image>>,
    leaves: Option<Handle<Image>>,
}

impl Fine {
    pub fn add(&mut self, raw: Raw, images: &mut Assets<Image>) {
        if raw.name == "leaves" {
            let [(wide, pixels), ..] = raw.pictures;
            let mut image = sheet(wide, pixels);
            image.texture_descriptor.format = TextureFormat::Rgba8Unorm;
            self.leaves = Some(images.add(image));
            return;
        }
        self.waits.insert(raw.name.clone(), raw);
        // "where" says which of them lies where.
        if TILES.iter().chain(&["where"]).any(|n| !self.waits.contains_key(*n)) {
            return;
        }
        let mut layers: Vec<(u32, Vec<u8>)> = vec![];
        for which in 0..2 {
            for name in TILES {
                let raw = self.waits.get_mut(name).expect("all of them are here");
                layers.push(std::mem::take(&mut raw.pictures[which]));
            }
        }
        layers.extend(self.waits.remove("where").and_then(|r| r.pictures.into_iter().next()));
        self.waits.clear();
        self.tiles = pile(layers).map(|i| images.add(i));
    }
}

/// Pictures of one size as one picture with many layers, so that all of them cost one place.
fn pile(layers: Vec<(u32, Vec<u8>)>) -> Option<Image> {
    let wide = layers.first()?.0;
    if layers.iter().any(|l| l.1.len() != (wide * wide * 4) as usize) {
        error!("The tiles are not all alike.");
        return None;
    }
    let count = layers.len() as u32;
    let size = Extent3d { width: wide, height: wide, depth_or_array_layers: 1 };
    let usage = RenderAssetUsages::RENDER_WORLD;
    let one = |pixels| {
        let format = TextureFormat::Rgba8Unorm;
        with_smaller(Image::new(size, TextureDimension::D2, pixels, format, usage))
    };
    let mut all = one(layers[0].1.clone());
    let mut data = all.data.take()?;
    for (_, pixels) in layers.into_iter().skip(1) {
        data.extend(one(pixels).data?);
    }
    all.data = Some(data);
    all.texture_descriptor.size.depth_or_array_layers = count;
    all.texture_view_descriptor =
        Some(TextureViewDescriptor { dimension: Some(TextureViewDimension::D2Array), ..default() });
    all.sampler = ImageSampler::Descriptor(ImageSamplerDescriptor {
        address_mode_u: ImageAddressMode::Repeat,
        address_mode_v: ImageAddressMode::Repeat,
        mag_filter: ImageFilterMode::Linear,
        min_filter: ImageFilterMode::Linear,
        mipmap_filter: ImageFilterMode::Linear,
        anisotropy_clamp: 4,
        ..default()
    });
    Some(all)
}

/// Hands the tiles to the ground and the leaves to the crowns, or takes them back.
fn dress(
    fine: Res<Fine>,
    game: Res<Game>,
    look: Res<Look>,
    paint: Res<Paint>,
    mut materials: ResMut<Assets<BlobMaterial>>,
) {
    let (Some(tiles), Some(leaves)) = (&fine.tiles, &fine.leaves) else { return };
    let on = with(|b| b.detailed) && look.flat < 0.5;
    // Only Noonstead's ground has been read so far.
    let here = on && game.rules.land().id == NOONSTEAD.id;
    let ground = [(paint.ground(), if here { GROUND } else { 0.0 })];
    let crowns = paint.crowns.iter().map(|h| (h.clone(), if on { LEAVES } else { 0.0 }));
    for (handle, kind) in crowns.chain(ground) {
        if materials.get(&handle).is_none_or(|m| m.extension.fine.x == kind) {
            continue;
        }
        let Some(mut m) = materials.get_mut(&handle) else { continue };
        let blob = &mut m.extension;
        blob.fine.x = kind;
        blob.tiles = Some(tiles.clone());
        blob.dabs = if kind == LEAVES { leaves.clone() } else { paint.dabs.clone() };
    }
}

pub struct FinePlugin;

impl Plugin for FinePlugin {
    fn build(&self, app: &mut App) {
        app.init_resource::<Fine>().add_systems(PostUpdate, dress);
    }
}
