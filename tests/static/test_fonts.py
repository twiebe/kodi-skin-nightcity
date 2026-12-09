import pytest
import re

from fontTools.ttLib import TTFont

from conftest import ROOT, layout_files, parse
from test_confuse_look import fontset_of

NAMES = {'font_tiny', 'font_small', 'font_body', 'font_label', 'font_title', 'font_hero', 'font_wordmark',
         'font_caps', 'font_caps_pill', 'font_caps_line', 'font_caps_small', 'font_caps_small_upper', 'font_num', 'font_num_small', 'font_clock', 'font_temp', 'font10', 'font12', 'font13', 'font14'}
UI_FONTS = ['RetroUI-Medium.ttf', 'RetroUI-SemiBold.ttf', 'RetroUI-Bold.ttf',
            'RetroUIWide-SemiBold.ttf', 'RetroUIWide-Bold.ttf']
MONO_FONT = 'RetroUIMono-Regular.ttf'
# info tags, formatting tags and placeholders carry no glyphs of their own
TAGS = re.compile(r'\$(INFO|ESCINFO|LOCALIZE|VAR|PARAM|ADDON|NUMBER)\[[^\]]*\]|\[/?[A-Z]+[^\]]*\]|%[0-9]*\$?[a-z]')


def fontsets():
    return {fs.get('id'): fs for fs in parse(ROOT / '1080i' / 'Font.xml').iter('fontset')}


def font_files_by_name():
    return {f.findtext('name'): f.findtext('filename') for f in fontsets()['Default'].iter('font')}


REGIONS = ('JP', 'SC', 'TC')
ALL_SCRIPTS = ['Nightcity all languages {}'.format(r) for r in REGIONS]


def test_fontsets_same_names():
    sets = fontsets()
    assert set(sets) == {'Default', 'Arial'} | set(ALL_SCRIPTS)
    assert set(font_files_by_name()) == NAMES
    for fontset in ['Arial'] + ALL_SCRIPTS:
        assert {f.findtext('name') for f in sets[fontset].iter('font')} == NAMES


@pytest.mark.parametrize('region', REGIONS)
def test_all_scripts_fontset_is_default_on_the_hybrid_twins(region):
    """Nightcity all languages <region> is the Default fontset to the letter, each file swapped for its twin in
    resource.font.nightcity.<region> (Kodi looks a file up in the installed font add-ons): the same
    font with the other scripts added, so Latin text looks as in Default."""
    twin = {'RetroUI-Medium.ttf': 'NightcityHybrid{}-Medium.ttf', 'RetroUI-SemiBold.ttf': 'NightcityHybrid{}-SemiBold.ttf',
            'RetroUI-Bold.ttf': 'NightcityHybrid{}-Bold.ttf', 'RetroUIWide-SemiBold.ttf': 'NightcityHybrid{}Wide-SemiBold.ttf',
            'RetroUIWide-Bold.ttf': 'NightcityHybrid{}Wide-Bold.ttf',
            'RetroUIWideLine-SemiBold.ttf': 'NightcityHybrid{}WideLine-SemiBold.ttf',
            'RetroUIMono-Regular.ttf': 'NightcityHybrid{}Mono-Regular.ttf'}

    def entries(fontset):
        return [(f.findtext('name'), f.findtext('filename'), f.findtext('size'), f.findtext('style'), f.findtext('aspect'))
                for f in fontsets()[fontset].iter('font')]
    expect = [(n, twin[f].format(region), size, style, aspect) for n, f, size, style, aspect in entries('Default')]
    assert entries('Nightcity all languages ' + region) == expect


def test_arial_fontset_is_kodis_own_font():
    """Arial is for a language the skin fonts lack (Japanese): Kodi's media/Fonts/arial.ttf, which
    every Kodi has, so the skin ships nothing for it. Only the underline font stays the skin's."""
    for f in fontsets()['Arial'].iter('font'):
        assert f.findtext('filename') == ('RetroUIWideLine-SemiBold.ttf' if f.findtext('name') == 'font_caps_line' else 'arial.ttf')


def test_font_files_exist():
    for name in set(font_files_by_name().values()):
        assert (ROOT / 'fonts' / name).is_file(), name


def cmap(name, cache={}):
    if name not in cache:
        cache[name] = TTFont(ROOT / 'fonts' / name).getBestCmap()
    return cache[name]


def glyphs(text):
    return {c for c in TAGS.sub('', text or '') if not c.isspace()}


