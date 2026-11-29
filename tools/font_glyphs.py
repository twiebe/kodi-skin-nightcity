"""The characters a title, plot, audio or video detail, rating or weather text may hold that a base
font (Rajdhani, Manrope, Share Tech Mono) lacks, added in its own style where they can be built from
its glyphs, else from a source font scaled to its cap height (make_fonts.py).

Built from the base font's own glyphs:
  superscript and subscript digits, + - = ( ) i n, vulgar fractions, the fraction slash, ordinals:
      its digits and letters scaled to SCRIPT of their size, drawn from the next heavier cut so the
      strokes stay near its weight
  Roman numerals: its I V X L C D M side by side
  primes: its straight quote, slanted; reversed quotes: its quotes mirrored
  spaces, dashes, dot leaders, ‖ ‼ ⁇ ⁈ ⁉, ﬁ ﬂ, ℃ ℉ № ℅ ℠ ₨: its glyphs side by side
  µ: its u with a stem down; ¬ ≡ ∓ ⇄ ⇆: its bars, ± and arrows
  ₽ ₱ ₦ ₩ ₭ ₣ ₿ ₲ ₵ ₫: its letters with bars
  letters with an accent above it has on other letters (Ĉ from C and the mark of Ĝ)
The rest comes from SOURCES, the first that has it.
"""
import unicodedata

from fontTools.pens.recordingPen import DecomposingRecordingPen
from fontTools.pens.reverseContourPen import ReverseContourPen
from fontTools.pens.transformPen import TransformPen
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib.tables import ttProgram

SCRIPT = 0.6  # superscripts, subscripts and fraction figures, share of the full size
SUB_DROP = 0.15  # subscript baseline below the baseline, share of the cap height

SUPERSCRIPTS = {0xB9: '1', 0xB2: '2', 0xB3: '3', 0x2070: '0', 0x2071: 'i', 0x2074: '4', 0x2075: '5', 0x2076: '6',
                0x2077: '7', 0x2078: '8', 0x2079: '9', 0x207A: '+', 0x207B: '−', 0x207C: '=', 0x207D: '(',
                0x207E: ')', 0x207F: 'n'}
SUBSCRIPTS = {0x2080 + i: str(i) for i in range(10)}
SUBSCRIPTS.update({0x208A: '+', 0x208B: '−', 0x208C: '=', 0x208D: '(', 0x208E: ')'})
FRACTIONS = {0xBC: ('1', '4'), 0xBD: ('1', '2'), 0xBE: ('3', '4'), 0x2150: ('1', '7'), 0x2151: ('1', '9'),
             0x2152: ('1', '10'), 0x2153: ('1', '3'), 0x2154: ('2', '3'), 0x2155: ('1', '5'), 0x2156: ('2', '5'),
             0x2157: ('3', '5'), 0x2158: ('4', '5'), 0x2159: ('1', '6'), 0x215A: ('5', '6'), 0x215B: ('1', '8'),
             0x215C: ('3', '8'), 0x215D: ('5', '8'), 0x215E: ('7', '8'), 0x215F: ('1', ''), 0x2189: ('0', '3'),
             0x2105: ('c', 'o')}
ROMAN = {0x2160: 'I', 0x2161: 'II', 0x2162: 'III', 0x2163: 'IV', 0x2164: 'V', 0x2165: 'VI', 0x2166: 'VII',
         0x2167: 'VIII', 0x2168: 'IX', 0x2169: 'X', 0x216A: 'XI', 0x216B: 'XII', 0x216C: 'L', 0x216D: 'C',
         0x216E: 'D', 0x216F: 'M'}
ROMAN.update({cp + 0x10: s.lower() for cp, s in ROMAN.items()})
# side by side: the glyphs of the text, each at its own advance
ROWS = {0x2016: '||', 0x2025: '..', 0x203C: '!!', 0x2047: '??', 0x2048: '?!', 0x2049: '!?', 0xFB01: 'fi',
        0xFB02: 'fl', 0x2103: '\xb0C', 0x2109: '\xb0F', 0x20A8: 'Rs', 0x0149: '’n', 0x0132: 'IJ',
        0x0133: 'ij'}
