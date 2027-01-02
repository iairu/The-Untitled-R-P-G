// The look of the game, in four steps:
//   1. Gaussian-blurred noise is bent into patterns and cut by a curve.
//   2. Four such layers go over each other, all with a difference blend.
//   3. PBR lighting turns the grey layers into light and shadow.
//   4. A gradient map, one per kind of object, turns the result into colour,
//      and colour blends add the accent, brush strokes and the sun.
//      Sunlight brings the colour out; shadow takes it away.
// What each kind of object uses is written in recipes.rs.
// Things are built from cards, one brush stroke each, made in brushwork.rs.
// A stroke has one flat tone, and its edge is the edge of the painted stroke.
import bevy_pbr::render::{
    forward_io::{Vertex, VertexOutput, FragmentOutput, decompress_vertex},
    mesh_functions,
    pbr_bindings,
    mesh_view_bindings::{globals, lights, view},
    pbr_types::{PbrInput, pbr_input_new},
    view_transformations::{direction_view_to_world, position_world_to_clip},
    pbr_functions::{calculate_view, main_pass_post_lighting_processing},
};
import package::sun::{Surface, lit};

struct Blob {
    // x: pattern, y: amount, z: where the curve cuts, w: softness
    layers: array<vec4<f32>, 4>,
    // x: which stroke, y: amount, z: scale, w: saturating overlay
    brush: vec4<f32>,
    // x: row in the gradient picture, y: 1 shows only masks, 2 only greys,
    // z: strength of all strokes, w: strength of all overlays
    map: vec4<f32>,
    // x: mask scale, y: base blend (0 = difference), z: flatness (1 = 2D), w: rim strength
    look: vec4<f32>,
    // x: base tone, y: accent, z: how pale a spirit sees it, w: glow
    tone: vec4<f32>,
    // x: 0 actor, 1 scenery, 2 ground, y: relief,
    // z: 1 for high contrast, w: 0 to hold the sun shafts still
    more: vec4<f32>,
    // y: 1 a flat wall or roof.
    // x: 1 the town's own ground painting, 2 a thing in a town,
    // z: how far the camera is, if this may hide the player. Below 0 leaves give way to it.
    // w: how rich the light and the air are
    town: vec4<f32>,
    // What shade multiplies with, and in w how far from the camera the distance begins.
    // Then how sunlight tints people.
    shade: vec4<f32>,
    sun: vec4<f32>,
    // xyz: where the player stands, w: how much of a strong red is kept (1 is all).
    walker: vec4<f32>,
    // x: 1 for ground with real grass, stones and earth on it, 2 for real leaves.
    @if(RICH) fine: vec4<f32>,
};

@group(constants::MATERIAL_BIND_GROUP) @binding(100) var<uniform> blob: Blob;
@group(constants::MATERIAL_BIND_GROUP) @binding(101) var masks: texture_2d<f32>;
@group(constants::MATERIAL_BIND_GROUP) @binding(102) var masks_sampler: sampler;
@group(constants::MATERIAL_BIND_GROUP) @binding(103) var gradients: texture_2d<f32>;
@group(constants::MATERIAL_BIND_GROUP) @binding(104) var strokes: texture_2d<f32>;
@group(constants::MATERIAL_BIND_GROUP) @binding(105) var dabs: texture_2d<f32>;
@if(RICH) @group(constants::MATERIAL_BIND_GROUP) @binding(106) var tiles: texture_2d_array<f32>;
@if(RICH) @group(constants::MATERIAL_BIND_GROUP) @binding(107) var tiles_sampler: sampler;

// Blend modes as in a paint program. They work on greys and on colours.
fn blend(mode: i32, a: vec3<f32>, b: vec3<f32>) -> vec3<f32> {
    switch mode {
        case 1: { return a * b; }                                    // multiply
        case 3: {                                                    // overlay
            return select(1.0 - 2.0 * (1.0 - a) * (1.0 - b), 2.0 * a * b, a < vec3(0.5));
        }
        case 5: { return abs(a - b); }                               // difference
        case 6: { return a + b - 2.0 * a * b; }                      // exclusion
        case 7: { return min(a / max(1.0 - b, vec3(0.25)), vec3(1.0)); } // dodge
        default: { return a; }
    }
}

struct Patterns {
    wide: f32,
    middle: f32,
    brushed: f32,
    up: f32,
};

fn pattern(which: i32, p: Patterns) -> f32 {
    switch which {
        case 0: { return p.wide; }
        case 1: { return p.middle; }
        case 2: { return 1.0 - smoothstep(0.0, 0.16, abs(p.wide - p.middle)); }
        case 3: { return 0.5 + 0.5 * sin(p.up * 26.0 + (p.wide - 0.5) * 14.0); }
        case 4: { return p.brushed; }
        default: { return p.up; }
    }
}

// Lays one layer over the tone. The curve turns a soft pattern into an edge.
fn lay(under: f32, layer: vec4<f32>, p: Patterns) -> f32 {
    let m = pattern(i32(layer.x + 0.5), p);
    let w = max(fwidth(m), 0.004) + layer.w;
    let over = smoothstep(layer.z - w, layer.z + w, m);
    if blob.map.y > 0.5 && blob.map.y < 1.5 {
        return abs(under - over * 0.5);
    }
    let mode = select(select(5, 6, blob.look.y > 0.5), 0, blob.look.y > 1.5);
    return mix(under, blend(mode, vec3(under), vec3(over)).x, layer.y);
}

