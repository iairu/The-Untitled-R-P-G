// The last step of the picture: lays three layers over it, each with one channel
// blurred (up and down, left and right, and up and down again), then sends every
// pixel through the red, green and blue curves.
import bevy_core_pipeline::fullscreen_vertex_shader::FullscreenVertexOutput;

struct Filter {
    table: array<vec4<f32>, 64>,
    // Each layer: which channel (0 red, 1 green, 2 blue), how far it is blurred,
    // how much of the layer shows, and its saturation.
    layers: array<vec4<f32>, 3>,
    // Dark, middle and light colour of each layer's gradient map, and in the
    // first of each three how strong the map is.
    map: array<vec4<f32>, 9>,
    // Two who talk: where their feet and heads are. Then how soft the rest is, and how wide they are.
    people: array<vec4<f32>, 2>,
    soft: vec4<f32>,
    // Where the sun stands in the picture, how strong its shafts are, and how wide the picture is.
    sun: vec4<f32>,
    // The gradient map over everything: four colours, and the brightness each stands for.
    pin: array<vec4<f32>, 4>,
    pinned: vec4<f32>,
}

@group(0) @binding(0) var picture: texture_2d<f32>;
@group(0) @binding(1) var picture_sampler: sampler;
@group(0) @binding(2) var<uniform> filter_with: Filter;

// Curves are drawn over the brightness people see, not over the light behind it.
fn to_seen(c: vec3<f32>) -> vec3<f32> {
    return select(1.055 * pow(c, vec3(1.0 / 2.4)) - 0.055, c * 12.92, c <= vec3(0.0031308));
}

fn to_light(c: vec3<f32>) -> vec3<f32> {
    return select(pow((c + 0.055) / 1.055, vec3(2.4)), c / 12.92, c <= vec3(0.04045));
}

fn look_up(at: vec2<i32>, channel: i32) -> f32 {
    let last = vec2<i32>(textureDimensions(picture)) - 1;
    return textureLoad(picture, clamp(at, vec2(0), last), 0)[channel];
}

// The same between the pixels: one look takes in up to four of them.
fn look_between(at: vec2<f32>, channel: i32) -> f32 {
    return textureSampleLevel(picture, picture_sampler, at / vec2<f32>(textureDimensions(picture)), 0.0)[channel];
}

// One channel, blurred up and down by `far.x` pixels and left and right by `far.y`.
fn blurred(at: vec2<i32>, channel: i32, far: vec2<f32>) -> f32 {
    let wide = max(far.x, far.y);
    if min(far.x, far.y) <= 0.5 && wide > 4.0 {
        // One direction only: each look lies between two pixels and stands for both. A bell
        // curve taken in steps of a third of its width is as smooth as the whole of it.
        let way = select(vec2(0.0, 1.0), vec2(1.0, 0.0), far.y > far.x);
        let middle = vec2<f32>(at) + 0.5;
        let half = i32(clamp(ceil(wide / 3.0), 3.0, 7.0));
        let apart = wide / f32(half);
        var all = look_between(middle, channel);
        var whole = 1.0;
        for (var i = 1; i <= half; i++) {
            let off = way * (f32(i) * apart + select(0.0, 0.5, i % 2 == 1));
            let share = length(off) / wide * 2.0;
            let w = exp(-0.5 * share * share);
            all += (look_between(middle + off, channel) + look_between(middle - off, channel)) * w;
            whole += 2.0 * w;
        }
        return all / whole;
    }
    // Wide blurs skip pixels instead of taking longer.
    let most = select(12.0, 5.0, min(far.x, far.y) > 0.5);
    let steps = vec2<i32>(ceil(min(far, vec2(most))));
    let stride = max(vec2(1.0), far / most);
    var sum = 0.0;
    var weight = 0.0;
    for (var y = -steps.x; y <= steps.x; y++) {
        for (var x = -steps.y; x <= steps.y; x++) {
            let off = vec2<f32>(vec2(y, x)) * stride;
            let share = off / max(far, vec2(0.001)) * 2.0;
            let w = exp(-0.5 * dot(share, share));
            sum += look_up(at + vec2<i32>(round(off.yx)), channel) * w;
            weight += w;
        }
    }
    return sum / weight;
}

// How far layer `n` blurs up and down, and left and right, on this screen.
fn reach(n: i32) -> vec2<f32> {
    let size = vec2<f32>(textureDimensions(picture));
    let far = filter_with.layers[n].y * min(size.x, size.y) / 1080.0;
    return select(vec2(far, 0.0), vec2(0.0, far), n == 1);
}

