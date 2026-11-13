#version 330

in vec2 v_uv;
out vec4 fragColor;

uniform sampler2D u_sceneTex;
uniform sampler2D u_composeTex;
uniform sampler2D u_displaceTex;
uniform sampler2D u_sparkTex;

uniform vec3 u_fillColor;
uniform float u_fillOpacity;
uniform vec3 u_sparkTint;
uniform float u_sparkOpacity;
uniform vec2 u_sparkScale;
uniform float u_sparkDisplaceStrength;
uniform vec2 u_sparkDisplaceScale;
uniform float u_sparkDisplaceSpeed;
uniform vec2 u_sparkDisplaceDir;

uniform float u_time;

void main() {
    // Spark Displace
    vec2 baseUv = v_uv * u_sparkDisplaceScale;
    float scroll = u_time / 20 * u_sparkDisplaceSpeed;

    vec2 dir = normalize(u_sparkDisplaceDir.xy);
    vec2 perp = vec2(-dir.y, dir.x);

    vec2 query1 = baseUv + dir * scroll;
    vec2 query2 = baseUv + perp * scroll;

    float displace1 = texture(u_displaceTex, query1).r - 0.5;
    float displace2 = texture(u_displaceTex, query2).r - 0.5;

    vec2 offset = dir * displace1 + perp * displace2;
    float avg = (displace1 + displace2) * 0.5 + 0.5;

    // Spark
    float sparkAlpha = texture(u_sparkTex, v_uv * u_sparkScale + offset * u_sparkDisplaceStrength).r;

    // Blend
    float disabledAlpha = texture(u_composeTex, v_uv).g;
    vec3 fillColor = u_fillColor * u_fillOpacity + u_sparkTint * u_sparkOpacity * avg * sparkAlpha;
    vec3 sceneColor = texture(u_sceneTex, v_uv).rgb;

    fragColor = vec4(sceneColor + fillColor * disabledAlpha, 1.);
}
