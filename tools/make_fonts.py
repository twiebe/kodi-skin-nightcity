#!/usr/bin/env python3
"""Build the RetroUI fonts in fonts/ from Rajdhani plus symbols from Noto Sans Symbols 2 and
JetBrains Mono (arrows and box drawing, which Noto Sans Symbols 2 lacks; Greek, Cyrillic and
Vietnamese letters, which Rajdhani lacks).

RetroUI-<weight>.ttf      Rajdhani with the symbols it lacks (◢ ▶ ❚ ⏮ ⏭ ✓ ★ ⏻, box drawing, ...)
RetroUIWide-<weight>.ttf  the same, every glyph 0.1 em wider (Kodi labels have no letter spacing)
RetroUIWideLine-SemiBold.ttf  every glyph of RetroUIWide-SemiBold a bar as wide as its letter, a
                          little below the baseline: the same text in it underlines the text
                          (font_caps_line; a list layout has no auto width for an image)
RetroUIMono-Regular.ttf   Share Tech Mono (numbers, times, the clock, the weather place) with the
                          same additions, each fitted into its one advance

Every font then gets what it still lacks of the characters a title, plot or detail may hold
(font_glyphs.WANTED: fractions, superscripts, primes, currency signs, ...), built from its own
glyphs where it can (font_glyphs.py), else from Noto Sans or Noto Sans Symbols at its weight.

All sources are OFL; the results are renamed, as the OFL asks for modified versions.

python tools/make_fonts.py
"""
import copy
import pathlib
import sys

from fontTools import subset
from fontTools.ttLib import TTFont
from fontTools.ttLib.tables import ttProgram
from fontTools.varLib import instancer

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from font_glyphs import WANTED, Builder  # noqa: E402

FONTS = pathlib.Path(__file__).resolve().parents[1] / 'fonts'
CONFUSE_FONTS = pathlib.Path(__file__).resolve().parents[1] / 'skins' / 'confuse' / 'fonts'
MANROPE = 'Manrope[wght].ttf'
CONFUSE_WEIGHTS = {'Medium': 500, 'SemiBold': 600, 'Bold': 700, 'ExtraBold': 800}
SYMBOLS = ['NotoSansSymbols2-Regular.ttf', 'JetBrainsMono-Regular.ttf']  # first match wins
# codepoints taken from the symbol font when Rajdhani has none
RANGES = [(0x0180, 0x024F), (0x0300, 0x036F), (0x0370, 0x03FF), (0x0400, 0x04FF), (0x1E00, 0x1EFF),  # Latin Ext-B, accents, Greek, Cyrillic, Vietnamese
          (0x2190, 0x21FF), (0x2300, 0x23FF), (0x2500, 0x25FF), (0x2600, 0x26FF), (0x2700, 0x27BF)]
# what the base font still lacks of font_glyphs.WANTED and cannot be built from its own glyphs:
# from these, cut at the base font's weight, the first that has it
FILL = ['NotoSans[wdth,wght].ttf', 'NotoSansSymbols[wght].ttf', 'JetBrainsMono-Regular.ttf', 'NotoSansSymbols2-Regular.ttf']
WEIGHTS = {'Regular': 400, 'Medium': 500, 'SemiBold': 600, 'Bold': 700}
HEAVIER = {'Medium': 'SemiBold', 'SemiBold': 'Bold', 'Bold': 'Bold'}  # drawn for the scaled figures
MONO = 'ShareTechMono-Regular.ttf'
TRACKING = 100  # font units, UPM 1000
# bars of the line font, font units: below the baseline where the season tab's line was (y 44
# of its 44 px label), 2 px high at 26 px (font_caps), each reaching a little over its advance
# so neighbours overlap and the ends overhang the text
LINE_TOP, LINE_BOTTOM, LINE_OVERHANG = -485, -562, 60


def copy_glyph(src, dst, name, done, scale=1):
    """Copy glyph `name` (and the components it is built from) from src into dst, `scale` times as large
    (src and dst may differ in units per em)."""
    if name in done:
        return done[name]
    new, n = name, 0
    while new in dst.getGlyphOrder():
        n += 1
        new = 'sym{}_{}'.format(n, name)
    done[name] = new
    glyph = copy.deepcopy(src['glyf'][name])
    if glyph.isComposite():
        for comp in glyph.components:
            comp.glyphName = copy_glyph(src, dst, comp.glyphName, done, scale)
            comp.x, comp.y = round(comp.x * scale), round(comp.y * scale)
    elif scale != 1 and glyph.numberOfContours > 0:
        glyph.coordinates.scale((scale, scale))
        glyph.coordinates.toInt()
    if scale != 1:
        glyph.program = ttProgram.Program()  # the hints are for the old size
        glyph.program.fromBytecode(b'')
    order = dst.getGlyphOrder() + [new]
    dst.setGlyphOrder(order)
    dst['glyf'].glyphOrder = order
    dst['glyf'][new] = glyph
    advance, lsb = src['hmtx'][name]
    dst['hmtx'][new] = (round(advance * scale), round(lsb * scale))
    return new


