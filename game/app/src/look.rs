//! The blob material and the blurred masks it cuts its shapes from.

use crate::recipes::{PICTURE, Place, RECIPES, Recipe, kind};
use bevy::asset::{RenderAssetUsages, embedded_asset};
use bevy::image::{
    CompressedImageFormats, ImageAddressMode, ImageFilterMode, ImageFormat, ImageSampler,
    ImageSamplerDescriptor, ImageType,
};
use bevy::pbr::{ExtendedMaterial, MaterialExtension};
use bevy::platform::collections::{HashMap, HashSet};
use bevy::prelude::*;
use bevy::render::render_resource::*;
use bevy::shader::{ShaderRef, load_shader_library};
use rpg_core::land::Land;
use rpg_core::math::Rng;

pub type BlobMaterial = ExtendedMaterial<StandardMaterial, Blob>;

#[derive(Asset, AsBindGroup, Reflect, Debug, Clone)]
pub struct Blob {
    #[uniform(100)]
    pub layers: [Vec4; 4],
    #[uniform(100)]
    pub brush: Vec4,
    #[uniform(100)]
    pub map: Vec4,
    #[uniform(100)]
    pub look: Vec4,
    #[uniform(100)]
    pub tone: Vec4,
    #[uniform(100)]
    pub more: Vec4,
    #[uniform(100)]
    pub town: Vec4,
    #[uniform(100)]
    /// What shade multiplies with, and how far from the camera things begin to blur.
    pub shade: Vec4,
    #[uniform(100)]
    pub sun: Vec4,
    #[uniform(100)]
    pub walker: Vec4,
    #[texture(101)]
    #[sampler(102)]
    pub masks: Handle<Image>,
    #[texture(103)]
    pub gradients: Handle<Image>,
    #[texture(104)]
    pub strokes: Handle<Image>,
    #[texture(105)]
    pub dabs: Handle<Image>,
    /// 1 for ground with real grass, stones and earth on it, 2 for real leaves.
    #[cfg(feature = "rich")]
    #[uniform(100)]
    pub fine: Vec4,
    #[cfg(feature = "rich")]
    #[texture(106, dimension = "2d_array")]
    #[sampler(107)]
    pub tiles: Option<Handle<Image>>,
}

impl MaterialExtension for Blob {
    fn vertex_shader() -> ShaderRef {
        "embedded://rpg_app/blob.wesl".into()
    }

    fn fragment_shader() -> ShaderRef {
        "embedded://rpg_app/blob.wesl".into()
    }

    #[cfg(feature = "rich")]
    fn specialize(
        _: &bevy::pbr::MaterialExtensionPipeline,
        descriptor: &mut RenderPipelineDescriptor,
        _: &bevy::mesh::MeshVertexBufferLayoutRef,
        _: bevy::pbr::MaterialExtensionKey<Self>,
    ) -> Result<(), SpecializedMeshPipelineError> {
        descriptor.vertex.shader_defs.push("RICH".into());
        if let Some(fragment) = &mut descriptor.fragment {
            fragment.shader_defs.push("RICH".into());
        }
        Ok(())
    }
}

/// Things without a painted pattern: faces, glass, fire, rings and birds.
pub type Plain = ExtendedMaterial<StandardMaterial, Bare>;

#[derive(Asset, AsBindGroup, TypePath, Clone, Default)]
pub struct Bare {}

impl MaterialExtension for Bare {
    fn fragment_shader() -> ShaderRef {
        "embedded://rpg_app/plain.wesl".into()
    }
}

/// Puts one of them down.
pub trait Put {
    fn put(&mut self, base: StandardMaterial) -> Handle<Plain>;
}

impl Put for Assets<Plain> {
    fn put(&mut self, base: StandardMaterial) -> Handle<Plain> {
        self.add(Plain { base, extension: Bare {} })
    }
}

