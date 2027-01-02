// Sculpted things: every dot knows its own colour, which way it faces, how deep in a corner it
// lies and what it is made of. The light is the game's own, with more sky and more edge.
import bevy_pbr::render::{
    forward_io::{VertexOutput, FragmentOutput},
    mesh_view_bindings::{lights, view},
    pbr_bindings,
    pbr_types::pbr_input_new,
    pbr_functions::{calculate_view, main_pass_post_lighting_processing},
};
import package::sun::{Surface, lit};

struct Sculpted {
    shade: vec4<f32>,
    sun: vec4<f32>,
    more: vec4<f32>,
};

@group(constants::MATERIAL_BIND_GROUP) @binding(100) var<uniform> given: Sculpted;
@group(constants::MATERIAL_BIND_GROUP) @binding(101) var relief: texture_2d<f32>;
@group(constants::MATERIAL_BIND_GROUP) @binding(102) var relief_sampler: sampler;
@group(constants::MATERIAL_BIND_GROUP) @binding(103) var stuff: texture_2d<f32>;
@group(constants::MATERIAL_BIND_GROUP) @binding(104) var dabs: texture_2d<f32>;

fn grey(c: vec3<f32>) -> f32 {
    return dot(c, vec3(0.2126, 0.7152, 0.0722));
}

@fragment
fn fragment(in: VertexOutput, @builtin(front_facing) front: bool) -> FragmentOutput {
    var out: FragmentOutput;
    let paint = textureSample(pbr_bindings::base_color_texture, pbr_bindings::base_color_sampler, in.uv).rgb;
    let here = textureSample(relief, relief_sampler, in.uv);
    let made = textureSample(stuff, relief_sampler, in.uv);
    if given.more.w > 0.5 {
        // Only the soft shade on the ground, in the colour shade has here.
        let cool = mix(given.shade.rgb / max(grey(given.shade.rgb), 0.05), vec3(1.0), 0.45);
        let dark = (1.0 - here.b) * (1.0 - given.more.x);
        out.color = vec4(mix(vec3(1.0), 0.30 * cool, clamp(dark, 0.0, 1.0)), 1.0);
        return out;
    }
    // Which way the dot faces: the relief lies on the smooth shape.
    let n0 = normalize(in.world_normal);
@if(VERTEX_TANGENTS) {
    let t = normalize(in.world_tangent.xyz - n0 * dot(in.world_tangent.xyz, n0));
    let b = cross(n0, t) * in.world_tangent.w;
}
@if(!VERTEX_TANGENTS) {
    let t = vec3(1.0, 0.0, 0.0);
    let b = vec3(0.0, 0.0, 1.0);
}
    let xy = here.rg * 2.0 - 1.0;
    let n = normalize(t * xy.x + b * xy.y + n0 * sqrt(max(1.0 - dot(xy, xy), 0.04)));
    let corner = here.b;

    var s: Surface;
    s.at = in.world_position;
    s.n = n;
    s.built = n0;
    s.v = calculate_view(in.world_position, view.clip_from_view[3].w == 1.0);
    s.color = vec3(1.0);
    s.metal = 0.0;
    s.rough = clamp(made.r, 0.08, 1.0);
    s.shine = 0.0;
    s.dot = in.position.xy;
    s.shaded = true;
    // How much light arrives, then what the surface itself throws back in one spot.
    let arrives = 1.7 * lit(s);
    s.color = paint;
    s.metal = made.g;
    s.shine = 0.045;
    s.color = mix(vec3(0.0), paint, made.g);
    let gleam = lit(s) * mix(1.0, corner, 0.7);

    let light = grey(arrives);
    let open = smoothstep(0.34, 0.95, light);
    let to_sun = lights.directional_lights[0].direction_to_light.xyz;
    let sight = normalize(in.world_position.xyz - view.world_position);
    let level = normalize(vec3(to_sun.x, 0.25, to_sun.z));
    let towards = max(dot(sight, level), 0.0);
    let gold = given.sun.rgb * vec3(1.0, 0.80, 0.48);
    let cool = given.shade.rgb / max(grey(given.shade.rgb), 0.05);

    // The sky from above, the warm ground from below, and nothing at all from deep corners.
    let up = n.y * 0.5 + 0.5;
    let sky = mix(vec3(0.26, 0.17, 0.11), cool * vec3(0.33, 0.36, 0.42), up);
    let warm = mix(vec3(1.0), vec3(1.10, 1.05, 0.79), open);
    var color = paint * (arrives * warm * mix(0.55, 1.0, corner) + sky * corner * corner);
    // Shade is multiplied with the place's own cold tone, as on everything around.
    color = mix(color * mix(given.shade.rgb, vec3(1.0), 0.30), color, open);
    color += gleam * 0.55;
    // In the shade colours lie closer together, in the sun they come alive.
    color = max(mix(vec3(grey(color)), color, mix(0.95, 1.22, open)), vec3(0.0));

    // A bright edge towards the sun, laid down in strokes instead of as one line.
    let edge = 1.0 - max(dot(n, -sight), 0.0);
    let bristle = textureSample(dabs, relief_sampler, in.uv * vec2(7.0, 11.0)).g;
    let rim = smoothstep(0.52, 0.88, edge + 0.22 * (bristle - 0.5)) * smoothstep(-0.1, 0.5, dot(n, level)) * corner;
    color += gold * (1.1 * color + 0.07) * rim * given.sun.w * (0.35 + 0.65 * open);
    // Coals and hot iron shine by themselves, brighter than any paper.
    color = mix(color, paint * paint * 5.0, made.b);

    let away = distance(view.world_position, in.world_position.xyz);
    let air = (0.58 * smoothstep(12.0, 95.0, away) + 0.10 * towards * smoothstep(4.0, 30.0, away)) * given.sun.w * (1.0 - given.more.x);
    color = mix(color, mix(cool * 0.40, gold * 0.80, towards * towards * 0.85), air);
    color = mix(color, vec3(0.80, 0.90, 1.0) * (0.10 + 0.95 * grey(color)), 0.88 * given.more.y);

    var pbr = pbr_input_new();
    pbr.material.flags = pbr_bindings::material.flags;
    pbr.frag_coord = in.position;
    pbr.world_position = in.world_position;
    out.color = main_pass_post_lighting_processing(pbr, vec4(color, 1.0));
    out.color.a = 1.0 - 0.05 * smoothstep(0.0, 22.0, away - given.shade.w);
    return out;
}