def add_symbols(font, sources):
    cmap = font.getBestCmap()
    added = {}
    for symbols in sources:
        sym_cmap = symbols.getBestCmap()
        scale = font['head'].unitsPerEm / symbols['head'].unitsPerEm
        done = {}
        for lo, hi in RANGES:
            for cp in range(lo, hi + 1):
                if cp not in cmap and cp not in added and cp in sym_cmap:
                    added[cp] = copy_glyph(symbols, font, sym_cmap[cp], done, scale)
    for table in font['cmap'].tables:
        if table.isUnicode():
            table.cmap.update({cp: g for cp, g in added.items() if table.format != 4 or cp <= 0xFFFF})
    font['maxp'].numGlyphs = len(font.getGlyphOrder())


def fill_sources(weight, cache={}):
    """The FILL fonts at `weight` (wght), cut down to WANTED."""
    if weight not in cache:
        fonts = []
        for name in FILL:
            font = TTFont(FONTS / name)
            options = subset.Options()
            options.layout_features, options.notdef_outline, options.hinting = [], True, False
            sub = subset.Subsetter(options)
            sub.populate(unicodes=WANTED)
            sub.subset(font)
            if 'fvar' in font:
                axes = {a.axisTag: a.defaultValue for a in font['fvar'].axes}
                axes['wght'] = weight
                font = instancer.instantiateVariableFont(font, axes)
            fonts.append(font)
        cache[weight] = fonts
    return cache[weight]


def fill(font, heavy, weight, own, mono=None):
    """Add what the font lacks of WANTED (font_glyphs.Builder); no glyph may reach past the cell the
    font had, which Kodi centres a label on."""
    top, bottom = cell(font)
    box = (bottom, top)
    added = Builder(font, heavy, fill_sources(weight), mono, box, own).run(WANTED)
    for name in set(added.values()):
        glyph = font['glyf'][name]
        glyph.recalcBounds(font['glyf'])
        if glyph.numberOfContours:
            assert box[0] <= glyph.yMin and glyph.yMax <= box[1], (font['name'].getDebugName(4), name)
    return added


