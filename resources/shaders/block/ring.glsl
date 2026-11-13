#version 330 core

in vec2 v_uv;
out float fragColor;

uniform sampler2D u_composeTex;

uniform vec2 u_screenSize;

const float THRESH = 0.5;

float sampleR(vec2 uv) {
    return texture(u_composeTex, uv).r;
}

void main() {
    float blockColor = sampleR(v_uv);

    vec2 texel = 1. / u_screenSize;

    float edgeAlpha = 0.;
    if (blockColor <= THRESH) {
        float maxColor = blockColor;
        maxColor = max(maxColor, sampleR(v_uv + vec2(texel.x, 0)));
        maxColor = max(maxColor, sampleR(v_uv + vec2(-texel.x, 0)));
        maxColor = max(maxColor, sampleR(v_uv + vec2(0, texel.y)));
        maxColor = max(maxColor, sampleR(v_uv + vec2(0, -texel.y)));
        maxColor = max(maxColor, sampleR(v_uv + vec2(texel.x, texel.y)));
        maxColor = max(maxColor, sampleR(v_uv + vec2(texel.x, -texel.y)));
        maxColor = max(maxColor, sampleR(v_uv + vec2(-texel.x, texel.y)));
        maxColor = max(maxColor, sampleR(v_uv + vec2(-texel.x, -texel.y)));

        edgeAlpha = clamp(maxColor - blockColor, 0., 1.);
    }

    fragColor = edgeAlpha;
}