// How much ink a brush stroke leaves here, from 0 to 1.
fn ink(uv: vec2<f32>, turn: f32, size: f32) -> f32 {
    // Two sizes, one lying across, take turns so the strokes never repeat in rows.
    let far = log2(max(size * 256.0, 1.0));
    var four = vec4(0.0);
    if turn < 1.0 { four = textureSampleLevel(strokes, masks_sampler, uv, far) * (1.0 - turn); }
    if turn > 0.0 {
        four += textureSampleLevel(strokes, masks_sampler, vec2(uv.x * 0.8 + uv.y * 0.3, uv.y * 0.8 - uv.x * 0.3) + 0.37, far) * turn;
    }
    return 1.0 - smoothstep(0.10, 0.68, four[i32(blob.brush.x + 0.5)]);
}

fn gradient(tone: f32) -> vec3<f32> {
    // Stay half a dot inside the row, or its two ends would mix.
    let u = clamp(tone, 0.0, 1.0) * (255.0 / 256.0) + 0.5 / 256.0;
    return textureSampleLevel(gradients, masks_sampler, vec2(u, blob.map.x), 0.0).rgb;
}

fn grey(c: vec3<f32>) -> f32 {
    return dot(c, vec3(0.2126, 0.7152, 0.0722));
}

// Reds far purer than everything around them are drawn in to a warm brick. Orange,
// gold and skin hold little more red than green, so they stay as they are.
fn calm_reds(c: vec3<f32>) -> vec3<f32> {
    let seen = sqrt(max(c, vec3(0.0)));
    let other = max(seen.g, seen.b);
    let cut = max(seen.r - other - 0.26, 0.0) * (1.0 - blob.walker.w);
    // What is taken away comes back as a little grey, so nothing turns dark.
    let calm = vec3(seen.r - cut, seen.gb) + 0.22 * cut;
    return calm * calm;
}

// How bright something of this tone is here. Most things are dull, and for those the gleam is
// left out, which would not show.
fn light_on(pbr: PbrInput, tone: f32) -> f32 {
    var s: Surface;
    s.at = pbr.world_position;
    s.n = pbr.N;
    s.built = pbr.world_normal;
    s.v = pbr.V;
    s.color = vec3(tone);
    s.metal = pbr.material.metallic;
    s.rough = pbr.material.perceptual_roughness;
    s.shine = select(0.0, 0.04, s.metal > 0.01 || s.rough < 0.45);
    s.dot = pbr.frag_coord.xy;
    s.shaded = true;
    return grey(lit(s));
}

// The ground is laid down in three coats of strokes as long as a person. Each has the one
// colour the map has under its middle, so paths and meadows end in bristles, not in a blur.
// `coats` is how many of them are wanted.
fn strokes_over(map: vec3<f32>, at: vec2<f32>, uv: vec2<f32>, flat: f32, coats: i32) -> vec3<f32> {
    let ux = dpdx(uv);
    let uy = dpdy(uv);
    // Strokes that are only a few dots wide would flicker.
    let size = max(length(dpdx(at)), length(dpdy(at)));
    let seen = (1.0 - smoothstep(0.08, 0.3, size)) * (1.0 - flat);
    if seen < 0.02 { return map; }
    var turns = vec3(0.45, -0.35, 1.25);
    var longs = vec3(3.4, 2.7, 2.1);
    var wides = vec3(1.25, 0.95, 0.75);
    // From the top coat down, for as long as something below still shows.
    var color = vec3(0.0);
    var open = 1.0;
    for (var i = 2; i > 2 - coats && open > 0.03; i--) {
        let turn = turns[i];
        let along = vec2(cos(turn), sin(turn));
        let across = vec2(-along.y, along.x);
        let long = longs[i];
        let wide = wides[i];
        var cell = vec2(dot(at, along) / long, dot(at, across) / wide + f32(i) * 0.37);
        let row = floor(cell.y);
        cell.x += fract(sin(row * 12.9898 + f32(i) * 4.1) * 437.585);
        let name = vec2(floor(cell.x), row);
        let luck = fract(sin(vec2(dot(name, vec2(127.1, 311.7)), dot(name, vec2(269.5, 183.3)))) * 437.585);
        let inside = cell - name;
        let dab = floor(luck.x * 16.0);
        let corner = vec2(dab % 2.0, floor(dab * 0.5));
        let paint = textureSampleLevel(dabs, masks_sampler,
            (corner + vec2(0.01, 0.02) + vec2(0.98, 0.96) * inside) * vec2(0.5, 0.125), log2(max(size * 0.5 * 256.0 / long, 1.0)));
        if paint.r < 0.2 { continue; }
        let to = along * (0.5 - inside.x) * long + across * (0.5 - inside.y) * wide;
        let own = textureSampleGrad(pbr_bindings::base_color_texture, pbr_bindings::base_color_sampler,
            uv + to / vec2(144.0, 128.57), ux, uy).rgb;
        let tone = 1.0 + 0.26 * (luck.y - 0.5) + 0.34 * (paint.g - 0.5);
        let here = smoothstep(0.2, 0.45, paint.r) * seen * open;
        color += own * tone * here;
        open -= here;
    }
    return color + map * open;
}

@if(RICH)
struct Fine {
    // What the painting's colour is multiplied with, and how high the dot lies in its tile.
    ink: vec4<f32>,
    // Which way it faces, and in w how much stone it is.
    n: vec4<f32>,
};

