#!/usr/bin/env python3
"""Render the buttons' textures in media/ui/look/SCHEME, one set per colour scheme (colors/*.xml):
the raised plate of a button without the focus, the luminous fill of the focused one, and the
fill's fade in and out. Kodi's colordiffuse only multiplies, so a white texture could carry no
edge lighter than the scheme's focus colour: these carry their colours themselves.

python tools/make_button_textures.py    (needs numpy)

The fades are animated PNGs: Kodi starts one over whenever its texture comes up, which a button's
two textures do with every change of its focus. It draws at most one frame per picture, so the
frames are 33 ms long: at 24 Hz a fade takes a quarter longer, with shorter ones it took 2.5 times.
"""
import struct
import xml.etree.ElementTree as ET
import zlib

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from make_textures import GLOW_PAD, SCALE, UI, cut, cut_points, padded

COLORS = UI.parents[1] / 'colors'
OUT = UI / 'look'
FRAME = 33  # ms
WHITE = np.array([255.0, 255, 255])
# (width, height, corner, which corners) without the margin of the glow
BUTTON = (160, 54, 10, ('tr',))
TILE = (200, 170, 14, ('tr', 'bl'))


def scheme_colors(path):
    colors = {c.get('name'): c.text for c in ET.parse(path).getroot().iter('color')}
    return {name: np.array([int(value[i:i + 2], 16) for i in (2, 4, 6)], float) for name, value in colors.items()}


def mix(a, b, part):
    return a + (b - a) * part


def shape(width, height, corner, corners):
    """The masks of the fill, its 2 px edge line and its halo, and the pixels' coordinates."""
    fill = padded(cut(width, corner, corners=corners, height=height), GLOW_PAD).getchannel('A')
    big = Image.new('L', (width * SCALE, height * SCALE), 0)
    ImageDraw.Draw(big).polygon(cut_points(width * SCALE, height * SCALE, corner * SCALE, corners),
                                outline=255, width=2 * SCALE)
    line = Image.new('L', fill.size, 0)
    line.paste(big.resize((width, height), Image.LANCZOS), (GLOW_PAD, GLOW_PAD))
    halo = fill.filter(ImageFilter.MaxFilter(5)).filter(ImageFilter.GaussianBlur(4))
    y, x = np.mgrid[0:fill.height, 0:fill.width]
    return [np.asarray(m, float) / 255 for m in (fill, line, halo)] + [x, y]


def light(color, geometry):
    """The focused fill: brightest in the middle, darker to the rim, a light edge line, a halo."""
    width, height = geometry[:2]
    fill, line, halo, x, y = shape(*geometry)
    d = np.sqrt((((x - fill.shape[1] / 2) / (width / 2)) ** 2 * .75) + (((y - fill.shape[0] / 2) / (height / 2)) ** 2 * .45))
    core = np.clip(1 - d, 0, 1)[..., None]
    body = color * (.78 + .22 * np.clip(core * 1.8, 0, 1))
    body = mix(body, WHITE, .22 * core)
    rgb = mix(body, mix(color, WHITE, .62), line[..., None])
    rgb = np.where(fill[..., None] > .02, rgb, color)
    return rgb, fill, line * fill, np.clip(halo * .85 - fill, 0, 1)


def plate(surface, color, geometry):
    """The same shape without light: the scheme's surface_alt, flat, with a fine even edge."""
    fill, line = shape(*geometry)[:2]
    return mix(surface, mix(surface, color, .16), line[..., None]), fill * .96


def ease(t):
    return 1 - (1 - min(max(t, 0), 1)) ** 2


# (strength of the fill, of its edge line and halo) per frame. The label changes its colour with
# the focus at once, so the fill does most of its change at once too: dark text never stands on
# a dim fill, nor light text on a bright one. The line and the halo carry the fade.
FADE_IN = [(.8 + .2 * ease(i * FRAME / 130), ease((i + 1) * FRAME / 230)) for i in range(6)] + [(1, 1)]
FADE_OUT = [(.25 * (1 - ease(i * FRAME / 170)), .9 * (1 - i * FRAME / 200) ** 1.5) for i in range(6)] + [(0, 0)]


