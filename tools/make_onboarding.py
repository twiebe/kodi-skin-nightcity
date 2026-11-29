#!/usr/bin/env python3
"""Write 1080i/Includes_Onboarding.xml: the drawings of the tour (Custom_1120_Onboarding.xml), one
per page, drawn as the tour's draft draws them, in the draft's coordinates (a 330 x 560 box right
of the page's text; the remote 270 wide in its middle).

python tools/make_onboarding.py
"""
import pathlib

OUT = pathlib.Path(__file__).resolve().parents[1] / '1080i' / 'Includes_Onboarding.xml'
PAGE = 'Integer.IsEqual(Container(1121).CurrentItem,{})'
KEEP = '<aspectratio>keep</aspectratio>'
# a lit key breathes, its glow with it (the draft: 1.6 s a cycle)
PULSE_KEY = '<animation effect="fade" start="100" end="55" time="800" tween="sine" easing="inout" pulse="true" condition="true">Conditional</animation>'
# a held key's ring
PULSE_RING = '<animation effect="fade" start="100" end="30" time="600" tween="sine" easing="inout" pulse="true" condition="true">Conditional</animation>'


def esc(text):
    return text.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')


def tag(name, value):
    return '<{0}>{1}</{0}>'.format(name, value)


def control(kind, x, y, w, h, *inner, visible=None):
    lines = ['<control type="{}">'.format(kind), tag('left', x), tag('top', y), tag('width', w), tag('height', h)]
    lines += [i for i in inner if i]
    if visible:
        lines.append(tag('visible', esc(visible)))
    return lines + ['</control>']


def image(x, y, w, h, texture, color, border=None, extra=None, visible=None):
    b = ' border="{}"'.format(border) if border else ''
    return control('image', x, y, w, h, '<texture{} colordiffuse="{}">{}</texture>'.format(b, color, texture),
                   extra, visible=visible)


def rect(x, y, w, h, color, visible=None):
    return image(x, y, w, h, 'ui/white.png', color, visible=visible)


def frame(x, y, w, h, color='border_dim', line=2):
    """the outline of a plain rectangle"""
    return (rect(x, y, w, line, color) + rect(x, y + h - line, w, line, color)
            + rect(x, y, line, h, color) + rect(x + w - line, y, line, h, color))


def plate(x, y, w, h, fill, stroke=None, extra=None):
    """a plate with the skin's cut corners (top right, bottom left), filled, with an outline. The
    cursor's plate glows as everywhere in the skin (tests/static/test_glow.py): its fill and glow
    in one texture, 10 past the plate"""
    if fill == 'focus':
        return image(x - 10, y - 10, w + 20, h + 20, 'ui/cut_fill_glow.png', 'focus', 26, extra)
    out = image(x, y, w, h, 'ui/cut_fill.png', fill, 16, extra) if fill else []
    if stroke:
        out += image(x, y, w, h, 'ui/cut.png', stroke, 16, extra)
    return out


