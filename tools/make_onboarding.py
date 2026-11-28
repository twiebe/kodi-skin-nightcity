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
LOOK_ON = {
    'netrunner': 'String.IsEmpty(Skin.CurrentColourTheme) | String.IsEqual(Skin.CurrentColourTheme,SKINDEFAULT) | String.IsEqual(Skin.CurrentColourTheme,defaults)',
    'tokyonight': 'String.IsEqual(Skin.CurrentColourTheme,tokyonight)',
    'catppuccin': 'String.IsEqual(Skin.CurrentColourTheme,catppuccin)',
}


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


# ---- the remote: pages 1, 5, 6 -------------------------------------------------------------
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


# ---- page 2: what the arrows mean ------------------------------------------------------------
def levels():
    def key(x, y, kind, label):
        if kind == 'deep':
            return plate(x, y, 60, 56, 'focus') + text(x + 30, y + 28, 60, label, 'focus_text', 'font_caps_small', 'center', 56)
        if kind == 'up':
            return plate(x, y, 60, 56, 'bg', 'focus') + text(x + 30, y + 28, 60, label, 'text', 'font_caps_small', 'center', 56)
        return plate(x, y, 60, 56, 'bg', 'border_dim') + text(x + 30, y + 28, 60, label, 'text', 'font_tiny', 'center', 56)
    return [key(105, 20, 'up', '▲'), key(35, 82, 'up', '◀'), key(175, 82, 'deep', '▶'), key(105, 144, 'deep', '▼'),
            key(105, 82, 'k', 'OK'),
            plate(0, 236, 30, 26, 'focus'), text(44, 249, 286, L(31780), 'text'),
            plate(0, 278, 30, 26, 'bg', 'focus'), text(44, 291, 286, L(31781), 'text'),
            rect(0, 329, 330, 2, 'border_dim'),
            text(0, 360, 30, '▲', 'accent2'), textbox(26, 346, 304, 64, L(31782), 'text_dim'),
            text(0, 428, 30, '▼', 'accent2'), textbox(26, 414, 304, 96, L(31783), 'text_dim')]


# ---- page 3: the cursor on Subtitles opens its panel -----------------------------------------
def cursor():
    out = [rect(0, 0, 330, 300, 'bg'), frame(0, 0, 330, 300),
           plate(14, 16, 176, 172, 'petrol', 'border_dim'),
           text(28, 38, 150, up(L(31053)), 'text_dim')]
    for i, (label, on) in enumerate(((L(351), False), ('EN', True), ('DE', False))):
        y = 58 + i * 40
        if on:
            out.append(plate(24, y, 156, 34, 'focus'))
        out.append(text(36, y + 17, 140, label, 'focus_text' if on else 'text_mute'))
    out += [rect(14, 221, 302, 3, 'text_mute'), rect(14, 221, 106, 3, 'focus'),
            text(40, 205, 280, '[COLOR accent2]▲[/COLOR] ' + up(L(31784)), 'accent2')]
    # the four panels of the player: as wide as their names
    # padded by the glow's 10 on each side (tests/static/test_glow.py), so 4 apart
    tabs = ['<control type="grouplist">', tag('left', 4), tag('top', 230), tag('width', 322), tag('height', 62),
            tag('orientation', 'horizontal'), tag('itemgap', -18)]
    for i, sid in enumerate((31053, 31054, 31055, 31155)):
        on = i == 0
        texture = '<{0} border="26" colordiffuse="{1}">{2}</{0}>'
        look = ('focus', 'ui/cut_fill_glow.png') if on else ('petrol', 'ui/cut_fill_pad.png')
        tabs += ['<control type="button">', tag('width', 'auto'), tag('height', 62), tag('enable', 'false'),
                 tag('font', 'font_tiny'), tag('textoffsetx', 16), tag('align', 'center'), tag('aligny', 'center'),
                 tag('disabledcolor', 'focus_text' if on else 'text_mute'),
                 texture.format('texturenofocus', *look), texture.format('texturefocus', *look),
                 tag('label', L(sid)), '</control>']
    out.append(tabs + ['</control>'])
    return out


# ---- page 4: a screen in small, its quiet hints at the four edges ----------------------------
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


# ---- page 7: the bare video, then what each key does there -----------------------------------
def player():
    def row(y, key, label, lit, wrap=False):
        return (plate(0, y, 52, 34, 'focus' if lit else 'bg', None if lit else 'border_dim')
                + text(26, y + 17, 52, key, 'focus_text' if lit else 'text', 'font_tiny', 'center', 34)
                # the last row may take a second line, under it is room
                + (textbox(66, y + 2, 264, 60, label, 'text') if wrap else text(66, y + 17, 264, label, 'text')))
    return [rect(0, 0, 330, 186, 'petrol'), frame(0, 0, 330, 186),
            rect(148, 66, 10, 34, 'text'), rect(170, 66, 10, 34, 'text'),
            rect(14, 147, 302, 3, 'text_mute'), rect(14, 147, 126, 3, 'focus'),
            text(165, 170, 320, up('[COLOR state_text]↓[/COLOR] {}   [COLOR state_text]OK[/COLOR] {}'.format(L(31478), L(31010))),
                 'text_mute', 'font_tiny', 'center'),
            row(206, '▼', cap(L(31478)), True),
            row(250, 'OK', cap(L(31733)), True),
            row(294, '▲', L(31785), False),
            rect(8, 310, 36, 3, 'accent2'),
            row(338, '▲', L(31786), False, wrap=True)]