// Real ground on the painted one: grass, trodden earth, paving and dug soil, each from its own
// tile. Where two of them meet, whatever stands higher wins, so stones stick out of the grass.
// Everything lies flat on the world, and costs two looks a tile, two more for grass.
@if(RICH)
fn fine_ground(at: vec3<f32>, uv: vec2<f32>, n0: vec3<f32>, sight: vec3<f32>) -> Fine {
    // How many metres each tile covers, and how deep it is.
    let wide = array<f32, 4>(3.2, 2.6, 2.8, 2.6);
    let deep = array<f32, 4>(0.07, 0.02, 0.05, 0.05);
    let ax = dpdx(at.xz);
    let ay = dpdy(at.xz);
    // Beyond its edge the painting goes on as in a mirror. Edges fray a little.
    let fray = (textureSampleLevel(masks, masks_sampler, at.xz * 0.31, 0.0).b - 0.5) * 0.012;
    let sheet = 1.0 - abs(1.0 - abs(uv + fray));
    let found = textureSampleLevel(tiles, tiles_sampler, sheet, 10, 0.0).rgb;
    let share = vec4(max(1.0 - found.r - found.g - found.b, 0.0), found);
    // Grass takes one of eight places in its tile from spot to spot, so it never repeats.
    let spot = textureSampleLevel(masks, masks_sampler, at.xz * 0.017, 0.0).r * 9.0;
    let step_in = smoothstep(0.3, 0.7, fract(spot));
    let lean = sight.xz / max(-sight.y, 0.3);
    var ink = vec3(0.0);
    var slope = vec2(0.0);
    var high = 0.0;
    var whole = 0.0;
    var stone = 0.0;
    for (var i = 0; i < 4; i++) {
        if share[i] < 0.02 { continue; }
        for (var k = 0; k < 2; k++) {
            var part = share[i];
            var here = at.xz / wide[i];
            if i == 0 {
                part *= select(1.0 - step_in, step_in, k == 1);
                here += sin((floor(spot) + f32(k)) * vec2(127.1, 311.7)) * 3.7;
            } else if k == 1 { break; }
            if part < 0.02 { continue; }
            let dx = ax / wide[i];
            let dy = ay / wide[i];
            // What lies deeper moves less when one walks past it.
            let first = textureSampleGrad(tiles, tiles_sampler, here, i + 5, dx, dy).b;
            here += lean * (0.7 - first) * deep[i] / wide[i];
            let relief = textureSampleGrad(tiles, tiles_sampler, here, i + 5, dx, dy).rgb;
            let paint = textureSampleGrad(tiles, tiles_sampler, here, i, dx, dy).rgb * 2.0;
            let weight = part * part * (0.06 + relief.b * relief.b);
            ink += paint * weight;
            slope += (relief.rg * 2.0 - 1.0) * weight;
            high += relief.b * weight;
            stone += select(0.0, weight, i == 2);
            whole += weight;
        }
    }
    var out: Fine;
    whole = max(whole, 1e-5);
    let s = slope / whole;
    out.ink = vec4(ink, high) / whole;
    out.n = vec4(normalize(n0 + vec3(s.x, 0.0, s.y) * 1.15), stone / whole);
    return out;
}

// Hatching as in the drawings: every line runs the same way and wavers a little, none
// cross, and where it is darker more of them lie in between. `bare` says where the slope
// is, and each line ends there by itself. Returns how much ink lies here.
fn hatched(at: vec3<f32>, bare: f32, dark: f32, size: f32) -> f32 {
    let apart = 0.2;
    // Lines too close for the screen's dots become an even tone.
    let fine = smoothstep(0.25, 0.6, size / apart);
    let even = 0.3 * bare * (0.5 + 0.5 * dark);
    if fine > 0.99 { return even; }
    let waver = textureSampleLevel(masks, masks_sampler, at.xz * 0.021, 2.0).r - 0.5;
    let across = (dot(at.xz, vec2(0.72, 0.69)) + 0.25 * at.y + 1.1 * waver) / apart;
    let along = dot(at.xz, vec2(-0.69, 0.72)) - 0.25 * at.y;
    var ink = 0.0;
    // The long lines first, then the short ones between them.
    for (var i = 0; i < 2; i++) {
        let place = across + 0.5 * f32(i);
        let row = floor(place);
        let luck = fract(sin(vec3(row, row + 31.7, row + 77.1) * 12.9898) * 437.585);
        let long = select(1.9, 1.0, i == 1) * (0.75 + 0.5 * luck.x);
        let cell = along / long + luck.y * 7.0;
        let own = fract(sin(vec2(floor(cell) + row * 17.3, floor(cell) * 3.1 + row * 5.7)) * 437.585);
        let t = fract(cell);
        // Pressed down in the middle and lifted at the ends, which are never in a row.
        let press = smoothstep(0.02, 0.12 + 0.2 * own.x, t) * (1.0 - smoothstep(0.72 + 0.2 * own.y, 0.97, t));
        let needs = select(0.15 + 0.5 * own.x, 0.5 + 0.35 * own.x, i == 1);
        let here = select(bare, dark * bare, i == 1);
        let wide = (0.10 + 0.07 * luck.z + 0.05 * dark) * press * smoothstep(needs - 0.06, needs + 0.14, here);
        // Off the middle by its own little way, with a slight tilt.
        let off = abs(fract(place) - 0.5 - 0.10 * (luck.y - 0.5) - 0.12 * (own.y - 0.5) * (t - 0.5));
        let soft = max(size / apart * 0.7, 0.02);
        ink = max(ink, (1.0 - smoothstep(wide - soft, wide + soft, off)) * step(0.005, wide) * min(wide / soft, 1.0));
    }
    return mix(0.85 * ink, even, fine);
}

// The wind here and now: long gusts, and a quick flutter in them.
fn wind(p: vec3<f32>) -> vec3<f32> {
    let t = globals.time * blob.more.w;
    let gust = sin(t * 0.9 - p.x * 0.16 - p.z * 0.09) + 0.5 * sin(t * 1.7 - p.x * 0.31 + p.z * 0.2);
    let flutter = sin(t * 4.3 + p.x * 2.3 + p.y * 3.1 + p.z * 1.7);
    return vec3(0.8 * gust + 0.35 * flutter, 0.25 * flutter, 0.35 * gust) * blob.more.w;
}