def text(x, y, w, label, color, font='font_tiny', align='left', h=30, kind='label'):
    """a line of text centred on y, as the draft's SVG text with dominant-baseline central"""
    left = {'left': x, 'center': x - w // 2, 'right': x - w}[align]
    return control(kind, left, y - h // 2, w, h, tag('font', font), tag('textcolor', color),
                   tag('align', align), tag('aligny', 'center' if kind == 'label' else 'top'),
                   tag('label', esc(label)))


def textbox(x, y, w, h, label, color, font='font_tiny'):
    return control('textbox', x, y, w, h, tag('font', font), tag('textcolor', color), tag('label', esc(label)))


def group(*parts, x=0, y=0, w=None, h=None, visible=None, extra=None):
    lines = ['<control type="group">']
    if x or y:
        lines += [tag('left', x), tag('top', y)]
    if w:
        lines += [tag('width', w), tag('height', h)]
    if visible:
        lines.append(tag('visible', esc(visible)))
    if extra:
        lines += extra if isinstance(extra, list) else [extra]
    for part in parts:
        lines += part
    return lines + ['</control>']


def up(label):
    return '[UPPERCASE]{}[/UPPERCASE]'.format(label)


def cap(label):
    return '[CAPITALIZE]{}[/CAPITALIZE]'.format(label)


def L(sid):
    return '$LOCALIZE[{}]'.format(sid)


# ---- the remote: pages 1 and 2 -------------------------------------------------------------
RC = [('up', 100, 110, 70, 68, '▲', 'font_caps_small'), ('left', 18, 192, 70, 76, '◀', 'font_caps_small'),
      ('ok', 96, 188, 78, 84, 'OK', 'font_caps_small'), ('right', 182, 192, 70, 76, '▶', 'font_caps_small'),
      ('down', 100, 282, 70, 68, '▼', 'font_caps_small'),
      ('back', 26, 392, 100, 54, up(L(31779)), 'font_tiny'), ('home', 144, 392, 100, 54, up(L(31477)), 'font_tiny'),
      ('play', 85, 492, 100, 50, '▶ ❙❙', 'font_tiny')]


def remote(lit, hold=()):
    out = [plate(0, 0, 270, 560, 'bg_alt', 'border_dim'), image(128, 39, 14, 14, 'ui/circle.png', 'accent2', extra=KEEP)]
    for key, x, y, w, h, label, font in RC:
        if key in lit:
            # the key the page is about: lit, breathing
            out.append(plate(x, y, w, h, 'focus', extra=PULSE_KEY))
            out.append(text(x + w // 2, y + h // 2, w, label, 'focus_text', font, 'center', h))
        else:
            out.append(plate(x, y, w, h, 'bg', 'border_dim'))
            out.append(text(x + w // 2, y + h // 2, w, label, 'text_mute', font, 'center', h))
    # a held key: a pink ring round it and HOLD under it, over the keys next to it
    for key, x, y, w, h, label, font in RC:
        if key in hold:
            out.append(image(x - 8, y - 8, w + 16, h + 16, 'ui/cut.png', 'accent2', 16, PULSE_RING))
            out.append(text(x + w // 2, y + h + 20, 120, up(L(31778)), 'accent2', 'font_tiny', 'center'))
    return group(*out, x=40)


# ---- page 3: a screen in small, its quiet hints at the four edges ----------------------------
def hints():
    def hint(x, y, label, turn=0):
        line = text(150, 15, 300, label, 'text_mute', 'font_tiny', 'center')
        extra = '<animation effect="rotate" end="{}" center="auto" time="0" condition="true">Conditional</animation>'.format(-turn) if turn else None
        return group(line, x=x - 150, y=y - 15, w=300, h=30, extra=extra)
    key = '[COLOR accent2]{}[/COLOR] '
    return [rect(0, 0, 330, 330, 'bg'), frame(0, 0, 330, 330),
            hint(165, 22, up(key.format('↑') + L(342))),
            hint(20, 165, up(key.format('↑') + cap(L(31131)) + ' 1'), -90),
            hint(310, 165, up(key.format('↑') + cap(L(31131)) + ' 3'), 90),
            hint(165, 308, up(key.format('↓') + L(31702) + '   ' + key.format('OK') + L(31010))),
            plate(44, 44, 72, 106, 'petrol', 'border_dim'),
            text(128, 60, 190, cap(L(31131)) + ' 2', 'text', 'font_tiny'),
            rect(128, 84, 120, 4, 'text_mute'), rect(128, 96, 80, 4, 'state_text'),
            plate(44, 176, 74, 52, 'focus'), plate(126, 176, 74, 52, 'petrol', 'border_dim'),
            plate(208, 176, 74, 52, 'petrol', 'border_dim'),
            rect(44, 246, 240, 4, 'state_fade'), rect(44, 258, 170, 4, 'state_faint')]


# ---- page 4: the bare video and its two keys, then the way to the settings ------------------
def play_and_settings():
    def row(y, key, label):
        return (plate(0, y, 52, 34, 'focus') + text(26, y + 17, 52, key, 'focus_text', 'font_tiny', 'center', 34)
                + text(66, y + 17, 264, label, 'text'))

    def chip(x, w, label, lit=False):
        look = plate(x, 356, w, 40, 'focus') if lit else plate(x, 356, w, 40, 'bg', 'border_dim')
        return look + text(x + w // 2, 376, w, label, 'focus_text' if lit else 'text_mute', 'font_tiny', 'center', 40)
    return [rect(0, 0, 330, 186, 'petrol'), frame(0, 0, 330, 186),
            rect(148, 66, 10, 34, 'text'), rect(170, 66, 10, 34, 'text'),
            rect(14, 147, 302, 3, 'text_mute'), rect(14, 147, 126, 3, 'focus'),
            row(206, '▼', L(31771)),
            row(250, 'OK', L(31772)),
            rect(0, 305, 330, 2, 'border_dim'),
            text(0, 336, 330, up(L(5)), 'accent2'),
            # the quick menu's icon, as it stands next to the clock (Includes_Home.xml 9109)
            plate(0, 356, 56, 40, 'bg', 'border_dim'), image(14, 362, 28, 28, 'ui/qm_menu.png', 'text_mute', extra=KEEP),
            text(64, 376, 16, '›', 'text_mute', 'font_tiny', 'left', 40),
            chip(80, 116, up(L(5))), text(204, 376, 16, '›', 'text_mute', 'font_tiny', 'left', 40),
            chip(220, 100, up(L(166)), True),
            textbox(0, 420, 330, 64, L(31773), 'text'),
            image(0, 494, 24, 24, 'ui/qm_menu.png', 'text_dim', extra=KEEP),
            text(34, 506, 296, L(31774), 'text_dim')]


PAGES = {
    1: ('Welcome: Right lit, it turns the pages', [remote(('right',))]),
    2: ('Everything with the arrows: the arrows, OK, Back and Home lit, both held', [remote(('up', 'down', 'left', 'right', 'ok', 'back', 'home'), ('back', 'home'))]),
    3: ('The hints at the edges: a screen in small with a hint at each edge, the keys pink as the tour\'s own', hints()),
    4: ('Playing, and the rest: the bare video, its two keys, the way to the settings', play_and_settings()),
}

DOT = '''    <!-- the mark of a page in the row under the title: the page shown cyan, glowing while the
         pages have the focus -->
    <include name="OnboardDot">
        <param name="page"/>
        <param name="left"/>
        <definition>
            <control type="image">
                <left>$PARAM[left]</left>
                <top>152</top>
                <width>26</width>
                <height>4</height>
                <texture colordiffuse="border_dim">ui/white.png</texture>
            </control>
            <control type="image">
                <left>$PARAM[left]</left>
                <top>152</top>
                <width>26</width>
                <height>4</height>
                <texture colordiffuse="accent">ui/white.png</texture>
                <visible>Integer.IsEqual(Container(1121).CurrentItem,$PARAM[page])</visible>
            </control>
        </definition>
    </include>
'''


def indent(lines, depth):
    out, level = [], depth
    for line in lines:
        if line.startswith('</'):
            level -= 1
        out.append('    ' * level + line)
        if line.startswith('<control') and not line.endswith('/>'):
            level += 1
    return out


def flatten(parts):
    for part in parts:
        if isinstance(part, str):
            yield part
        else:
            yield from flatten(part)


def main():
    lines = ['<?xml version="1.0" encoding="UTF-8"?>',
             '<!-- Written by tools/make_onboarding.py: change it there. The drawings of the tour',
             '     (Custom_1120_Onboarding.xml), one per page, drawn as the tour\'s draft draws them,',
             '     from the skin\'s own plates and colours so they follow the look. Each is a 330 x 560',
             '     box right of the page\'s text. Pink stands here for what the tour points at (DESIGN.md,',
             '     What the colours say: the tour\'s drawings). -->',
             '<includes>', DOT.rstrip('\n'), '    <include name="OnboardDrawings">']
    for page, (comment, parts) in PAGES.items():
        lines.append('        <!-- {} -->'.format(esc(comment)))
        # the next page's drawing fades in as the page turns
        body = ['<control type="group">', tag('visible', PAGE.format(page)),
                '<animation effect="fade" start="0" end="100" time="FadeTime">Visible</animation>'] + list(flatten(parts)) + ['</control>']
        lines += indent(body, 2)
    lines += ['    </include>', '</includes>', '']
    OUT.write_text('\n'.join(lines), encoding='utf-8')


if __name__ == '__main__':
    main()