/// What the player can change about the picture while playing.
#[derive(Resource, Clone, Copy, PartialEq, Debug)]
pub struct Look {
    /// Where the view is heading: 0 is the game in 2.5D, 1 the map in 2D.
    pub flat_goal: f32,
    /// Where it is now.
    pub flat: f32,
    /// How the base layers blend: 0 difference, 1 exclusion, 2 not at all.
    pub blend: u32,
    /// How far the picture is worked out: 0 all of it, 1 only the cut masks,
    /// 2 the blended greys before the gradient map.
    pub step: u32,
    /// How strong the brush strokes and the saturating overlay are: 1 as designed.
    pub strokes: f32,
    pub rich: f32,
    /// How much of a strong red is kept: 1 is all of it. Fires always keep theirs.
    pub reds: f32,
    /// Multiplies every blur radius.
    pub blur: f32,
    pub contrast: bool,
    pub calm: bool,
    /// Shows enemy health as bars. Off unless the player asks for it.
    pub bars: bool,
    /// Shows what stands far away in every place.
    pub far: bool,
    /// Whether everything takes the colours of the place's map.
    pub mapped: bool,
    /// Where the view is heading, and where it is: 0 is 2.5D, 1 is 3D.
    pub deep_goal: f32,
    pub deep: f32,
    /// The light of the place, and how far away the camera is.
    pub light: Light,
    pub away: f32,
    /// Whether light and air are richer: bright edges, glowing leaves, haze and motes.
    pub glow: bool,
    /// How much detail distant things give up for speed, from 0 to 1. The page decides.
    pub ease: f32,
    /// How far the colour has left the world: 1 while the player is a spirit.
    pub pale: f32,
}

impl Default for Look {
    fn default() -> Self {
        Look {
            flat_goal: 0.0,
            flat: 0.0,
            blend: 0,
            step: 0,
            strokes: 1.0,
            rich: 1.0,
            reds: 1.0,
            blur: 1.0,
            contrast: false,
            calm: false,
            bars: false,
            far: true,
            mapped: true,
            deep_goal: 0.0,
            deep: 0.0,
            light: MEADOW_LIGHT,
            away: 0.0,
            glow: true,
            ease: 0.0,
            pale: 0.0,
        }
    }
}

impl Look {
    /// How much air lies over what is far. The camera of 2.5D looks down on everything, so there
    /// is less in between.
    pub fn airy(&self) -> f32 {
        if self.glow && !self.contrast { 0.5 + 0.5 * self.deep } else { 0.0 }
    }

    /// Metres from the camera to where the distance begins. The map has none.
    pub fn blurs_from(&self) -> f32 {
        let near = if self.deep_goal > 0.5 { 28.0 } else { 40.0 };
        if self.flat_goal > 0.0 { 1e6 } else { near - 11.0 * self.ease }
    }
}

/// What shade multiplies everything with, and how sunlight tints those who walk in it.
#[derive(Clone, Copy, PartialEq, Debug)]
pub struct Light {
    pub shade: Vec3,
    pub sun: Vec3,
}

impl Light {
    /// The light on a place's map. The test level has no map.
    pub fn of(land: &Land) -> Light {
        if land.drawn.paints.is_empty() {
            return MEADOW_LIGHT;
        }
        Light { shade: land.drawn.shade.into(), sun: land.drawn.sun.into() }
    }

    /// The same place by the light of the moon.
    pub fn by_night(self) -> Light {
        let blue = Vec3::new(0.16, 0.2, 0.42);
        Light {
            shade: (self.shade * 0.45).lerp(blue * 0.5, 0.5),
            sun: (self.sun * 0.5).lerp(blue, 0.55),
        }
    }
}

pub const MEADOW_LIGHT: Light =
    Light { shade: Vec3::new(0.62, 0.72, 1.0), sun: Vec3::new(1.0, 1.0, 1.0) };

/// Every material by name, created once.
#[derive(Resource, Default)]
pub struct Paint {
    pub masks: Handle<Image>,
    strokes: Handle<Image>,
    pub dabs: Handle<Image>,
    pub by_name: HashMap<&'static str, Handle<BlobMaterial>>,
    /// What the place around the player is painted with.
    place: Vec<Handle<BlobMaterial>>,
    ground: Handle<BlobMaterial>,
    /// What the leaves of the place are painted with.
    #[cfg(feature = "rich")]
    pub crowns: Vec<Handle<BlobMaterial>>,
    /// The paintings of the place: its ground and its sky.
    pub sheets: Vec<Handle<Image>>,
    /// Changes when new materials have to learn how the picture looks now.
    fresh: bool,
}