# the same glyph under another code point, when the base font has the target of its own
ALIASES = {0xAD: '-', 0x2010: '-', 0x2011: '-', 0x2015: '—', 0x2024: '.', 0x2027: '\xb7', 0x2219: '\xb7',
           0x22C5: '\xb7', 0x2215: '/', 0x2126: 'Ω', 0x2206: 'Δ', 0xB5: 'μ'}
SPACES = {0x2002: 1 / 2, 0x2003: 1, 0x2009: 1 / 6, 0x200A: 1 / 12, 0x202F: 1 / 6, 0x205F: 4 / 18}  # share of the em
# letters with bars: (letter, bars as (x0, y0, x1, y1) shares of the letter's box, horizontal ones
# one stroke high, around y; vertical ones one stem wide, around x)
BARRED = {0x20BD: ('P', [('h', -0.2, 0.24, 0.72)]), 0x20B1: ('P', [('h', -0.2, 0.62, 1.12), ('h', -0.2, 0.84, 1.12)]),
          0x20A6: ('N', [('h', -0.12, 0.38, 1.12), ('h', -0.12, 0.62, 1.12)]),
          0x20A9: ('W', [('h', -0.06, 0.38, 1.06), ('h', -0.06, 0.62, 1.06)]),
          0x20AD: ('K', [('h', -0.2, 0.5, 1.0)]), 0x20A3: ('F', [('h', -0.2, 0.24, 0.7)]),
          0x20BF: ('B', [('v', 0.36, -0.13, 1.13), ('v', 0.64, -0.13, 1.13)]),
          0x20B2: ('G', [('v', 0.5, -0.13, 1.13)]), 0x20B5: ('C', [('v', 0.5, -0.13, 1.13)])}