// In 3D leaves give way to the camera and to its view of the player: 0 is gone, 1 is whole.
// This keeps the player in sight, and a screen full of leaves would be slow to draw.
fn parted(at: vec3<f32>) -> f32 {
    let eye = view.world_position;
    let ahead = -direction_view_to_world(vec3(0.0, 0.0, 1.0));
    let to = at - eye;
    let along = dot(to, ahead);
    let until = dot(blob.walker.xyz + vec3(0.0, 1.5, 0.0) - eye, ahead) + 0.2;
    let beside = smoothstep(0.9, 1.7, length(to - ahead * along));
    return min(smoothstep(1.8, 3.4, length(to)), max(beside, smoothstep(until - 0.8, until, along)));
}

// Bands of sunlight lying on the world, drifting slowly.
fn shafts(p: vec3<f32>) -> f32 {
    let across = p.x * 0.83 + p.z * 0.35 + p.y * 0.6;
    let drift = globals.time * 0.004 * blob.more.w;
    let m = textureSample(masks, masks_sampler, vec2(across * 0.012 + drift, 0.37)).r;
    return smoothstep(0.5, 0.62, m);
}

// The teal light: one tapered stroke drawn by hand, or nothing where its card is empty. It
// starts quickly and thins out slowly. About every third has a thin second one further in.
fn teal(at: vec2<f32>, name: f32) -> f32 {
    let luck = fract(sin(name * vec3(127.1, 311.7, 74.7)) * 437.585);
    let along = select(at.x, 1.0 - at.x, luck.y > 0.5);
    let bow = 0.22 * (at.x * 2.0 - 1.0) * (at.x * 2.0 - 1.0) * (0.4 + luck.x);
    let worn = 0.05 * sin(at.x * 23.0 + luck.x * 40.0) * sin(at.x * 9.0 + luck.z * 17.0);
    let wide = (0.16 + 0.05 * luck.x + worn) * smoothstep(0.0, 0.14, along) * pow(max(1.0 - along, 0.0), 0.55);
    let soft = clamp(fwidth(at.y), 0.01, 0.2);
    var ink = 1.0 - smoothstep(wide - soft, wide + soft, abs(at.y - 0.24 - bow));
    if luck.z < 0.34 {
        let thin = 0.06 * smoothstep(0.22, 0.32, along) * smoothstep(0.78, 0.6, along);
        ink = max(ink, step(0.001, thin) * (1.0 - smoothstep(thin - soft, thin + soft, abs(at.y - 0.66 - bow))));
    }
    return ink;
}

