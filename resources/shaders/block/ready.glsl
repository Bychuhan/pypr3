#version 330

in vec2 v_uv;
out vec4 fragColor;

uniform sampler2D u_sceneTex;
uniform sampler2D u_composeTex;

uniform vec3 u_shineColor;
uniform float u_shineBright;
uniform float u_shineSpeed;

uniform float u_time;

void main() {
    vec3 compose = texture(u_composeTex, v_uv).rgb;
    float readyAlpha = compose.g * compose.b;

    float breathe = (sin(u_time * u_shineSpeed) * 0.5 + 1.) * u_shineBright;
    vec3 fillColor = u_shineColor * breathe;

    vec3 sceneColor = texture(u_sceneTex, v_uv).rgb;

    fragColor = vec4(sceneColor + fillColor * readyAlpha, 1.);
}