fn channel_of(n: i32) -> i32 {
    return i32(round(filter_with.layers[n].x));
}

// A channel as the layers under layer `n` leave it, blurred by `more` on top. Two
// blurs after each other are one wider blur, so nothing has to be drawn in between.
fn beneath(at: vec2<i32>, channel: i32, n: i32, more: vec2<f32>) -> f32 {
    var sum = 0.0;
    var whole = 0.0;
    for (var on = 0; on < (1 << u32(n)); on++) {
        var share = 1.0;
        var far = more * more;
        for (var k = 0; k < n; k++) {
            let used = (on & (1 << u32(k))) != 0;
            let shows = select(0.0, filter_with.layers[k].z, channel_of(k) == channel);
            share *= select(1.0 - shows, shows, used);
            if used {
                far += reach(k) * reach(k);
            }
        }
        // What hardly shows is left out, to stay quick on phones.
        if share > 0.06 {
            sum += share * blurred(at, channel, sqrt(far));
            whole += share;
        }
    }
    return sum / whole;
}

// Lays layer `n` over the picture `under`: one channel blurred, then the layer's
// own saturation, then its gradient map.
fn layer(under: vec3<f32>, channel: i32, value: f32, n: i32) -> vec3<f32> {
    var over = under;
    over[channel] = value;
    let saturation = filter_with.layers[n].w;
    let strength = filter_with.map[n * 3].w;
    if saturation != 1.0 || strength > 0.0 {
        let seen = to_seen(clamp(over, vec3(0.0), vec3(1.0)));
        let grey = dot(seen, vec3(0.2126, 0.7152, 0.0722));
        let dark = filter_with.map[n * 3].rgb;
        let middle = filter_with.map[n * 3 + 1].rgb;
        let bright = filter_with.map[n * 3 + 2].rgb;
        let mapped = select(mix(dark, middle, grey * 2.0), mix(middle, bright, grey * 2.0 - 1.0), grey > 0.5);
        let rich = clamp(mix(vec3(grey), seen, saturation), vec3(0.0), vec3(1.0));
        over = to_light(mix(rich, mapped, strength));
    }
    return mix(under, over, filter_with.layers[n].z);
}

// The sides of a conversation: twelve looks around each pixel, in two rings. Everything from
// the one who talks to the other stays sharp, all the way up and down.
fn background(uv: vec2<f32>, sharp: vec3<f32>) -> vec3<f32> {
    let size = vec2<f32>(textureDimensions(picture));
    let shape = vec2(size.x / size.y, 1.0);
    let a = filter_with.people[0].xz;
    let b = filter_with.people[1].xz;
    let left = min(min(a.x, a.y), min(b.x, b.y));
    let right = max(max(a.x, a.y), max(b.x, b.y));
    let aside = max(max(left - uv.x, uv.x - right), 0.0) * shape.x;
    let wide = filter_with.soft.y;
    let much = filter_with.soft.x * smoothstep(wide, wide * 2.4, aside);
    if much < 0.02 { return sharp; }
    var sum = sharp;
    for (var i = 0; i < 12; i++) {
        let a = f32(i) * 2.0944 + select(0.0, 0.5236, i > 5);
        let far = select(0.011, 0.0055, i > 5) * much;
        sum += textureSampleLevel(picture, picture_sampler, uv + vec2(cos(a * 0.5), sin(a * 0.5)) * far / shape, 0.0).rgb;
    }
    return mix(sharp, sum / 13.0, min(much * 2.0, 1.0));
}

// The distance, a little softer the further away it is. The ground and everything on it
// leave how far they are in the alpha, just below 1; the softened edges of near things lie
// below that.
fn distant(uv: vec2<f32>, sharp: vec4<f32>) -> vec3<f32> {
    let much = (1.0 - sharp.a) / 0.05;
    if much < 0.08 || much > 1.1 { return sharp.rgb; }
    let size = vec2<f32>(textureDimensions(picture));
    let far = vec2(0.0026 * size.y / size.x, 0.0026) * much;
    var sum = sharp.rgb;
    var whole = 1.0;
    for (var i = 0; i < 8; i++) {
        let a = f32(i) * 0.7854 + 0.4;
        let look = textureSampleLevel(picture, picture_sampler, uv + vec2(cos(a), sin(a)) * far * select(1.0, 0.55, i % 2 == 1), 0.0);
        // Whatever stands in front stays out of it, or it would get a halo.
        let share = select(0.15, 1.0, look.a < 0.997 && look.a > 0.94);
        sum += look.rgb * share;
        whole += share;
    }
    return sum / whole;
}

