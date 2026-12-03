#version 330 core

in vec2 v_texCoord;

out vec4 fragColor;

uniform sampler2DArray u_textureArray;
uniform vec4 u_color;
uniform float u_layer;

void main() {
    fragColor = texture(u_textureArray, vec3(v_texCoord, u_layer)) * u_color;
}
