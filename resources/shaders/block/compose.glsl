#version 330 core

in vec2 v_uv;
out vec4 fragColor;

uniform sampler2D u_blockTex;
uniform sampler2D u_displaceTex;

uniform float u_displaceStrength;
uniform float u_displaceSpeed;
uniform vec2 u_displaceScale;
uniform vec2 u_displaceDir;

uniform float u_time;

void main() {
    // Displace
    vec2 baseUv = v_uv * u_displaceScale;
    float scroll = u_time / 20 * u_displaceSpeed;

    vec2 dir = normalize(u_displaceDir.xy);
    vec2 perp = vec2(-dir.y, dir.x);

    vec2 query1 = baseUv + dir * scroll;
    vec2 query2 = baseUv + perp * scroll * 0.83;

    float displace1 = texture(u_displaceTex, query1).r - 0.5;
    float displace2 = texture(u_displaceTex, query2).r - 0.5;

    vec2 offset = dir * displace1 + perp * displace2;

    // Compose
    vec2 uvActive = v_uv + offset * u_displaceStrength;

    vec4 blockActive = texture(u_blockTex, uvActive);
    vec4 blockDisabled = texture(u_blockTex, v_uv);

    fragColor = vec4(
        blockActive.r,
        blockDisabled.g,
        blockDisabled.b,
        1.
    );
}