@vertex
fn vertex(given: Vertex) -> VertexOutput {
    var out: VertexOutput;
    let v = decompress_vertex(given, given.instance_index);
    let shape = mesh_functions::get_world_from_local(given.instance_index);
    out.world_normal = mesh_functions::mesh_normal_local_to_world(v.normal, given.instance_index);
    out.world_position = mesh_functions::mesh_position_local_to_world(shape, vec4(v.position, 1.0));
    out.uv = v.uv;
    var corner = out.world_position.xyz;
    // How far the wind carries it.
    var blown = vec3(0.0);
@if(VERTEX_UVS_B)
    out.uv_b = v.uv_b;
@if(VERTEX_COLORS) {
    out.uv_b = v.uv_b;
    out.color = v.color;
    if v.color.z > 4.5 {
        // A stroke of teal light, lying where the light comes from as the picture shows it.
        let to_eye = direction_view_to_world(vec3(0.0, 0.0, 1.0));
        let way = vec3(-0.765, 0.62, 0.57);
        let light = normalize(way - to_eye * dot(way, to_eye));
        let normal = normalize(out.world_normal);
        let facing = dot(normal, to_eye);
        let edge = v.color.z > 6.5;
        // Copies of one shape in a town are not all lit alike.
        var name = fract(v.color.z);
        if blob.more.x > 0.5 { name = fract(name + dot(floor(shape[3].xyz * 4.0), vec3(0.137, 0.71, 0.319))); }
        let luck = fract(sin(name * 269.5 + 1.7) * 437.585);
        var run = (shape * vec4(v.tangent.xyz, 0.0)).xyz;
        var long = 0.55 * length(run);
        var inward = cross(normal, normalize(run));
        var here = smoothstep(0.05, 0.25, facing);
        if !edge {
            run = normalize(cross(to_eye, normal));
            inward = cross(to_eye, run);
            long = 0.55 * length(vec3(dot(shape[0].xyz, run), dot(shape[1].xyz, run), dot(shape[2].xyz, run)));
            here = smoothstep(0.02, 0.14, facing) * (1.0 - smoothstep(0.42, 0.56, facing));
        }
        here *= smoothstep(0.05, 0.3, -dot(inward, light)) * step(luck, select(0.9, 0.75, edge));
        // Nothing tiny, nothing that glows, nothing on a flat map or to a spirit.
        if long < 0.05 || blob.tone.w > 0.1 || blob.look.z > 0.5 || blob.tone.z > 0.5 { here = 0.0; }
        long = min(long, select(0.75, 1.1, edge)) * (0.8 + 0.5 * luck);
        let wide = clamp(0.6 * long, 0.07, 0.24);
        corner += (normalize(run) * long * v.color.x + inward * wide * v.color.y) * here;
        corner += to_eye * select(0.16, 0.07, edge) * step(0.001, here);
        out.color.z = 5.0 + 0.99 * name;
    } else if v.color.z > 0.5 {
        if blob.town.y > 0.5 || v.color.w > 3.5 {
            // On a flat wall, roof or stone strokes lie flat, as paint does.
            let run = (shape * vec4(v.tangent.xyz, 0.0)).xyz;
            let side = (shape * vec4(cross(v.normal, v.tangent.xyz), 0.0)).xyz;
            corner += run * v.color.x + side * v.color.y + out.world_normal * (0.02 + 0.02 * fract(v.color.z));
        } else {
        // Turn the card to the camera, along the longer side of the form here.
        let to_eye = direction_view_to_world(vec3(0.0, 0.0, 1.0));
        var run = (shape * vec4(v.tangent.xyz, 0.0)).xyz;
        var side = (shape * vec4(cross(v.normal, v.tangent.xyz), 0.0)).xyz;
        if length(side) > 1.4 * length(run) {
            let was = run;
            run = side;
            side = was;
        }
        let seen_run = run - to_eye * dot(run, to_eye);
        let seen_side = side - to_eye * dot(side, to_eye);
        let long = max(length(seen_run), 0.5 * length(run));
        let wide = max(max(length(seen_side), 0.5 * length(side)), 0.24 * long);
        let along = normalize(seen_run + 0.001 * direction_view_to_world(vec3(0.7, 0.7, 0.0)));
        let across = cross(to_eye, along);

        // Strokes on the far side would only cost time. Edge strokes lie on
        // top, and only where the form turns away.
        let facing = dot(out.world_normal, to_eye);
        let is_edge = v.color.z > 2.5;
        // It shrinks away on its way round, and never vanishes at once.
        let leaf = blob.town.z < -0.5 && v.color.w > 1.5 && v.color.w < 2.5;
        var open = 1.0;
        if leaf { open = parted(out.world_position.xyz); }
        let turned = open * select(smoothstep(-0.3, -0.05, facing), 1.0 - smoothstep(0.3, 0.5, abs(facing)), is_edge);
        corner += (along * long * v.color.x + across * wide * v.color.y) * turned;
        // Which stroke lies on top is settled once, or two at the same depth would take turns.
        corner += to_eye * (fract(v.color.z) - 0.5) * long * select(0.15, 0.6, blob.more.x > 0.5 && blob.more.x < 1.5);
        // Lie a little deeper than the form, so eyes and the like stay clear.
        // Grass and shore do the opposite: they cut back into what they touch.
        corner += to_eye * select(-0.2 * wide, 0.5, blob.more.x > 1.5);
        // Leaves and grass move with the wind. A leaf far away stays still.
        let grows = v.color.w > 1.5;
        if grows && blob.look.z < 0.5 {
            let blade = v.color.w > 2.5;
            let tip = step(0.0, v.color.x);
            let near = 1.0 - smoothstep(18.0, 45.0, distance(corner.xz, blob.walker.xz));
            blown = wind(out.world_position.xyz) * near * select(0.045 + 0.02 * tip, 0.05 * tip, blade);
            if blade {
                // Grass underfoot lies down, its tips pointing away from the feet.
                let off = out.world_position.xz - blob.walker.xz;
                let far = length(off);
                let press = tip * (1.0 - smoothstep(0.25, 1.3, far));
                let turn = off / max(far, 0.05) * press;
                corner += vec3(turn.x * 0.5, -0.34 * press, turn.y * 0.5);
            } else {
                // A bush makes room for whoever walks through it.
                let off = out.world_position.xyz - blob.walker.xyz;
                let far = length(off.xz);
                let low = 1.0 - smoothstep(1.2, 1.8, off.y);
                corner += vec3(off.x, 0.0, off.z) / max(far, 0.05) * 0.3 * low * (1.0 - smoothstep(0.2, 1.0, far));
            }
        }
        if open < 0.02 || facing < -0.3 || (is_edge && abs(facing) > 0.5) {
            corner = out.world_position.xyz;
        } else if is_edge {
            corner += to_eye * 0.3 * wide;
        }
        }
    }
}
    out.position = position_world_to_clip(corner + blown);
    // Strokes in the wind keep the order they have without it.
    let calm = position_world_to_clip(corner);
    out.position.z = calm.z / calm.w * out.position.w;
@if(VERTEX_OUTPUT_INSTANCE_INDEX)
    out.instance_index = given.instance_index;
    return out;
}