pub const SIZE: usize = 256;

/// Grey noise, blurred three times over by three radii. Blurring noise and
/// then cutting it is what makes the round, organic shapes.
pub fn make_masks(blur: f32) -> Vec<u8> {
    let mut rng = Rng::new(0x5EED);
    let mut out = vec![255u8; SIZE * SIZE * 4];
    for (channel, radius) in [(0, 13.0), (1, 7.0), (2, 3.5)] {
        let mut field: Vec<f32> = (0..SIZE * SIZE).map(|_| rng.unit()).collect();
        let r = ((radius * blur) as usize).clamp(1, SIZE / 6);
        // Three box blurs in a row are as good as a gaussian one.
        for _ in 0..3 {
            box_blur(&mut field, r, 1, SIZE);
            box_blur(&mut field, r, SIZE, 1);
        }
        // Blurring greys the noise out, so stretch it back to full range.
        let n = field.len() as f32;
        let mean = field.iter().sum::<f32>() / n;
        let spread = (field.iter().map(|v| (v - mean).powi(2)).sum::<f32>() / n).sqrt().max(1e-6);
        for (i, v) in field.iter().enumerate() {
            let v = 0.5 + (v - mean) / spread * 0.2;
            out[i * 4 + channel] = (v.clamp(0.0, 1.0) * 255.0) as u8;
        }
    }
    out
}

/// Blurs every line of the image along one axis, wrapping at the edges.
fn box_blur(field: &mut [f32], r: usize, along: usize, across: usize) {
    let mut line = vec![0.0; SIZE];
    let share = 1.0 / (2 * r + 1) as f32;
    for l in 0..SIZE {
        for (i, v) in line.iter_mut().enumerate() {
            *v = field[l * across + i * along];
        }
        let mut sum: f32 = (0..2 * r + 1).map(|i| line[(i + SIZE - r) % SIZE]).sum();
        for i in 0..SIZE {
            field[l * across + i * along] = sum * share;
            sum += line[(i + r + 1) % SIZE] - line[(i + SIZE - r) % SIZE];
        }
    }
}

fn mask_image(blur: f32) -> Image {
    let size = Extent3d { width: SIZE as u32, height: SIZE as u32, depth_or_array_layers: 1 };
    let mut image = Image::new(
        size,
        TextureDimension::D2,
        make_masks(blur),
        TextureFormat::Rgba8Unorm,
        RenderAssetUsages::default(),
    );
    image.sampler = ImageSampler::Descriptor(ImageSamplerDescriptor {
        address_mode_u: ImageAddressMode::Repeat,
        address_mode_v: ImageAddressMode::Repeat,
        mag_filter: ImageFilterMode::Linear,
        min_filter: ImageFilterMode::Linear,
        mipmap_filter: ImageFilterMode::Linear,
        ..default()
    });
    with_smaller(image)
}

/// Gradient maps in one picture, one row each.
fn gradient_image(rows: &[Vec<(f32, u32)>]) -> Image {
    const WIDE: usize = 256;
    let color = |c: u32| Color::srgb_u8((c >> 16) as u8, (c >> 8) as u8, c as u8).to_linear();
    let mut data = Vec::with_capacity(WIDE * rows.len() * 4);
    for map in rows {
        for x in 0..WIDE {
            let t = x as f32 / (WIDE - 1) as f32;
            let next = map.iter().position(|s| s.0 >= t).unwrap_or(map.len() - 1).max(1);
            let (from, to) = (map[next - 1], map[next]);
            let share = ((t - from.0) / (to.0 - from.0)).clamp(0.0, 1.0);
            data.extend(Srgba::from(color(from.1).mix(&color(to.1), share)).to_u8_array());
        }
    }
    let size = Extent3d { width: WIDE as u32, height: rows.len() as u32, depth_or_array_layers: 1 };
    Image::new(
        size,
        TextureDimension::D2,
        data,
        TextureFormat::Rgba8UnormSrgb,
        RenderAssetUsages::RENDER_WORLD,
    )
}

