#version 330 core

in vec2 v_uv;
out vec4 fragColor;

uniform sampler2D u_blockTex;
uniform sampler2D u_subtractTex;

void main() {
    vec4 block = texture(u_blockTex, v_uv);
    vec4 subtract = texture(u_subtractTex, v_uv);

    fragColor = vec4(
        abs(block.r - subtract.r),
        abs(block.g - subtract.g),
        block.b,
        1.
    );
}