def render(lit, base, fill, glow, halo=None):
    """One picture: the light at the given strengths over the plate, or over nothing. The halo is
    as strong as the edge line unless it is given."""
    rgb, shape_alpha, line, halo_alpha = lit
    under, under_alpha = base if base else (rgb, np.zeros_like(shape_alpha))
    a = shape_alpha * fill + line * max(glow - fill, 0) + halo_alpha * (glow if halo is None else halo)
    out = a + under_alpha * (1 - a)
    mixed = (rgb * a[..., None] + under * (under_alpha * (1 - a))[..., None]) / np.maximum(out, 1e-4)[..., None]
    pixels = np.dstack([np.clip(mixed, 0, 255), np.clip(out, 0, 1) * 255]).round().astype('uint8')
    pixels[pixels[..., 3] == 0] = 0
    return pixels


def save_animation(frames, path):
    """An APNG of whole frames. Kodi loops a loose file for ever, whatever the file says, so the
    last frame stands for hours."""
    height, width = frames[0].shape[:2]

    def chunk(kind, data):
        return struct.pack('>I', len(data)) + kind + data + struct.pack('>I', zlib.crc32(kind + data))
    out = [b'\x89PNG\r\n\x1a\n', chunk(b'IHDR', struct.pack('>IIBBBBB', width, height, 8, 6, 0, 0, 0)),
           chunk(b'acTL', struct.pack('>II', len(frames), 1))]
    sequence = 0
    for n, frame in enumerate(frames):
        delay = (20000, 1) if n == len(frames) - 1 else (FRAME, 1000)
        out.append(chunk(b'fcTL', struct.pack('>IIIIIHHBB', sequence, width, height, 0, 0, *delay, 0, 0)))
        sequence += 1
        # each row as its difference to the one above: about half the size of the plain rows
        above = np.vstack([np.zeros((1, width, 4), 'uint8'), frame[:-1]])
        data = zlib.compress(b''.join(b'\2' + row.tobytes() for row in frame - above), 9)
        if n == 0:
            out.append(chunk(b'IDAT', data))
        else:
            out.append(chunk(b'fdAT', struct.pack('>I', sequence) + data))
            sequence += 1
    path.write_bytes(b''.join(out + [chunk(b'IEND', b'')]))


def main():
    for path in sorted(COLORS.glob('*.xml')):
        colors = scheme_colors(path)
        out = OUT / path.stem
        out.mkdir(parents=True, exist_ok=True)
        for name, geometry in (('button', BUTTON), ('tile', TILE)):
            base = plate(colors['surface_alt'], colors['focus'], geometry)
            lit = light(colors['focus'], geometry)
            save_animation([render(lit, base, *step) for step in FADE_IN], out / '{}_in.apng'.format(name))
            save_animation([render(lit, base, *step) for step in FADE_OUT], out / '{}_out.apng'.format(name))
            still = Image.fromarray(render(lit, base, 0, 0), 'RGBA')
            if name == 'tile':  # an image of its own under the focused one, without the margin
                still = still.crop((GLOW_PAD, GLOW_PAD, still.width - GLOW_PAD, still.height - GLOW_PAD))
            still.save(out / {'button': 'button_plate.png', 'tile': 'tile_frame.png'}[name], optimize=True)
        rgb, alpha = plate(colors['surface_alt'], colors['focus'], BUTTON)
        tag = Image.fromarray(np.dstack([rgb, alpha * 255]).round().astype('uint8'), 'RGBA')
        tag.crop((GLOW_PAD, GLOW_PAD, tag.width - GLOW_PAD, tag.height - GLOW_PAD)).save(out / 'tag_plate.png', optimize=True)
        # what glows on after the focus on a tile, over its plate
        Image.fromarray(render(light(colors['focus'], TILE), None, .25, 1), 'RGBA').save(out / 'tile_glow.png', optimize=True)
        base, lit = None, light(colors['focus'], BUTTON)
        save_animation([render(lit, base, *step) for step in FADE_OUT], out / 'row_out.apng')
        save_animation([render(lit, base, *step) for step in FADE_IN], out / 'row_in.apng')
        Image.fromarray(render(lit, base, 1, 1), 'RGBA').save(out / 'row_fill.png', optimize=True)
        # the spotlight's pills on Home, layers Kodi fades itself: the fill without its halo, and what
        # glows on after it
        Image.fromarray(render(lit, base, 1, 1, 0), 'RGBA').save(out / 'pill_fill.png', optimize=True)
        Image.fromarray(render(lit, base, .25, 1), 'RGBA').save(out / 'pill_glow.png', optimize=True)
        # the record button while it records
        base, lit = plate(colors['surface_alt'], colors['focus'], BUTTON), light(colors['accent2'], BUTTON)
        save_animation([render(lit, base, *step) for step in FADE_IN], out / 'record_in.apng')


if __name__ == '__main__':
    main()
