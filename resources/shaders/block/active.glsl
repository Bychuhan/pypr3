#version 330

in vec2 v_uv;
out vec4 fragColor;

uniform sampler2D u_sceneTex;
uniform sampler2D u_composeTex;
uniform sampler2D u_ringTex;
uniform sampler2D u_displaceTex;
uniform sampler2D u_sparkTex;

uniform vec3 u_fillColor;
uniform float u_fillOpacity;
uniform float u_fillStrength;
uniform vec3 u_edgeColor;
uniform float u_edgeOpacity;
uniform vec3 u_sparkTint;
uniform float u_sparkOpacity;
uniform vec2 u_sparkScale;
uniform float u_sparkDisplaceStrength;
uniform float u_sceneDisplaceStrength;
uniform vec2 u_displaceScale;
uniform float u_displaceSpeed;
uniform vec2 u_displaceDir;
uniform float u_displaceBlendAlpha;
uniform float u_pixelSize;
uniform float u_hueShift;

uniform vec2 u_screenSize;
uniform float u_time;

vec2 snap(vec2 uv) {
    float pixelSize = max(u_pixelSize, 1.0);
    return (floor(uv * u_screenSize / pixelSize) * pixelSize + pixelSize * 0.5) / u_screenSize;
}

vec3 rgb2hsv(vec3 rgb) {
    vec4 phaseConstants = vec4(0., -1. / 3., -1., 2. / 3.);

    vec4 selectedGB = mix(
        vec4(rgb.bg, phaseConstants.ba),
        vec4(rgb.gb, phaseConstants.rg),
        step(rgb.b, rgb.g)
    );

    vec4 sortedRGB = mix(
        vec4(selectedGB.rga, rgb.r),
        vec4(rgb.r, selectedGB.gbr),
        step(selectedGB.r, rgb.r)
    );

    float chroma = sortedRGB.x - min(sortedRGB.a, sortedRGB.g);

    return vec3(
        abs(sortedRGB.b + (sortedRGB.a - sortedRGB.g) / (6. * chroma + 1e-10)),
        chroma / (sortedRGB.r + 1e-10),
        sortedRGB.r
    );
}

vec3 hsv2rgb(vec3 hsv) {
    vec4 huePhases = vec4(1., 2. / 3., 1. / 3., 3.);

    vec3 hueChannels = abs(fract(hsv.rrr + huePhases.rgb) * 6. - huePhases.aaa);

    return hsv.b * mix(huePhases.rrr, clamp(hueChannels - huePhases.rrr, 0., 1.), hsv.g);
}

vec3 overlay(vec3 base, vec3 source) {
    return mix(
        2.0 * base * source,
        1.0 - 2.0 * (1.0 - base) * (1.0 - source),
        step(vec3(0.5), base));
}

void main() {
    // Displace
    vec2 baseUv = v_uv * u_displaceScale;
    float scroll = u_time / 20 * u_displaceSpeed;

    vec2 dir = normalize(u_displaceDir.xy);
    vec2 perp = vec2(-dir.y, dir.x);

    vec2 query1 = baseUv + dir * scroll;
    vec2 query2 = baseUv + perp * scroll;

    query1 = snap(query1);
    query2 = snap(query2);

    float displace1 = texture(u_displaceTex, query1).r - 0.5;
    float displace2 = texture(u_displaceTex, query2).r - 0.5;

    vec2 offset = dir * displace1 + perp * displace2;
    float avg = (displace1 + displace2) * 0.5 + 0.5;

    // Scene
    vec3 displacedSceneColor = texture(u_sceneTex, snap(v_uv) + offset * u_sceneDisplaceStrength).rgb;

    // Spark
    float sparkAlpha = texture(u_sparkTex, v_uv * u_sparkScale + offset * u_sparkDisplaceStrength).r;
    vec3 sparkColor = sparkAlpha * u_sparkTint * u_sparkOpacity * avg;

    // Hue Shift
    vec3 hsv = rgb2hsv(displacedSceneColor) + sparkColor * u_hueShift;

    // Ring
    float edgeAlpha = texture(u_ringTex, v_uv).r;

    // Blend
    float activeAlpha = texture(u_composeTex, v_uv).r;
    vec3 fillColor = mix(
        u_fillColor - avg * u_displaceBlendAlpha,
        overlay(hsv2rgb(hsv), sparkColor),
        u_fillStrength
    );

    vec3 finalColor = activeAlpha * fillColor + edgeAlpha * u_edgeColor;
    float finalAlpha = activeAlpha * u_fillOpacity + edgeAlpha * u_edgeOpacity;

    vec3 sceneColor = texture(u_sceneTex, v_uv).rgb;
    fragColor = vec4(mix(sceneColor, finalColor / max(finalAlpha, 1e-4), finalAlpha), 1.);
}