/// Strokes cut from Ondrej's art: sheets of them, and single ones. Smaller
/// copies go with each picture, so far strokes stay calm.
fn picture(png: &[u8]) -> Image {
    let image = Image::from_buffer(
        png,
        ImageType::Format(ImageFormat::Png),
        CompressedImageFormats::NONE,
        false,
        ImageSampler::Default,
        RenderAssetUsages::RENDER_WORLD,
    )
    .expect("the pictures are part of the game");
    with_smaller(image)
}

pub fn with_smaller(mut image: Image) -> Image {
    let (mut w, mut h) = (image.width() as usize, image.height() as usize);
    let mut data = image.data.take().unwrap_or_default();
    let mut from = 0;
    // The finely painted things of the trial need more steps than the small paintings.
    let smaller = if cfg!(feature = "rich") && w.min(h) >= 512 { 8 } else { 4 };
    let smaller = smaller.min(w.min(h).max(1).ilog2());
    for _ in 0..smaller {
        let next = data.len();
        for y in 0..h / 2 {
            for x in 0..w / 2 {
                for c in 0..4 {
                    let at = |dx, dy| data[from + ((y * 2 + dy) * w + x * 2 + dx) * 4 + c] as u16;
                    data.push(((at(0, 0) + at(1, 0) + at(0, 1) + at(1, 1)) / 4) as u8);
                }
            }
        }
        (from, w, h) = (next, w / 2, h / 2);
    }
    image.data = Some(data);
    image.texture_descriptor.mip_level_count = smaller + 1;
    image
}

/// A painting the page has already read.
pub fn sheet(wide: u32, pixels: Vec<u8>) -> Image {
    let size =
        Extent3d { width: wide, height: pixels.len() as u32 / 4 / wide, depth_or_array_layers: 1 };
    let mut image = with_smaller(Image::new(
        size,
        TextureDimension::D2,
        pixels,
        TextureFormat::Rgba8UnormSrgb,
        RenderAssetUsages::RENDER_WORLD,
    ));
    image.sampler = ImageSampler::Descriptor(ImageSamplerDescriptor {
        address_mode_u: ImageAddressMode::MirrorRepeat,
        address_mode_v: ImageAddressMode::MirrorRepeat,
        mag_filter: ImageFilterMode::Linear,
        min_filter: ImageFilterMode::Linear,
        mipmap_filter: ImageFilterMode::Linear,
        anisotropy_clamp: 8,
        ..default()
    });
    image
}

impl Paint {
    pub fn get(&self, name: &str) -> Handle<BlobMaterial> {
        self.by_name[name].clone()
    }

    /// The paint with this number in the place around the player.
    pub fn of_place(&self, n: usize) -> Handle<BlobMaterial> {
        self.place[n.min(self.place.len() - 1)].clone()
    }

    pub fn ground(&self) -> Handle<BlobMaterial> {
        self.ground.clone()
    }

    pub fn mix(images: &mut Assets<Image>, materials: &mut Assets<BlobMaterial>) -> Paint {
        let rows: Vec<_> = RECIPES.iter().map(|r| r.map.to_vec()).collect();
        let gradients = images.add(gradient_image(&rows));
        let mut paint = Paint {
            masks: images.add(mask_image(1.0)),
            strokes: images.add(picture(include_bytes!("../assets/strokes.png"))),
            dabs: images.add(picture(include_bytes!("../assets/dabs.png"))),
            fresh: true,
            ..default()
        };
        for (row, r) in RECIPES.iter().enumerate() {
            let row = (row as f32 + 0.5) / rows.len() as f32;
            paint.by_name.insert(r.name, materials.add(paint.blob(r, row, &gradients)));
        }
        paint
    }