def skin_texts():
    """Every literal text that can end up in a label: labels, label params, variable values."""
    for path in layout_files():
        if path.name == 'Font.xml':
            continue
        for el in parse(path).iter():
            if el.tag in ('label', 'label2', 'value', 'altlabel'):
                yield path.name, el.text
            if el.tag == 'param' and el.get('name') in ('label', 'label2', 'kicker', 'path'):
                yield path.name, el.get('value')


def po_texts():
    """The strings of the languages shown in the skin fonts (not Japanese, Korean and Chinese, see
    test_arial_fontset_is_kodis_own_font)."""
    for po in ROOT.glob('language/*/strings.po'):
        if fontset_of(po.parent.name.split('.')[-1]) != 'Default':
            continue
        for m in re.finditer(r'^msgstr "(.*)"$', po.read_text(encoding='utf-8'), re.M):
            yield po.parent.name, m.group(1)


def test_label_glyph_coverage():
    """No label shows a missing-glyph box: every character is in every UI font."""
    chars = set()
    for _, text in list(skin_texts()) + list(po_texts()):
        chars |= glyphs(text)
    chars |= set('ÄÖÜäöüß')
    for name in UI_FONTS:
        missing = sorted(c for c in chars if ord(c) not in cmap(name))
        assert not missing, (name, missing)


def test_mono_labels_glyph_coverage():
    """Labels set in RetroUI Mono (numbers, times, clock) only use characters it has."""
    mono = {n for n, f in font_files_by_name().items() if f == MONO_FONT}
    for path in layout_files():
        for control in parse(path).iter('control'):
            if (control.findtext('font') or '').strip() in mono:
                for el in control.iter('label'):
                    for lang, text in localized(el.text):
                        missing = sorted(c for c in glyphs(text) if ord(c) not in cmap(MONO_FONT))
                        assert not missing, (path.name, lang, text, missing)


def localized(label):
    """A label as each language shown in the skin fonts reads it: $LOCALIZE[n] of the skin's own
    strings filled in."""
    yield 'en_gb', label or ''
    ids = re.findall(r'\$LOCALIZE\[(3[12]\d{3})\]', label or '')
    if not ids:
        return
    for po in ROOT.glob('language/*/strings.po'):
        lang = po.parent.name.split('.')[-1]
        if lang == 'en_gb' or fontset_of(lang) != 'Default':
            continue
        text = dict(re.findall(r'msgctxt "#(\d+)"\nmsgid "(?:[^"\\]|\\.)*"\nmsgstr "((?:[^"\\]|\\.)*)"', po.read_text(encoding='utf-8')))
        yield lang, re.sub(r'\$LOCALIZE\[(\d+)\]', lambda m: text.get(m.group(1), ''), label)


def test_wide_font_is_tracked():
    wide, normal = TTFont(ROOT / 'fonts' / 'RetroUIWide-SemiBold.ttf'), TTFont(ROOT / 'fonts' / 'RetroUI-SemiBold.ttf')
    w_adv = wide['hmtx'][wide.getBestCmap()[ord('A')]][0]
    n_adv = normal['hmtx'][normal.getBestCmap()[ord('A')]][0]
    assert w_adv >= n_adv * 1.08
    for font in (wide, normal):
        family = font['name'].getDebugName(1)
        assert 'RetroUI' in family and 'Rajdhani' not in family, family


def test_layout_fonts_defined():
    defined = set(font_files_by_name())
    used = {(p.name, el.text.strip()) for p in layout_files() if p.name != 'Font.xml'
            for el in parse(p).iter('font') if el.text and not el.text.startswith('$')}
    used |= {(p.name, el.get('value')) for p in layout_files()
             for el in parse(p).iter('param') if el.get('name') == 'font' and not el.get('value', '$').startswith('$')}
    assert not [u for u in used if u[1] not in defined]


def test_fallback_fonts_for_addon_dialogs():
    """Add-on dialogs (jellyfin-kodi) use Estuary's font names; Kodi only falls back to font13."""
    assert {'font10', 'font12', 'font13', 'font14'} <= set(font_files_by_name())