# ---- page 8: Home in small, the pages on top, a spotlight, rows you pick, one of your own -----
def home():
    menu = ['<control type="grouplist">', tag('left', 14), tag('top', 10), tag('width', 302), tag('height', 30),
            tag('orientation', 'horizontal'), tag('itemgap', 14)]
    for i, label in enumerate((L(31477), L(342), '…')):
        menu += ['<control type="label">', tag('width', 'auto'), tag('height', 30), tag('font', 'font_tiny'),
                 tag('textcolor', 'accent2' if i == 0 else 'text_mute'), tag('aligny', 'center'),
                 tag('label', esc(up(label))), '</control>']
    out = [rect(0, 0, 330, 410, 'bg'), frame(0, 0, 330, 410), menu + ['</control>'],
           text(14, 54, 300, up(L(31225)), 'accent2'), text(14, 80, 310, 'Blade Runner 2049', 'text')]
    for r, (label, own) in enumerate(((L(31233), False), (L(31234), False), (L(31239), False), (L(31787), True))):
        y = 110 + r * 72
        out.append(text(14, y + 4, 310, label, 'accent2' if own else 'text_dim'))
        for i in range(4):
            if r == 0 and i == 0:
                out.append(plate(14 + i * 78, y + 20, 70, 36, 'focus'))
            else:
                out.append(plate(14 + i * 78, y + 20, 70, 36, 'petrol', 'accent2' if own else 'border_dim'))
    return out


# ---- page 9: a title page in small, and from a person on to their films ---------------------
def title():
    out = [rect(0, 0, 330, 410, 'bg'), frame(0, 0, 330, 410),
           plate(14, 16, 92, 136, 'petrol', 'border_dim'),
           textbox(120, 16, 200, 60, 'Blade Runner 2049', 'text'),
           text(120, 80, 200, '2017 · 164 min', 'text_dim'),
           text(120, 104, 200, 'IMDb 8.0   RT 88%', 'accent2'),
           plate(120, 120, 88, 32, 'focus'), text(164, 136, 88, up(L(31010)), 'focus_text', 'font_tiny', 'center', 32),
           plate(214, 120, 100, 32, 'bg', 'border_dim'), text(264, 136, 100, up(L(31041)), 'text_mute', 'font_tiny', 'center', 32),
           text(14, 180, 300, cap(L(31702)), 'text_dim')]
    for i, name in enumerate(('Gosling', 'Ford', 'Armas', 'Leto')):
        x = 14 + i * 78
        out.append(image(x + 8, 196, 52, 52, 'ui/circle.png', 'accent' if i == 0 else 'petrol', extra=KEEP))
        out.append(text(x + 34, 266, 78, name, 'text_mute', 'font_tiny', 'center'))
    out.append(text(14, 300, 300, up('▼ OK: Ryan Gosling'), 'accent2'))
    out.append(text(14, 326, 300, cap(L(342)), 'text_dim'))
    for i in range(4):
        out.append(plate(14 + i * 78, 342, 70, 54, 'petrol', 'border_dim'))
    return out


# ---- page 10: the three looks, the current one picked ----------------------------------------
def looks():
    out = []
    for i, name in enumerate(('netrunner', 'tokyonight', 'catppuccin')):
        y = 10 + i * 112
        # square: a cut corner would want a rounded twin in Confuse, which has no tour
        out += [control('image', 0, y, 330, 96, tag('texture', 'ui/look_{}.png'.format(name)), KEEP),
                frame(0, y, 330, 96),
                group(frame(0, y, 330, 96, 'accent', 4), visible=LOOK_ON[name]),
                control('label', 230, y + 14, 80, 32, tag('font', 'font_caps_small'), tag('textcolor', 'focus'),
                        tag('align', 'right'), tag('aligny', 'center'), tag('label', '✓'), visible=LOOK_ON[name])]
    return out


PAGES = {
    1: ('Welcome: Right and OK lit', [remote(('right', 'ok'))]),
    2: ('Move by levels: deeper filled, back outlined', levels()),
    3: ('The cursor decides: the player in small, the cursor on Subtitles, its panel open', cursor()),
    4: ('Hints at the edges: a screen in small with a hint at each edge, the keys pink as the tour\'s own', hints()),
    5: ('Back, and Back held', [remote(('back',), ('back',))]),
    6: ('The Home key and the quick menu: Home, held', [remote(('home',), ('home',))]),
    7: ('The player: the bare video, what each key does there', player()),
    8: ('Home, rows and the library', home()),
    9: ('Pages and TMDb Helper', title()),
    10: ('A few choices: the looks', looks()),
}

DOT = '''    <!-- the mark of a page in the row under the title: the page shown cyan, glowing while the
         pages have the focus -->
    <include name="OnboardDot">
        <param name="page"/>
        <param name="left"/>
        <definition>
            <control type="image">
                <left>$PARAM[left]</left>
                <top>176</top>
                <width>26</width>
                <height>4</height>
                <texture colordiffuse="border_dim">ui/white.png</texture>
            </control>
            <control type="image">
                <left>$PARAM[left]</left>
                <top>176</top>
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