@fragment
fn fragment(in: VertexOutput) -> FragmentOutput {
    // What stands between the camera and the player opens, with a ragged edge.
    if blob.town.z > 0.5 {
        let eye = view.world_position;
        let ahead = -direction_view_to_world(vec3(0.0, 0.0, 1.0));
        let to = in.world_position.xyz - eye;
        let along = dot(to, ahead);
        let ragged = textureSampleLevel(masks, masks_sampler, in.world_position.xy * 0.13 + in.world_position.zz * 0.07, 0.0).g;
        let hole = 1.5 + 2.4 * ragged;
        if along < blob.town.z - 1.4 && length(to - ahead * along) < hole { discard; }
    }
@if(VERTEX_COLORS) {
    if blob.town.z < -0.5 && in.color.w > 1.5 && in.color.w < 2.5 && in.color.z < 0.5 {
        let ragged = textureSampleLevel(masks, masks_sampler, in.world_position.xy * 0.13 + in.world_position.zz * 0.07, 0.0).g;
        if parted(in.world_position.xyz) < 0.6 + 0.35 * ragged { discard; }
    }
}
    // The brush stroke this dot belongs to, if any.
    var kind = 0.0;
    var streak = 0.5;
    var cover = 1.0;
    var light_here = 0.0;
    // How far out a leaf lies.
    var depth = 1.0;
@if(VERTEX_COLORS) {
    kind = in.color.z;
    let dab = textureSample(dabs, masks_sampler, in.uv_b);
    if kind > 4.5 {
        light_here = teal(in.uv_b, fract(kind));
        if light_here < 0.5 { discard; }
        kind = 0.0;
    } else if kind > 0.5 {
        if dab.r < 0.2 { discard; }
        cover = smoothstep(0.2, 0.7, dab.r);
        streak = dab.g;
        depth = dab.b;
    }
}
    let flat = blob.look.z;
    let is_picture = blob.town.x > 0.5 && blob.town.x < 1.5;
    var pbr = pbr_input_new();
    pbr.material.flags = pbr_bindings::material.flags;
    pbr.material.metallic = pbr_bindings::material.metallic;
    pbr.material.perceptual_roughness = pbr_bindings::material.perceptual_roughness;
    pbr.frag_coord = in.position;
    pbr.world_position = in.world_position;
    pbr.world_normal = in.world_normal;
    pbr.N = normalize(in.world_normal);
    pbr.V = calculate_view(in.world_position, view.clip_from_view[3].w == 1.0);
    var painted_map = vec3(0.0);
    if is_picture {
        painted_map = textureSampleBias(pbr_bindings::base_color_texture, pbr_bindings::base_color_sampler, in.uv, view.mip_bias).rgb;
    }
    // Under the real ground one faint coat of strokes is enough.
    var fine_here = 0.0;
@if(RICH) {
    fine_here = select(0.0, 1.0, blob.fine.x > 0.5 && blob.fine.x < 1.5 && in.world_position.y > -0.35) * (1.0 - flat);
}
    if is_picture { painted_map = mix(strokes_over(painted_map, in.world_position.xz, in.uv, flat, select(3, 1, fine_here > 0.5)), painted_map, 0.45 * fine_here); }

    var uv = in.uv;
    var up = 1.0 - in.uv.y;
    if blob.more.x > 1.5 {
        uv = in.world_position.xz;
        up = 0.5;
    } else if blob.town.y > 0.5 {
        // Walls and roofs are flat, so the pattern lies on the world here too.
        let at = in.world_position.xyz;
        uv = vec2(at.x + at.z, at.y * 1.2 + at.z * 0.4) * 0.6;
        up = 0.5;
    } else if blob.more.x > 0.5 {
        // Scenery never turns, so the pattern can face the camera's side.
        // Undo the fold first, or it would slide while the view changes.
        let n = normalize(in.world_normal);
        let c = cos(flat * 1.5708);
        let s = sin(flat * 1.5708);
        let stood = vec3(n.x, c * n.y - s * n.z, s * n.y + c * n.z);
        uv = vec2(stood.x, (stood.y - stood.z) * 0.707);
        up = stood.y * 0.5 + 0.5;
    }
    // A sheet of texture runs around a thing twice as far as up it.
    let around = select(vec2(1.0), vec2(2.0, 1.0), blob.more.x < 0.5);
    let painted = uv * around * blob.brush.z;
    uv = uv * blob.look.x;
    var p: Patterns;
    // Red holds the widest blur, green the middle one, blue the narrowest.
    p.wide = textureSample(masks, masks_sampler, uv).r;
    p.middle = textureSample(masks, masks_sampler, uv * 1.9 + vec2(0.31, 0.17)).g;
    p.brushed = textureSample(masks, masks_sampler, uv * vec2(6.0, 0.7) + vec2(0.11, 0.43)).b;
    p.up = up;

    // Patterns finer than the screen's dots would only flicker, so they fade.
    let dot_size = max(length(dpdx(uv)), length(dpdy(uv)));
    let seen = 1.0 - 0.8 * smoothstep(0.005, 0.016, dot_size);
    // High contrast keeps the scenery quiet.
    let quiet = seen * (1.0 - 0.75 * blob.more.z * step(0.5, blob.more.x));
    let quiet_ink = 1.0 - 0.75 * blob.more.z * step(0.5, blob.more.x);
    let masks_only = blob.map.y > 0.5 && blob.map.y < 1.5;
    var tone = select(blob.tone.x, 0.0, masks_only);
    // The ground has its own painting, and only the light is taken from here.
    for (var i = 0; i < select(4, 0, is_picture); i++) {
        var layer = blob.layers[i];
        layer.y *= quiet;
        tone = lay(tone, layer, p);
    }
    let first = blob.layers[0];
    let shape = smoothstep(first.z - first.w - 0.02, first.z + first.w + 0.02,
        pattern(i32(first.x + 0.5), p));

    // Relief: the soft mask, before the cut, is also the height.
    let height = p.wide + p.middle * 0.5;
    let px = dpdx(in.world_position.xyz);
    let py = dpdy(in.world_position.xyz);
    let g = px * dpdx(height) / max(dot(px, px), 1e-6) + py * dpdy(height) / max(dot(py, py), 1e-6);
    pbr.N = normalize(pbr.N - g * blob.more.y * seen * (1.0 - flat));

    pbr.material.base_color = vec4(vec3(tone), 1.0);
    pbr.material.perceptual_roughness = clamp(
        pbr.material.perceptual_roughness - 0.25 * shape, 0.15, 1.0);

    let sun = shafts(in.world_position.xyz);
    let lit = light_on(pbr, tone);
    // How much light arrives, apart from how pale the surface is.
    // In 2D the shadows are gone, so a soft light from the top left shapes things.
    let side = dot(normalize(in.world_normal), vec3(-0.45, 0.77, -0.45));
    let light = mix(clamp(lit / max(tone, 0.05), 0.0, 1.4), 0.5 + 0.42 * side, flat);

    var out: FragmentOutput;
    if blob.map.y > 0.5 {
        let plain = select(tone * light, tone, masks_only);
        out.color = main_pass_post_lighting_processing(pbr, vec4(vec3(plain), cover));
        out.color.a = cover;
        return out;
    }

    var shown = tone * light;
    if kind > 2.5 {
        // Broken strokes along the edge: pale to the sun, dark away from it.
        shown = mix(0.16, min(shown + 0.3, 0.95), smoothstep(0.45, 0.75, light));
    } else if kind > 0.5 {
        shown += (fract(kind) - 0.5) * 0.17 * quiet;
    }
    shown = clamp(shown + (streak - 0.5) * 0.35 * step(0.5, kind), 0.0, 1.0);
    var color = gradient(shown);
    // The other end of the same gradient, laid over the first shape.
    if blob.tone.y > 0.0 && !is_picture { color = mix(color, blend(6, color, gradient(1.0 - shown)), blob.tone.y * shape * quiet); }
    // Colour comes alive in the sun and drains away in the shade.
    // What glows needs no sun.
    let open = select(smoothstep(0.3, 0.85, light), 1.0, blob.tone.w > 0.1);
    // Scenery is nearly grey until a sunbeam reaches it.
    let full = select(1.0, 0.6, blob.more.x > 0.5);
    var life = full * mix(0.35, 1.0, open) + 0.45 * sun * open;
    // A town shows the colours of its map as they are.
    if blob.town.x > 0.5 { life = 1.0; }
    if is_picture {
        color = painted_map;
@if(RICH) {
        if fine_here > 0.0 {
            let sight = normalize(in.world_position.xyz - view.world_position);
            let n0 = normalize(in.world_normal);
            let it = fine_ground(in.world_position.xyz, in.uv, n0, sight);
            let to_sun = lights.directional_lights[0].direction_to_light.xyz;
            // Sunlight comes in low, so every blade and stone has a bright and a dark side.
            let sunny = (max(dot(it.n.xyz, to_sun), 0.0) + 0.22) / (max(dot(n0, to_sun), 0.0) + 0.22);
            let skyish = 0.68 + 0.38 * it.n.y / max(n0.y, 0.3);
            color *= it.ink.rgb * mix(skyish, clamp(sunny, 0.3, 1.9), 0.25 + 0.6 * open) * (0.84 + 0.45 * it.ink.a);
            // Worn stone gleams a little where one looks towards the sun.
            let half = normalize(to_sun - sight);
            color += it.n.w * open * 0.30 * pow(max(dot(it.n.xyz, half), 0.0), 24.0) * vec3(1.0, 0.9, 0.7);
        }
}
        // Where the ground is sunk the map shows water: pale strokes of light run over it.
        let deep = smoothstep(-0.35, -0.6, in.world_position.y) * (1.0 - flat);
        let run = globals.time * (0.010 + 0.010 * blob.more.w);
        var a = 0.5;
        var b = 0.5;
        var gleam = 0.0;
        if in.world_position.y < -0.3 {
            let fine = log2(max(dot_size * 900.0, 1.0));
            a = textureSampleLevel(masks, masks_sampler, uv * vec2(2.2, 5.0) + vec2(run, run * 0.4), fine).b;
            b = textureSampleLevel(masks, masks_sampler, uv * vec2(2.6, 6.1) - vec2(run * 0.7, 0.3), fine).b;
            gleam = 1.0 - smoothstep(0.0, 0.05, abs(a - b));
        }
        // Where the ground breaks off one sees its slope, hatched by hand.
        let n = normalize(in.world_normal);
        let inside = step(max(abs(in.uv.x - 0.5), abs(in.uv.y - 0.5)), 0.5);
        let bare = smoothstep(0.06, 0.24, 1.0 - n.y) * smoothstep(-0.3, -0.05, in.world_position.y) * inside * (1.0 - flat);
        if bare > 0.01 {
            let earth = mix(color, vec3(0.45, 0.28, 0.15) * (0.55 + 1.1 * grey(painted_map)), 0.45);
            let steep = clamp(bare * 0.55 + 0.6 * (1.0 - light), 0.0, 1.0);
            let lines = hatched(in.world_position.xyz, bare, steep, length(px) + length(py));
            color = mix(color, earth, 0.6 * bare);
            color *= mix(vec3(1.0), vec3(0.34, 0.27, 0.33), lines);
        }
@if(VERTEX_UVS_B) {
        // Near the bank the bed shows through in pale strokes. Further out it is deep, and dark.
        let out = in.uv_b.x + 0.5 * (b - 0.5);
        let under = smoothstep(0.05, 0.2, in.uv_b.x) * (1.0 - flat);
        let bed = mix(color, vec3(0.50, 0.44, 0.27), 0.45 + 0.25 * smoothstep(0.45, 0.6, a)) + 0.05;
        let low = mix(color, color * vec3(0.42, 0.50, 0.62), smoothstep(1.3, 2.4, out));
        color = mix(color, mix(bed, low, smoothstep(0.95, 1.3, out)), under);
}
        color = mix(color, min(color * 1.25 + 0.10, vec3(1.0)), gleam * deep * 0.6);
    }
@if(RICH) {
@if(VERTEX_COLORS) {
    if blob.fine.x > 1.5 && light_here <= 0.0 {
        if kind < 0.5 {
            // The heart of a crown, seen between its leaves: more leaves, and darker ones.
            let p = in.world_position.xyz * 0.5;
            let m = abs(in.world_normal);
            var on = p.xz;
            if m.x > m.y && m.x > m.z { on = p.zy; } else if m.z > m.y { on = p.xy; }
            let paint = textureSample(tiles, tiles_sampler, on, 4).rgb * 2.0;
            color *= 0.62 * paint;
        } else {
            // Every leaf has its own green, and those further in lie in the shade of the rest.
            color *= mix(vec3(0.40, 0.44, 0.52), vec3(1.10, 1.08, 0.98), smoothstep(0.1, 0.9, depth));
            color *= mix(vec3(0.90, 1.0, 0.94), vec3(1.14, 1.04, 0.80), smoothstep(0.45, 0.85, streak));
        }
    }
}
}
    color = max(mix(vec3(grey(color)), color, life), vec3(0.0));
    // Overlay: a purer version of the colour over itself, in soft pools of light.
    let pure = clamp(mix(vec3(grey(color)), color, 1.9), vec3(0.0), vec3(1.0));
    let pool = smoothstep(0.35, 0.65, p.wide) * 0.6 + 0.4;
    color = mix(color, blend(3, color, pure), clamp(blob.brush.w * blob.map.w * pool * open * select(1.0, 0.3, blob.town.x > 0.5), 0.0, 1.0));
    // Multiply: strokes in the thing's own dark ink, never plain black.
    let stroke_dot = max(length(dpdx(painted)), length(dpdy(painted)));
    // A stroke is flat, so its own bristles take the place of the sheet.
    var wet = 0.0;
    if kind > 0.5 {
        wet = smoothstep(0.5, 0.2, streak);
    } else if blob.brush.y > 0.0 {
        wet = ink(painted, smoothstep(0.47, 0.53, p.wide), stroke_dot) * (1.0 - 0.85 * smoothstep(0.012, 0.04, stroke_dot));
    }
    let dye = select(mix(vec3(0.25), gradient(0.3), 0.75), painted_map * 0.8 + 0.1, is_picture);
    color = mix(color, blend(1, color, dye), clamp(wet * blob.brush.y * blob.map.z * quiet_ink * select(1.0, 0.5, is_picture) * (1.0 - 0.7 * fine_here), 0.0, 1.0));
    // Shade is multiplied with cold blue, sunbeams are dodged in with gold.
    color = mix(blend(1, color, blob.shade.rgb), color, open);
    let beam = select(1.0, 0.35, blob.town.x > 0.5);
    color = mix(color, blend(7, color, vec3(0.42, 0.30, 0.08)), sun * open * beam);
    if blob.more.x < 0.5 { color *= blob.sun.rgb; }
    if blob.tone.w > 0.0 { color += gradient(0.85) * blob.tone.w * 0.35; }

    // Unfolded as a map, the sheet ends where the town ends.
    if is_picture {
        let over = abs(in.uv - 0.5) * 2.0 + (p.middle - 0.5) * 0.06;
        color *= 1.0 - 0.85 * flat * smoothstep(0.98, 1.02, max(over.x, over.y));
    }

    // Richer light: a bright edge towards the sun, leaves it shines through, and air that
    // turns what is far into the light of the place.
    let rich = blob.town.w * (1.0 - flat);
    if rich > 0.01 {
        let to_sun = lights.directional_lights[0].direction_to_light.xyz;
        let sight = normalize(in.world_position.xyz - view.world_position);
        let level = normalize(vec3(to_sun.x, 0.25, to_sun.z));
        let towards = max(dot(sight, level), 0.0);
        let gold = blob.sun.rgb * vec3(1.0, 0.80, 0.48);
        let cool = blob.shade.rgb / max(grey(blob.shade.rgb), 0.05);
        // The sky lights what the sun does not reach, so no shade is ever dead.
        color += cool * (0.030 + 0.22 * color) * (1.0 - open) * rich * select(0.6, 1.0, is_picture);
        if blob.more.x < 1.5 {
            let n = normalize(in.world_normal);
            let edge = 1.0 - abs(dot(n, sight));
            let rim = edge * edge * smoothstep(-0.2, 0.5, dot(n, level)) * (0.3 + 0.7 * open);
            color += gold * (0.9 * color + 0.10) * rim * rich;
@if(VERTEX_COLORS) {
            if in.color.w > 1.5 && in.color.w < 3.5 {
                let bright = gradient(min(shown + 0.42, 0.95)) * (0.75 + 0.5 * streak);
                let top = smoothstep(-0.4, 0.9, n.y);
                color = mix(color, bright * (0.6 + 0.4 * gold), (0.60 * towards * towards * (0.35 + 0.65 * top) + 0.16 * top) * rich);
            }
}
        }
        let away = distance(view.world_position, in.world_position.xyz);
        let air = (0.58 * smoothstep(12.0, 95.0, away) + 0.10 * towards * smoothstep(4.0, 30.0, away)) * rich;
        let haze = mix(cool * 0.40, gold * 0.80, towards * towards * 0.85);
        color = mix(color, haze, air);
    }

    color = calm_reds(color);

    // To a spirit the world is a pencil drawing on cold paper.
    color = mix(color, vec3(0.80, 0.90, 1.0) * (0.10 + 0.95 * grey(color)), 0.88 * blob.tone.z);

    // A dark rim keeps characters readable against any ground.
    let rim = 1.0 - abs(dot(normalize(pbr.world_normal), pbr.V));
    color *= 1.0 - blob.look.w * smoothstep(0.62, 0.72, rim);
    // Ondrej's teal light is the same colour wherever it lies. Only the distance takes it back.
    if light_here > 0.0 {
        let near = 1.0 - smoothstep(14.0, 60.0, distance(view.world_position, in.world_position.xyz));
        color = mix(color, vec3(0.125, 0.791, 0.527), 0.9 * near);
    }

    out.color = main_pass_post_lighting_processing(pbr, vec4(color, cover));
    // The distance is left in the last few steps of the alpha, for the filter to blur.
    // Far strokes have a hard edge, because it will be soft anyway.
    let away = distance(view.world_position, in.world_position.xyz) - blob.shade.w;
    let behind = smoothstep(0.0, 22.0, away);
    out.color.a = select(cover, 1.0, cover > 0.9);
    if behind > 0.1 {
        if cover < 0.4 { discard; }
        out.color.a = 1.0 - 0.05 * behind;
    }
    return out;
}