// Shafts of sunlight: bright sky, drawn out away from the sun for as far as nothing is in
// its way. Ten looks, and only while the sun is ahead.
fn shafts(uv: vec2<f32>, at: vec2<f32>) -> vec3<f32> {
    let to = filter_with.sun.xy - uv;
    let far = length(to * vec2(filter_with.sun.w, 1.0));
    let fade = filter_with.sun.z * (1.0 - smoothstep(0.1, 1.25, far));
    if fade < 0.01 { return vec3(0.0); }
    // Every dot begins a little elsewhere, so no steps show.
    let grain = fract(52.9829 * fract(dot(floor(at), vec2(0.06711, 0.00584))));
    var sum = 0.0;
    for (var i = 0; i < 10; i++) {
        let p = uv + to * (f32(i) + grain) * 0.085;
        let c = textureSampleLevel(picture, picture_sampler, clamp(p, vec2(0.001), vec2(0.999)), 0.0).rgb;
        sum += smoothstep(0.34, 0.72, dot(c, vec3(0.3, 0.45, 0.25))) * (1.0 - f32(i) * 0.06);
    }
    return vec3(1.0, 0.76, 0.42) * sum * 0.1 * fade;
}

// Bright parts are drawn in before the curves, which lift them again. All three channels keep
// their shares, so nothing turns paler, and everything below the middle stays as it is.
fn calmed(c: vec3<f32>) -> vec3<f32> {
    let bright = mix(dot(c, vec3(0.2126, 0.7152, 0.0722)), max(c.r, max(c.g, c.b)), 0.5);
    let over = max(bright - 0.5, 0.0);
    return c * (bright - over + 0.42 * (1.0 - exp(-over / 0.42))) / max(bright, 0.001);
}

// The gradient map over the finished picture, in pin light: where it is dark it only darkens,
// where it is bright it only brightens, and what lies between stays.
fn pinned(c: vec3<f32>) -> vec3<f32> {
    let bright = dot(c, vec3(0.3, 0.59, 0.11));
    var over = filter_with.pin[0].rgb;
    for (var i = 1; i < 4; i++) {
        let least = filter_with.pin[i - 1].a;
        let share = clamp((bright - least) / max(filter_with.pin[i].a - least, 0.001), 0.0, 1.0);
        over = mix(over, filter_with.pin[i].rgb, share);
    }
    let pin = select(max(c, over * 2.0 - 1.0), min(c, over * 2.0), over < vec3(0.5));
    return mix(c, pin, filter_with.pinned.x);
}

@fragment
fn fragment(in: FullscreenVertexOutput) -> @location(0) vec4<f32> {
    var light = textureSample(picture, picture_sampler, in.uv);
    // Whoever talks sees the distance as clearly as what is near.
    light = vec4(mix(distant(in.uv, light), light.rgb, filter_with.soft.x), 1.0);
    if filter_with.sun.z > 0.0 {
        // As paint does: light on light never burns out.
        light = vec4(1.0 - (1.0 - min(light.rgb, vec3(1.0))) * (1.0 - shafts(in.uv, in.position.xy)), 1.0);
    }
    let at_pixel = vec2<i32>(in.position.xy);
    if filter_with.soft.x > 0.0 { light = vec4(background(in.uv, light.rgb), light.a); }
    // Each channel as the blurs alone leave it.
    var soft = light.rgb;
    for (var n = 0; n < 3; n++) {
        if filter_with.layers[n].z > 0.0 {
            // Only the layer's own channel is blurred, so the change is added.
            let c = channel_of(n);
            let change = beneath(at_pixel, c, n, reach(n)) - soft[c];
            soft[c] += change * filter_with.layers[n].z;
            light = vec4(layer(light.rgb, c, max(light[c] + change, 0.0), n), light.a);
        }
    }
    let at = calmed(to_seen(clamp(light.rgb, vec3(0.0), vec3(1.0)))) * 63.0;
    let low = vec3<u32>(min(at, vec3(62.0)));
    let below = vec3(filter_with.table[low.r].r, filter_with.table[low.g].g, filter_with.table[low.b].b);
    let above = vec3(filter_with.table[low.r + 1u].r, filter_with.table[low.g + 1u].g, filter_with.table[low.b + 1u].b);
    return vec4(to_light(pinned(mix(below, above, at - vec3<f32>(low)))), 1.0);
}