    /// Takes the paintings and the colours of the place the player has come to.
    /// Without new paintings the old ones stay.
    pub fn of(
        &mut self,
        land: &Land,
        images: &mut Assets<Image>,
        materials: &mut Assets<BlobMaterial>,
    ) {
        let sheets = crate::bridge::with(|b| std::mem::take(&mut b.sheets));
        if sheets.len() > 1 {
            // Only the newest: the ground and the sky.
            let newest = sheets.into_iter().rev().take(2).rev();
            self.sheets = newest.map(|(wide, pixels)| images.add(sheet(wide, pixels))).collect();
        }
        const STOPS: [f32; 5] = [0.0, 0.25, 0.5, 0.7, 1.0];
        let hex = |c: &String| u32::from_str_radix(c.trim_start_matches('#'), 16).unwrap_or(0);
        let mut rows: Vec<Vec<_>> = land
            .drawn
            .paints
            .iter()
            .map(|(_, colours)| STOPS.into_iter().zip(colours.iter().map(hex)).collect())
            .collect();
        // The ground's strokes take the colours of its grass.
        let grass = land.drawn.paints.iter().position(|p| p.0 == "field").unwrap_or(0);
        rows.push(rows[grass].clone());
        let gradients = images.add(gradient_image(&rows));
        let at = |row: usize| (row as f32 + 0.5) / rows.len() as f32;
        self.place = (land.drawn.paints.iter().enumerate())
            .map(|(i, (name, _))| materials.add(self.blob(kind(name), at(i), &gradients)))
            .collect();
        #[cfg(feature = "rich")]
        {
            let names = land.drawn.paints.iter().zip(&self.place);
            self.crowns = names.filter(|(p, _)| p.0 == "crown").map(|(_, h)| h.clone()).collect();
        }
        self.ground = materials.add(self.blob(&PICTURE, at(rows.len() - 1), &gradients));
        self.fresh = true;
    }

    fn blob(&self, r: &Recipe, row: f32, gradients: &Handle<Image>) -> BlobMaterial {
        let picture = r.place == Place::Picture;
        let base = StandardMaterial {
            base_color_texture: if picture { self.sheets.first().cloned() } else { None },
            perceptual_roughness: r.rough,
            metallic: r.metal,
            // Lets the ragged ends of strokes fade within a dot.
            alpha_mode: match r.name {
                _ if picture => AlphaMode::Opaque,
                "ground" | "far" => AlphaMode::Opaque,
                _ => AlphaMode::AlphaToCoverage,
            },
            ..default()
        };
        let place = match r.place {
            Place::Actor => 0.0,
            Place::Scenery | Place::Town => 1.0,
            Place::Ground | Place::Field | Place::Picture => 2.0,
        };
        let town = match r.place {
            Place::Picture => 1.0,
            Place::Town | Place::Field => 2.0,
            _ => 0.0,
        };
        let extension = Blob {
            layers: std::array::from_fn(|i| {
                r.layers.get(i).map_or(Vec4::ZERO, |l| {
                    Vec4::new(l.pattern as u32 as f32, l.amount, l.cut, l.soft)
                })
            }),
            brush: Vec4::new(r.brush.stroke as u32 as f32, r.brush.amount, r.brush.scale, r.rich),
            map: Vec4::new(row, 0.0, 0.0, 0.0),
            look: Vec4::new(r.scale, 0.0, 0.0, 0.0),
            tone: Vec4::new(r.base, r.accent, 0.0, r.glow),
            more: Vec4::new(place, if r.place == Place::Ground { 0.5 } else { 0.1 }, 0.0, 1.0),
            town: Vec4::new(town, r.flat as u32 as f32, 0.0, 0.0),
            shade: Vec4::ONE,
            sun: Vec4::ONE,
            walker: Vec4::ONE,
            masks: self.masks.clone(),
            gradients: gradients.clone(),
            strokes: self.strokes.clone(),
            dabs: self.dabs.clone(),
            #[cfg(feature = "rich")]
            fine: Vec4::ZERO,
            #[cfg(feature = "rich")]
            tiles: None,
        };
        BlobMaterial { base, extension }
    }
}