# what a title, plot, audio or video detail, rating or weather text plausibly holds: every skin font
# has all of it (tools/font_glyphs.py builds what the base fonts lack)
TEXT_CHARS = {
    'Latin-1': ''.join(map(chr, range(0xA0, 0x100))),
    'Latin Extended-A': ''.join(map(chr, range(0x100, 0x180))),
    'Romanian, Vietnamese, ligatures': 'ƠơƯưȘșȚțẞﬁﬂ',
    'spaces': '\u2002\u2003\u2007\u2008\u2009\u200a\u202f\u205f',
    'punctuation': '‐‑‒–—―‖‘’‚‛“”„‟†‡•․‥…‧‰′″‴‵‹›‼‽⁄⁇⁈⁉',
    'superscripts, subscripts': '¹²³⁰ⁱ⁴⁵⁶⁷⁸⁹⁺⁻⁼⁽⁾ⁿ₀₁₂₃₄₅₆₇₈₉₊₋₌₍₎',
    'currency': '₡₣₤₦₨₩₪₫€₭₮₱₲₴₵₸₹₺₼₽₾₿',
    'letterlike': '℃℅℉ℓ№℗℠™\u2126℮',
    'fractions': '¼½¾⅐⅑⅒⅓⅔⅕⅖⅗⅘⅙⅚⅛⅜⅝⅞⅟↉',
    'Roman numerals': 'ⅠⅡⅢⅣⅤⅥⅦⅧⅨⅩⅪⅫⅬⅭⅮⅯⅰⅱⅲⅳⅴⅵⅶⅷⅸⅹⅺⅻⅼⅽⅾⅿ',
    'math': '±×÷−∓∕∙√∞∂∆∏∑∫≅≈≠≡≤≥⋅',
    'music': '♩♪♫♬♭♮♯',
    'arrows': '←↑→↓↔↕↖↗↘↙⇄⇆⇐⇒⇔➤',
    'marks': '✓✔✗✘★☆♥♡❤♠♣♦●○■□⚐⚑☀☁☂☃☔⚡❄❆',
}


def skin_font_files():
    files = set(font_files_by_name().values()) - {'RetroUIWideLine-SemiBold.ttf'}
    files |= {'../skins/confuse/fonts/' + f.findtext('filename')
              for f in parse(ROOT / 'skins' / 'confuse' / '1080i' / 'Font.xml').iter('font')
              if f.findtext('filename') != 'arial.ttf'}
    return sorted(files)


@pytest.mark.parametrize('name', skin_font_files())
def test_text_chars_in_every_font(name):
    """A ½, a ² or a ₽ in a title or a plot was a box: every skin font has every character of
    TEXT_CHARS, the text fonts (RetroUI, RetroUI Wide, ConfuseUI) as much as the numbers font."""
    missing = {group: ''.join(c for c in chars if ord(c) not in cmap(name)) for group, chars in TEXT_CHARS.items()}
    assert not {g: m for g, m in missing.items() if m}, name


def test_line_font_has_a_bar_for_every_text_char():
    assert set(cmap('RetroUIWideLine-SemiBold.ttf')) >= {ord(c) for chars in TEXT_CHARS.values() for c in chars}


def test_mono_font_keeps_one_advance():
    """RetroUI Mono adds to Share Tech Mono glyphs of its one advance, so numbers never jitter (only its
    own ﬁ and ﬂ are two letters wide)."""
    font = TTFont(ROOT / 'fonts' / MONO_FONT)
    cmap = font.getBestCmap()
    advance = font['hmtx'][cmap[ord('0')]][0]
    for c in ''.join(TEXT_CHARS.values()).replace('ﬁ', '').replace('ﬂ', ''):
        assert font['hmtx'][cmap[ord(c)]][0] == advance, hex(ord(c))


def test_mono_font_is_renamed():
    """Share Tech Mono reserves the name 'Share' (OFL): the modified font is called otherwise."""
    font = TTFont(ROOT / 'fonts' / MONO_FONT)
    assert all('Share' not in r.toUnicode() for r in font['name'].names if r.nameID in (1, 3, 4, 6, 16))


def test_titles_in_other_scripts():
    """Greek, Cyrillic and Vietnamese titles render without boxes."""
    for name in UI_FONTS:
        missing = [c for c in 'ΩαβЖжЯяБДệờượ' if ord(c) not in cmap(name)]
        assert not missing, (name, missing)


def test_wide_composites_shift_once():
    """Tracking moves a composite glyph like its components: by half the tracking, not twice."""
    wide, normal = TTFont(ROOT / 'fonts' / 'RetroUIWide-SemiBold.ttf'), TTFont(ROOT / 'fonts' / 'RetroUI-SemiBold.ttf')
    composites = [n for n in normal.getGlyphOrder() if normal['glyf'][n].isComposite()]
    assert composites
    for name in composites:
        wg, ng = wide['glyf'][name], normal['glyf'][name]
        wg.recalcBounds(wide['glyf'])
        ng.recalcBounds(normal['glyf'])
        assert wg.xMin - ng.xMin == 50, name