def track(font, units):
    """Widen every glyph by `units`, half of it on each side."""
    glyf = font['glyf']
    for name in font.getGlyphOrder():
        advance, lsb = font['hmtx'][name]
        glyph = glyf[name]
        # composites follow their components, which are moved on their own
        if not glyph.isComposite() and glyph.numberOfContours > 0:
            glyph.coordinates.translate((units // 2, 0))
        glyph.recalcBounds(glyf)
        font['hmtx'][name] = (advance + units, lsb + units // 2 if glyph.numberOfContours else lsb)


def rename(font, family, style):
    full = '{} {}'.format(family, style)
    ps = '{}-{}'.format(family.replace(' ', ''), style.replace(' ', ''))
    for record in font['name'].names:
        if record.nameID in (1, 16):
            record.string = family
        elif record.nameID == 4:
            record.string = full
        elif record.nameID == 6:
            record.string = ps
        elif record.nameID == 3:
            record.string = ps + ';retrowave'


def build(weight, wide):
    font = TTFont(FONTS / 'Rajdhani-{}.ttf'.format(weight))
    own = set(font.getBestCmap())
    add_symbols(font, [TTFont(FONTS / name) for name in SYMBOLS])
    fill(font, TTFont(FONTS / 'Rajdhani-{}.ttf'.format(HEAVIER[weight])), WEIGHTS[weight], own)
    family = 'RetroUI'
    if wide:
        track(font, TRACKING)
        family = 'RetroUI Wide'
    rename(font, family, weight)
    out = FONTS / '{}-{}.ttf'.format(family.replace(' ', ''), weight)
    font.save(out)
    return out


def cell(font):
    """Kodi's cell of a font (GUIFontTTF): top and bottom, font units; a label is centred on it."""
    head, hhea = font['head'], font['hhea']
    return max(head.yMax, hhea.ascent), min(head.yMin, hhea.descent)


def build_line(source):
    from fontTools.pens.ttGlyphPen import TTGlyphPen
    font = TTFont(source)
    text_top, text_bottom = cell(font)
    glyf = font['glyf']
    for name in font.getGlyphOrder():
        advance = font['hmtx'][name][0]
        pen = TTGlyphPen(None)
        pen.moveTo((-LINE_OVERHANG, LINE_BOTTOM))
        pen.lineTo((-LINE_OVERHANG, LINE_TOP))
        pen.lineTo((advance + LINE_OVERHANG, LINE_TOP))
        pen.lineTo((advance + LINE_OVERHANG, LINE_BOTTOM))
        pen.closePath()
        glyf[name] = pen.glyph()
        glyf[name].recalcBounds(glyf)
        font['hmtx'][name] = (advance, -LINE_OVERHANG)
    # a cell with the same middle as the text's, so both labels share a baseline, holding the
    # bars (Kodi clips what leaves the cell)
    head = font['head']
    font.recalcBBoxes = False
    head.xMin = min(glyf[name].xMin for name in font.getGlyphOrder())
    head.xMax = max(glyf[name].xMax for name in font.getGlyphOrder())
    head.yMin = min(LINE_BOTTOM, text_bottom)
    head.yMax = text_top + text_bottom - head.yMin
    rename(font, 'RetroUI Wide Line', 'SemiBold')
    out = FONTS / 'RetroUIWideLine-SemiBold.ttf'
    font.save(out)
    return out


def tabular_digits(font):
    """Point the digits at the tabular glyphs (zero.tf ... nine.tf), one width each, so a clock or a
    runtime does not jitter. Manrope's kerning pairs name the proportional digits only, so the
    tabular ones are never kerned."""
    words = 'zero one two three four five six seven eight nine'.split()
    for table in font['cmap'].tables:
        if table.isUnicode():
            for digit, word in enumerate(words):
                table.cmap[ord('0') + digit] = word + '.tf'
    cmap = font.getBestCmap()
    assert len({font['hmtx'][cmap[ord(d)]][0] for d in '0123456789'}) == 1


def build_confuse():
    """ConfuseUI-<weight>.ttf in skins/confuse/fonts: static cuts of Manrope (OFL, version 4.505, the
    variable font beside them) with the symbols it lacks. The digits are tabular (tabular_digits).
    GPOS goes: Kodi 21 shapes with HarfBuzz but uses only the x and y offsets of the result and the
    advance of each glyph alone (GUIFontTTF.cpp:591, 657, 1058), and Manrope's kerning is x advance
    only, so it never reaches the screen. GSUB goes too (Kodi asks for default features, never
    tnum), and so do the variation tables."""
    from fontTools.varLib import instancer
    for weight, value in CONFUSE_WEIGHTS.items():
        font = instancer.instantiateVariableFont(TTFont(CONFUSE_FONTS / MANROPE), {'wght': value})
        own = set(font.getBestCmap())
        add_symbols(font, [TTFont(FONTS / name) for name in SYMBOLS])
        tabular_digits(font)
        heavy = instancer.instantiateVariableFont(TTFont(CONFUSE_FONTS / MANROPE), {'wght': min(800, value + 100)})
        tabular_digits(heavy)
        fill(font, heavy, value, own)
        for tag in ('GSUB', 'GPOS', 'STAT', 'HVAR', 'MVAR', 'avar'):
            if tag in font:
                del font[tag]
        rename(font, 'ConfuseUI', weight)
        out = CONFUSE_FONTS / 'ConfuseUI-{}.ttf'.format(weight)
        font.save(out)
        print(out)


def build_mono():
    """RetroUIMono-Regular.ttf: Share Tech Mono with what it lacks of WANTED, every added glyph fitted
    into its one advance. Renamed: Share Tech Mono reserves the name 'Share'."""
    font = TTFont(FONTS / MONO)
    advance = font['hmtx'][font.getBestCmap()[ord('0')]][0]
    fill(font, TTFont(FONTS / MONO), WEIGHTS['Regular'], set(font.getBestCmap()), mono=advance)
    rename(font, 'RetroUI Mono', 'Regular')
    out = FONTS / 'RetroUIMono-Regular.ttf'
    font.save(out)
    return out


def main():
    for weight in ('Medium', 'SemiBold', 'Bold'):
        print(build(weight, wide=False))
    for weight in ('SemiBold', 'Bold'):
        print(build(weight, wide=True))
    print(build_line(FONTS / 'RetroUIWide-SemiBold.ttf'))
    print(build_mono())
    build_confuse()


if __name__ == '__main__':
    main()