class Builder:
    """Adds the missing characters of `wanted` to `font`. `heavy` is a heavier cut of the same family
    (or the font itself), drawn for the scaled figures; `sources` are fonts of the same weight to take
    the rest from; `mono` an advance every new glyph is fitted into; `cell` (bottom, top) the height a
    new glyph is squeezed into where it would reach past it; `own` the code points of the base font
    itself (not those added from other fonts), the only ones an alias or an accent is taken from."""

    def __init__(self, font, heavy, sources, mono=None, cell=None, own=None):
        self.font, self.heavy, self.sources, self.mono, self.cell = font, heavy, sources, mono, cell
        self.own = own if own is not None else set(font.getBestCmap())
        self.cmap = dict(font.getBestCmap())
        self.added = {}
        self.cap = self.box(font, self.name('H'))[3]
        self.xheight = self.box(font, self.name('x'))[3]
        self.em = font['head'].unitsPerEm
        hyphen = self.box(font, self.name('-'))
        self.stroke = hyphen[3] - hyphen[1]
        self.stem = self.stem_of('H', 0.3 * self.cap)

    # --- glyph access ---------------------------------------------------------------------------
    def name(self, char, font=None):
        font = font or self.font
        cmap = self.cmap if font is self.font else font.getBestCmap()
        return cmap.get(ord(char))

    def has(self, text, font=None):
        return all(self.name(c, font) for c in text)

    @staticmethod
    def box(font, name):
        rec = DecomposingRecordingPen(font.getGlyphSet())
        font.getGlyphSet()[name].draw(rec)
        from fontTools.pens.boundsPen import BoundsPen
        bp = BoundsPen(None)
        rec.replay(bp)
        return bp.bounds or (0, 0, 0, 0)

    def stem_of(self, char, y):
        """The width of the first stem of `char` the line at height y crosses."""
        rec = DecomposingRecordingPen(self.font.getGlyphSet())
        self.font.getGlyphSet()[self.name(char)].draw(rec)
        xs, start, cur = [], None, None

        def cross(a, b):
            if (a[1] - y) * (b[1] - y) < 0:
                xs.append(a[0] + (b[0] - a[0]) * (y - a[1]) / (b[1] - a[1]))
        for op, args in rec.value:
            if op == 'moveTo':
                start = cur = args[0]
            elif op == 'lineTo':
                cross(cur, args[0])
                cur = args[0]
            elif op == 'qCurveTo':
                pts = list(args)
                if pts[-1] is None:
                    pts = pts[:-1]
                on = cur
                for i, off in enumerate(pts[:-1]):  # implied on-curve points between off-curve ones
                    nxt = pts[i + 1] if i + 1 == len(pts) - 1 else ((off[0] + pts[i + 1][0]) / 2, (off[1] + pts[i + 1][1]) / 2)
                    prev = on
                    for k in range(1, 9):  # flattened
                        t = k / 8
                        pt = ((1 - t) ** 2 * on[0] + 2 * t * (1 - t) * off[0] + t * t * nxt[0],
                              (1 - t) ** 2 * on[1] + 2 * t * (1 - t) * off[1] + t * t * nxt[1])
                        cross(prev, pt)
                        prev = pt
                    on = nxt
                cur = pts[-1]
            elif op in ('closePath', 'endPath'):
                if start and cur:
                    cross(cur, start)
                cur = start
        xs.sort()
        return xs[1] - xs[0]

    def advance(self, char, font=None):
        font = font or self.font
        return font['hmtx'][self.name(char, font)][0]

    # --- drawing --------------------------------------------------------------------------------
    def new(self, cp, parts, advance):
        """parts: (font, glyph name, (a, b, c, d, dx, dy)) to draw transformed, or ('rect', x0, y0, x1, y1)."""
        pen = TTGlyphPen(None)
        for part in parts:
            if part[0] == 'rect':
                x0, y0, x1, y1 = (round(v) for v in part[1:])
                pen.moveTo((x0, y0))
                pen.lineTo((x0, y1))
                pen.lineTo((x1, y1))
                pen.lineTo((x1, y0))
                pen.closePath()
                continue
            font, name, t = part
            rec = DecomposingRecordingPen(font.getGlyphSet())
            font.getGlyphSet()[name].draw(rec)
            out = TransformPen(pen, t)
            if t[0] * t[3] - t[1] * t[2] < 0:
                out = TransformPen(ReverseContourPen(pen), t)
            rec.replay(out)
        glyph = self.fit_cell(pen.glyph())
        advance = round(advance)
        if self.mono:
            glyph, advance = self.fit_mono(glyph), self.mono
        glyph.program = ttProgram.Program()
        glyph.program.fromBytecode(b'')
        name = 'nc.uni{:04X}'.format(cp)
        order = self.font.getGlyphOrder() + [name]
        self.font.setGlyphOrder(order)
        self.font['glyf'].glyphOrder = order
        self.font['glyf'][name] = glyph
        glyph.recalcBounds(self.font['glyf'])
        self.font['hmtx'][name] = (advance, glyph.xMin if glyph.numberOfContours else 0)
        self.map(cp, name)
        return name

    def fit_cell(self, glyph):
        """Squeeze a glyph reaching past the cell into it, about the baseline."""
        glyph.recalcBounds(self.font['glyf'])
        if not self.cell or not glyph.numberOfContours:
            return glyph
        bottom, top = self.cell
        k = min(1, top / glyph.yMax if glyph.yMax > 0 else 1, bottom / glyph.yMin if glyph.yMin < 0 else 1)
        if k < 1:
            coords = glyph.coordinates
            for i, (x, y) in enumerate(coords):
                coords[i] = (x, int(y * k))
            glyph.recalcBounds(self.font['glyf'])
        return glyph

    def fit_mono(self, glyph):
        """Squeeze a glyph wider than the mono advance into it and centre it."""
        glyph.recalcBounds(self.font['glyf'])
        if not glyph.numberOfContours:
            return glyph
        width = glyph.xMax - glyph.xMin
        room = self.mono * 0.9
        scale = min(1, room / width) if width else 1
        coords = glyph.coordinates
        dx = (self.mono - width * scale) / 2 - glyph.xMin * scale
        for i, (x, y) in enumerate(coords):
            coords[i] = (round(x * scale + dx), y)
        glyph.recalcBounds(self.font['glyf'])
        return glyph

    def map(self, cp, name):
        self.cmap[cp] = name
        self.added[cp] = name

    def missing(self, cp):
        return cp not in self.cmap

    # --- recipes --------------------------------------------------------------------------------
    def script(self, text, scale, dy, x=0, font=None):
        """Parts drawing `text` scaled by `scale` about the baseline, then raised by dy, from x on."""
        font = font or self.heavy
        parts = []
        for c in text:
            name = self.name(c, font) or self.name(c)
            src = font if self.name(c, font) else self.font
            k = scale * self.em / src['head'].unitsPerEm
            parts.append((src, name, (k, 0, 0, k, x, dy)))
            x += src['hmtx'][name][0] * k
        return parts, x

    def figure(self, char):
        """A script glyph's source char: the minus where the font has one, else the hyphen."""
        if char == '−' and not self.has(char, self.heavy):
            return '-'
        return char

    def sup_dy(self):
        return self.cap - SCRIPT * self.cap  # its figures' top on the cap height

    def build_scripts(self):
        for table, dy in ((SUPERSCRIPTS, self.sup_dy()), (SUBSCRIPTS, -SUB_DROP * self.cap)):
            for cp, char in table.items():
                char = self.figure(char)
                if self.missing(cp) and self.has(char):
                    parts, x = self.script(char, SCRIPT, dy)
                    self.new(cp, parts, x)
        for cp, char in ((0xAA, 'a'), (0xBA, 'o')):
            if self.missing(cp) and self.has(char):
                parts, x = self.script(char, SCRIPT, self.cap - SCRIPT * self.xheight)
                self.new(cp, parts, x)

    def fraction_slash(self):
        """U+2044: the slash with half its advance, so the figures tuck in on both sides."""
        if self.missing(0x2044):
            name = self.name('/')
            adv = self.font['hmtx'][name][0]
            self.new(0x2044, [(self.font, name, (1, 0, 0, 1, -adv / 4, 0))], adv / 2)
        return self.cmap[0x2044]

    def build_fractions(self):
        slash = self.fraction_slash()
        sadv = self.font['hmtx'][slash][0]
        for cp, (num, den) in FRACTIONS.items():
            if not self.missing(cp) or not self.has(num + den + '/'):
                continue
            height = self.cap if num.isdigit() else self.xheight  # the numerator's top on the cap height
            dy = self.cap - SCRIPT * height
            parts, x = self.script(num, SCRIPT, dy)
            if self.mono:  # no room for three advances: numerator left, denominator right, the slash between
                parts, _ = self.script(num, SCRIPT, dy)
                sb = self.box(self.font, slash)
                mid = (sb[0] + sb[2]) / 2
                parts.append((self.font, slash, (0.8, 0, 0, 1, self.mono / 2 - 0.8 * mid, 0)))
                width = sum(self.advance(c, self.heavy) for c in den) * SCRIPT
                more, _ = self.script(den, SCRIPT, 0, self.mono - width)
                self.new(cp, parts + more, self.mono)
                continue
            parts.append((self.font, slash, (1, 0, 0, 1, x, 0)))
            x += sadv
            more, x = self.script(den, SCRIPT, 0, x)
            self.new(cp, parts + more, x)

    def row(self, text, x=0):
        parts = []
        for c in text:
            name = self.name(c)
            parts.append((self.font, name, (1, 0, 0, 1, x, 0)))
            x += self.font['hmtx'][name][0]
        return parts, x

    def build_rows(self):
        for table in (ROMAN, ROWS):
            for cp, text in table.items():
                if self.missing(cp) and self.has(text):
                    if len(text) == 1:
                        self.map(cp, self.name(text))
                    else:
                        parts, x = self.row(text)
                        self.new(cp, parts, x)

    def build_aliases(self):
        for cp, char in ALIASES.items():
            if self.missing(cp) and ord(char) in self.own:
                self.map(cp, self.name(char))

    def build_spaces(self):
        widths = dict((cp, share * self.em) for cp, share in SPACES.items())
        widths[0x2007] = self.advance('0')
        widths[0x2008] = self.advance('.')
        for cp, width in widths.items():
            if self.missing(cp):
                self.new(cp, [], self.mono or width)

    def build_marks(self):
        f = self.font
        quote = self.name("'")
        if quote and self.missing(0x2032):
            b = self.box(f, quote)
            slant = 0.3
            adv = f['hmtx'][quote][0]
            shear = (1, 0, slant, 1, -slant * b[1] - slant * (b[3] - b[1]) / 3, 0)
            mirror = (1, 0, -slant, 1, slant * b[1] + slant * (b[3] - b[1]) * 2 / 3, 0)
            step = (b[2] - b[0]) * 1.7
            for cp, n, t in ((0x2032, 1, shear), (0x2033, 2, shear), (0x2034, 3, shear), (0x2035, 1, mirror)):
                if self.missing(cp):
                    parts = [(f, quote, t[:4] + (t[4] + i * step, 0)) for i in range(n)]
                    self.new(cp, parts, adv + (n - 1) * step)
        for cp, char in ((0x201B, '’'), (0x201F, '”')):
            if self.missing(cp) and self.has(char):
                name = self.name(char)
                adv = f['hmtx'][name][0]
                self.new(cp, [(f, name, (-1, 0, 0, 1, adv, 0))], adv)
        if self.missing(0x2012):  # figure dash: the en dash as wide as a figure
            name = self.name('–')
            k = self.advance('0') / f['hmtx'][name][0]
            self.new(0x2012, [(f, name, (k, 0, 0, 1, 0, 0))], self.advance('0'))
        if self.missing(0x2213) and self.has('\xb1'):  # ∓: ± upside down
            name = self.name('\xb1')
            b = self.box(f, name)
            self.new(0x2213, [(f, name, (1, 0, 0, -1, 0, b[1] + b[3]))], f['hmtx'][name][0])
        if self.missing(0xB5) and self.has('u'):  # µ: u with its left stem down to the descender
            b = self.box(f, self.name('u'))
            depth = self.box(f, self.name('p'))[1]
            self.new(0xB5, [(f, self.name('u'), (1, 0, 0, 1, 0, 0)),
                            ('rect', b[0], depth, b[0] + self.stem, self.xheight / 2)], self.advance('u'))
        eq = self.name('=')
        if eq:
            b = self.box(f, eq)
            mid = (b[1] + b[3]) / 2
            t = self.stroke
            if self.missing(0xAC):  # ¬: the bar of = with a hook down at its end
                self.new(0xAC, [('rect', b[0], mid + t / 2, b[2], mid - t / 2),
                                ('rect', b[2] - self.stem, mid + t / 2, b[2], mid - (b[3] - b[1]) / 2 - t / 2)],
                         f['hmtx'][eq][0])
            if self.missing(0x2261):  # ≡: three bars of =, spaced as its two
                gap = (b[3] - b[1] - t)
                self.new(0x2261, [('rect', b[0], mid + k * gap - t / 2, b[2], mid + k * gap + t / 2) for k in (-1, 0, 1)],
                         f['hmtx'][eq][0])

    def build_arrow_pairs(self):
        f = self.font
        for cp, upper, lower in ((0x21C4, '→', '←'), (0x21C6, '←', '→')):
            if self.missing(cp) and self.has(upper + lower):
                parts = []
                for char, sign in ((upper, 1), (lower, -1)):
                    name = self.name(char)
                    b = self.box(f, name)
                    mid = (b[1] + b[3]) / 2
                    h = b[3] - b[1]
                    parts.append((f, name, (1, 0, 0, 0.6, 0, mid - 0.6 * mid + sign * 0.36 * h)))
                self.new(cp, parts, f['hmtx'][self.name(upper)][0])

    def build_letterlike(self):
        f = self.font
        if self.missing(0x2116) and self.has('No'):  # №: N, a raised o and a bar under it
            parts, x = self.row('N')
            dy = self.cap - SCRIPT * self.xheight
            more, x2 = self.script('o', SCRIPT, dy, x)
            bar = ('rect', x + (x2 - x) * 0.12, dy - self.stroke * 1.6, x2 - (x2 - x) * 0.12, dy - self.stroke * 0.8)
            self.new(0x2116, parts + more + [bar], x2)
        if self.missing(0x2120) and self.has('SM'):  # ℠: as ™, S M at its size
            tm = self.name('™')
            if tm:
                b = self.box(f, tm)
                k = (b[3] - b[1]) / self.cap
                parts, x = self.script('SM', k, b[1], b[0], self.heavy)
                self.new(0x2120, parts, x + f['hmtx'][tm][0] - b[2])

    def build_barred(self):
        f = self.font
        for cp, (char, bars) in BARRED.items():
            if not self.missing(cp) or not self.has(char):
                continue
            name = self.name(char)
            x0, y0, x1, y1 = self.box(f, name)
            w = x1 - x0
            parts = [(f, name, (1, 0, 0, 1, 0, 0))]
            for kind, a, b, c in bars:
                if kind == 'h':
                    y = b * self.cap
                    parts.append(('rect', x0 + a * w, y - self.stroke / 2, x0 + c * w, y + self.stroke / 2))
                else:
                    x = x0 + a * w
                    parts.append(('rect', x - self.stem * 0.35, b * self.cap, x + self.stem * 0.35, c * self.cap))
            self.new(cp, parts, f['hmtx'][name][0])
        if self.missing(0x20AB) and self.has('đ'):  # ₫: đ with a bar under it
            name = self.name('đ')
            x0, y0, x1, y1 = self.box(f, name)
            y = -0.2 * self.cap
            self.new(0x20AB, [(f, name, (1, 0, 0, 1, 0, 0)), ('rect', x0, y - self.stroke, x1, y)], f['hmtx'][name][0])

    def build_accented(self):
        """A letter + an accent above, the accent taken from another letter that has it (same case)."""
        decomp = {}
        for cp in self.own:
            d = unicodedata.decomposition(chr(cp)).split()
            if len(d) == 2 and not d[0].startswith('<'):
                decomp.setdefault(int(d[1], 16), []).append((cp, int(d[0], 16)))
        for cp in list(WANTED_ACCENTED):
            if not self.missing(cp):
                continue
            d = unicodedata.decomposition(chr(cp)).split()
            if len(d) != 2 or d[0].startswith('<'):
                continue
            base, mark = int(d[0], 16), int(d[1], 16)
            if base == ord('i'):
                base = 0x131  # dotless i
            if base not in self.cmap:
                continue
            upper = chr(base).isupper()
            for donor, donor_base in decomp.get(mark, []):
                if chr(donor_base).isupper() != upper or donor_base not in self.cmap or chr(donor_base) in 'ijJ':
                    continue
                accent = self.accent_of(donor, donor_base)
                if not accent:
                    continue
                bb = self.box(self.font, self.cmap[base])
                db = self.box(self.font, self.cmap[donor_base])
                dx = (bb[0] + bb[2]) / 2 - (db[0] + db[2]) / 2
                pen_parts = [(self.font, self.cmap[base], (1, 0, 0, 1, 0, 0)), ('contours', accent, dx)]
                self.new_with_contours(cp, pen_parts, self.font['hmtx'][self.cmap[base]][0])
                break

    def accent_of(self, donor, donor_base):
        """The contours of a precomposed letter above its base letter: its accent."""
        rec = DecomposingRecordingPen(self.font.getGlyphSet())
        self.font.getGlyphSet()[self.cmap[donor]].draw(rec)
        top = self.box(self.font, self.cmap[donor_base])[3]
        contours, cur = [], []
        for op, args in rec.value:
            cur.append((op, args))
            if op in ('closePath', 'endPath'):
                ys = [p[1] for _, a in cur for p in a]
                if ys and min(ys) > top:
                    contours.append(cur)
                cur = []
        return contours

    def new_with_contours(self, cp, parts, advance):
        rest = [p for p in parts if p[0] != 'contours']
        name = self.new(cp, rest, advance)
        glyph = self.font['glyf'][name]
        pen = TTGlyphPen(None)
        glyph.draw(pen, self.font['glyf'])
        for p in parts:
            if p[0] == 'contours':
                out = TransformPen(pen, (1, 0, 0, 1, p[2], 0))
                for contour in p[1]:
                    for op, args in contour:
                        getattr(out, op)(*args)
        new = pen.glyph()
        new.program = ttProgram.Program()
        new.program.fromBytecode(b'')
        new = self.fit_cell(new)
        if self.mono:
            new = self.fit_mono(new)
        self.font['glyf'][name] = new
        new.recalcBounds(self.font['glyf'])
        self.font['hmtx'][name] = (self.font['hmtx'][name][0], new.xMin)

    def take(self, wanted):
        """What is still missing, from the first source that has it, scaled to the cap height."""
        for source in self.sources:
            scmap = source.getBestCmap()
            cap = source['OS/2'].sCapHeight
            k = self.cap / cap
            for cp in sorted(wanted):
                if self.missing(cp) and cp in scmap:
                    name = scmap[cp]
                    self.new(cp, [(source, name, (k, 0, 0, k, 0, 0))], source['hmtx'][name][0] * k)

    def run(self, wanted):
        self.build_aliases()
        self.build_spaces()
        self.build_scripts()
        self.build_fractions()
        self.build_rows()
        self.build_marks()
        self.build_arrow_pairs()
        self.build_letterlike()
        self.build_barred()
        self.build_accented()
        self.take(wanted)
        self.build_arrow_pairs()  # from arrows taken just now (the mono font)
        for table in self.font['cmap'].tables:
            if table.isUnicode():
                table.cmap.update({cp: g for cp, g in self.added.items() if table.format != 4 or cp <= 0xFFFF})
        self.font['maxp'].numGlyphs = len(self.font.getGlyphOrder())
        return self.added


