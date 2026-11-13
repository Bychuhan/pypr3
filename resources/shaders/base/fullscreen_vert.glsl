#version 330 core

in vec2 in_pos;

out vec2 v_uv;

void main() {
    gl_Position = vec4(in_pos, 0., 1.);

    v_uv = (in_pos + 1.) / 2.;
}
