#version 330 core

in vec2 v_uv;
out vec4 fragColor;

uniform sampler2D u_blockTex;
uniform sampler2D u_subtractTex;

uniform bool u_RPENSubtract;

void main() {
    vec4 block = texture(u_blockTex, v_uv);
    vec4 subtract = texture(u_subtractTex, v_uv);

    if (u_RPENSubtract) {
        vec3 subColor = subtract.rgb;
        vec3 invertMask = step(vec3(0.5), subColor) * (1. - step(vec3(1.5), subColor));
        vec3 result = mix(block.rgb, 1. - block.rgb, invertMask);
        fragColor = vec4(result, 1.);
    } else{
        fragColor = vec4(
            abs(block.r - subtract.r),
            abs(block.g - subtract.g),
            block.b,
            1.
        );
    }
}