def _r(a, b):
    return list(range(a, b + 1))


# the characters every skin font has: what a title, plot, audio or video detail, rating or weather
# text plausibly holds (the static font tests check them)
WANTED = (_r(0x20, 0x7E) + _r(0xA0, 0xFF) + _r(0x100, 0x17F)
          + [0x1A0, 0x1A1, 0x1AF, 0x1B0, 0x218, 0x219, 0x21A, 0x21B, 0x1E9E, 0xFB01, 0xFB02]
          + [0x2002, 0x2003, 0x2007, 0x2008, 0x2009, 0x200A] + _r(0x2010, 0x2022) + [0x2024, 0x2025, 0x2026, 0x2027,
             0x202F, 0x2030, 0x2032, 0x2033, 0x2034, 0x2035, 0x2039, 0x203A, 0x203C, 0x203D, 0x2044, 0x2047, 0x2048,
             0x2049, 0x205F]
          + [0x2070, 0x2071] + _r(0x2074, 0x207F) + _r(0x2080, 0x208E)
          + [0x20A1, 0x20A3, 0x20A4, 0x20A6, 0x20A8, 0x20A9, 0x20AA, 0x20AB, 0x20AC, 0x20AD, 0x20AE, 0x20B1, 0x20B2,
             0x20B4, 0x20B5, 0x20B8, 0x20B9, 0x20BA, 0x20BC, 0x20BD, 0x20BE, 0x20BF]
          + [0x2103, 0x2105, 0x2109, 0x2113, 0x2116, 0x2117, 0x2120, 0x2122, 0x2126, 0x212E]
          + _r(0x2150, 0x215F) + [0x2189] + _r(0x2160, 0x216F) + _r(0x2170, 0x217F)
          + [0x2202, 0x2206, 0x220F, 0x2211, 0x2212, 0x2213, 0x2215, 0x2219, 0x221A, 0x221E, 0x222B, 0x2245, 0x2248,
             0x2260, 0x2261, 0x2264, 0x2265, 0x22C5]
          + _r(0x2669, 0x266F)
          + _r(0x2190, 0x2199) + [0x21C4, 0x21C6, 0x21D0, 0x21D2, 0x21D4, 0x27A4]
          + [0x2713, 0x2714, 0x2717, 0x2718, 0x2605, 0x2606, 0x2665, 0x2661, 0x2764, 0x2660, 0x2663, 0x2666, 0x25CF,
             0x25CB, 0x25A0, 0x25A1, 0x2690, 0x2691, 0x2600, 0x2601, 0x2602, 0x2603, 0x2614, 0x26A1, 0x2744, 0x2746])
WANTED = sorted(set(WANTED))
WANTED_ACCENTED = [cp for cp in WANTED if 0xC0 <= cp <= 0x24F or 0x1E00 <= cp <= 0x1EFF]