def test_line_font_draws_bars_as_wide_as_the_letters():
    """font_caps_line (the season tab's underline): every glyph of RetroUIWide-SemiBold has the
    same advance, and is a bar 2 px high (at the size of font_caps) a little below the baseline,
    a bit wider than the advance so neighbours overlap and the ends overhang the text."""
    files = font_files_by_name()
    sizes = {f.findtext('name'): f.findtext('size') for f in fontsets()['Default'].iter('font')}
    assert files['font_caps_line'] == 'RetroUIWideLine-SemiBold.ttf'
    assert sizes['font_caps_line'] == sizes['font_caps']
    line, text = TTFont(ROOT / 'fonts' / files['font_caps_line']), TTFont(ROOT / 'fonts' / files['font_caps'])
    assert line.getBestCmap() == text.getBestCmap()
    size = int(sizes['font_caps'])
    for cp, name in sorted(line.getBestCmap().items())[:400]:
        advance = text['hmtx'][name][0]
        assert line['hmtx'][name][0] == advance, hex(cp)
        glyph = line['glyf'][name]
        assert glyph.numberOfContours == 1 and len(glyph.coordinates) == 4, hex(cp)
        assert glyph.xMin < 0 and glyph.xMax > advance, hex(cp)
        assert round((glyph.yMax - glyph.yMin) * size / 1000) == 2, hex(cp)


def test_line_font_sits_on_the_baseline_of_its_text():
    """Kodi centres a label on the font's cell, from max(bbox top, ascender) to min(bbox bottom,
    descender): the line font's cell must have the same middle as RetroUIWide-SemiBold's, so both
    labels share a baseline, and must hold the bars, which Kodi would clip."""
    def cell(font):
        head, hhea = font['head'], font['hhea']
        return max(head.yMax, hhea.ascent), min(head.yMin, hhea.descent)
    line, text = TTFont(ROOT / 'fonts' / 'RetroUIWideLine-SemiBold.ttf'), TTFont(ROOT / 'fonts' / 'RetroUIWide-SemiBold.ttf')
    top, bottom = cell(line)
    assert top + bottom == sum(cell(text))
    bars = [line['glyf'][name] for name in line.getGlyphOrder()]
    assert bottom <= min(g.yMin for g in bars) and max(g.yMax for g in bars) <= top


# text controls of add-on windows that may come without a <font> (service.coreelec.settings:
# its setting rows are labels, its wizard's choices radiobuttons labelled from Python)
DEFAULT_FONT_TYPES = ['label', 'fadelabel', 'textbox', 'radiobutton']


def test_add_on_text_without_font_gets_one():
    """Kodi draws no text for a control without <font> (CGUITextLayout without a font): the
    CoreELEC Configuration's setting rows were blank. Like Estuary and Arctic Fuse 3, Defaults.xml
    gives these controls font13, which Kodi also falls back to for unknown font names."""
    root = parse(ROOT / '1080i' / 'Defaults.xml')
    fonts = {d.get('type'): d.findtext('font') for d in root.iter('default')}
    for kind in DEFAULT_FONT_TYPES:
        assert fonts.get(kind) == 'font13', kind
    assert 'font13' in font_files_by_name()


def test_own_text_labels_name_their_font():
    """The defaults are for add-on windows: every label of the skin names its own font, so the
    default changes none of them."""
    import sys
    sys.path.insert(0, str(ROOT / 'tests' / 'static'))
    from navigation import load
    skip = ('Includes', 'Defaults', 'Font', 'Variables', 'Timers')
    for path in layout_files():
        if path.name.startswith(skip):
            continue
        for el in load(path.name).iter('control'):
            if el.get('type') in ('label', 'fadelabel', 'textbox'):
                assert el.findtext('font'), (path.name, el.get('id'), el.findtext('label'))


def test_the_keyboard_heading_font_sets_caps_in_every_fontset():
    """Kodi puts the heading into control 311 itself, so its caps come from the font style, in
    both skins and every fontset."""
    for path in (ROOT / '1080i' / 'Font.xml', ROOT / 'skins' / 'confuse' / '1080i' / 'Font.xml'):
        sets = list(parse(path).iter('fontset'))
        assert sets, path
        for fs in sets:
            fonts = {f.findtext('name'): f for f in fs.iter('font')}
            assert fonts['font_caps_small_upper'].findtext('style') == 'uppercase', (path, fs.get('id'))
            assert fonts['font_caps_small_upper'].findtext('size') == fonts['font_caps_small'].findtext('size')