/// Moves the view towards its goal and keeps every material in step with it.
fn follow_look(
    time: Res<Time>,
    mut look: ResMut<Look>,
    mut shown: Local<Option<Look>>,
    mut paint: ResMut<Paint>,
    mut images: ResMut<Assets<Image>>,
    mut materials: ResMut<Assets<BlobMaterial>>,
) {
    if look.flat != look.flat_goal {
        let step = if look.calm { 1.0 } else { time.delta_secs() * 1.6 };
        let gap = look.flat_goal - look.flat;
        look.flat =
            if gap.abs() <= step { look.flat_goal } else { look.flat + step * gap.signum() };
    }
    if look.deep != look.deep_goal {
        let step = if look.calm { 1.0 } else { time.delta_secs() * 1.4 };
        let gap = look.deep_goal - look.deep;
        look.deep =
            if gap.abs() <= step { look.deep_goal } else { look.deep + step * gap.signum() };
    }
    if *shown == Some(*look) && !paint.fresh {
        return;
    }
    paint.fresh = false;
    if shown.is_some_and(|s| s.blur != look.blur) {
        // Same handle, new picture: the materials below pick it up.
        let _ = images.insert(&paint.masks, mask_image(look.blur));
    }
    *shown = Some(*look);
    let flat = smooth(look.flat);
    let spirit = paint.get("spirit");
    for handle in paint.by_name.values().chain(&paint.place).chain([&paint.ground]) {
        if let Some(mut m) = materials.get_mut(handle) {
            let blob = &mut m.extension;
            blob.look.y = look.blend as f32;
            blob.look.z = flat;
            (blob.map.y, blob.map.z, blob.map.w) = (look.step as f32, look.strokes, look.rich);
            // Only high contrast draws an outline, and only around those who act.
            blob.look.w = (look.contrast && blob.more.x < 0.5) as u32 as f32 * 0.95;
            blob.tone.z = if *handle == spirit { 0.0 } else { look.pale };
            let light = if look.mapped { look.light } else { MEADOW_LIGHT };
            blob.shade = light.shade.extend(look.blurs_from());
            blob.sun = light.sun.extend(1.0);
            blob.walker.w = if blob.tone.w > 0.35 { 1.0 } else { look.reds };
            // Only what stands hides the player. In 3D the camera comes closer instead,
            // and leaves give way.
            blob.town.z = match blob.town.x > 1.5 && blob.more.x < 1.5 && flat < 0.5 {
                true if look.deep < 0.5 => look.away,
                true => -1.0,
                false => 0.0,
            };
            blob.town.w = look.airy();
            blob.more.z = look.contrast as u32 as f32;
            blob.more.w = !look.calm as u32 as f32;
        }
    }
}

/// Everything the wind moves, and what gives way to the player's feet.
#[derive(Component)]
pub struct Grows;

/// Tells leaves and grass where the player stands.
fn tread(
    game: Res<crate::Game>,
    mut before: Local<Option<Vec3>>,
    growing: Query<&MeshMaterial3d<BlobMaterial>, With<Grows>>,
    fresh: Query<(), Added<Grows>>,
    mut materials: ResMut<Assets<BlobMaterial>>,
) {
    let now = crate::stage::ground(game.rules.body.at);
    if fresh.is_empty() && before.is_some_and(|b| b.distance(now) < 0.03) {
        return;
    }
    *before = Some(now);
    let all: HashSet<_> = growing.iter().map(|m| m.0.id()).collect();
    for id in all {
        if let Some(mut m) = materials.get_mut(id) {
            let blob = &mut m.extension;
            blob.walker = now.extend(blob.walker.w);
        }
    }
}

pub fn smooth(t: f32) -> f32 {
    t * t * (3.0 - 2.0 * t)
}

pub struct LookPlugin;

impl Plugin for LookPlugin {
    fn build(&self, app: &mut App) {
        load_shader_library!(app, "sun.wesl");
        embedded_asset!(app, "blob.wesl");
        embedded_asset!(app, "plain.wesl");
        app.init_resource::<Look>()
            .add_plugins((
                MaterialPlugin::<BlobMaterial>::default(),
                MaterialPlugin::<Plain>::default(),
            ))
            .add_systems(PostStartup, follow_look)
            .add_systems(PreUpdate, follow_look)
            .add_systems(Update, tread);
    }
}
