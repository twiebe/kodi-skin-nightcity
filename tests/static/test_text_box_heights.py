"""A text box holds its last line whole: dots under Arabic letters and Thai vowels too.

Kodi (CGUITextBox, 21 and 22 alike) shows height / line height lines and clips at the box's bottom.
The first baseline is as deep as the font's bounding box is high, more than its ascender, so a box of
a whole number of lines cuts off what hangs deep under its last baseline. Kodi also draws the line
after the last one, clipped: a box too high shows the tops of that line's letters."""
import math

import pytest
from fontTools.ttLib import TTFont

from conftest import ROOT, layout_files, parse, px
from test_confuse_look import font_defs, skin_twin

LINES = {'LookHeroPlotHeight': 3, 'LookPlot3Height': 3, 'LookPlot4Height': 4, 'LookPlot5Height': 5, 'LookPlot10Height': 10}
LOWEST = 0.395  # em under the baseline: the dots of an Arabic yeh; Thai vowels and Hebrew points 0.32
HIGHEST = 0.864  # em above it: an Arabic alef with hamza
# only the skin's own strings, in languages that have nothing that deep; Kodi's yes/no dialog, whose
# text scrolls; the system info, which never fills its box
OTHERS = {('Custom_1120_Onboarding.xml', '520'), ('Custom_1180_News.xml', '666'), ('Custom_1181_Update.xml', '90'),
          ('Includes_Onboarding.xml', '64'), ('Includes_Settings.xml', '120'), ('DialogConfirm.xml', '190'),
          ('Includes_Home.xml', '268'), ('SettingsSystemInfo.xml', '800'),
          ('Includes_Tv.xml', '$PARAM[height]')}  # a channel's name, centred


def metrics(name, cache={}):
    """Size, line height and the depth of the first baseline under the box's top, in px. The hybrid
    fonts have the metrics of their skin twins."""
    if name not in cache:
        filename, size = font_defs(ROOT)[name]
        font = TTFont(ROOT / 'fonts' / skin_twin(filename))
        head, hhea = font['head'], font['hhea']
        em = size / head.unitsPerEm
        cache[name] = (size, (hhea.ascent - hhea.descent + hhea.lineGap) * em,
                       math.floor(max(head.yMax, hhea.ascent) * em + 1))
    return cache[name]


def needed(font, lines):
    size, line, base = metrics(font)
    return round((lines - 1) * line + base + LOWEST * size)


def boxes():
    for path in layout_files():
        for c in parse(path).iter('control'):
            height = c.findtext('height')
            if c.get('type') != 'textbox' or height in (None, 'auto', '$PARAM[plotheight]') or (path.name, height) in OTHERS:
                continue
            yield pytest.param(c.findtext('font'), px(height), id='{}-{}-{}'.format(path.name, c.get('id') or c.findtext('top'), height))


@pytest.mark.parametrize('font, height', boxes())
def test_the_last_line_of_a_text_box_is_whole(font, height):
    """The last line Kodi draws from its top to its baseline is not cut below it."""
    _, line, base = metrics(font)
    lines = max(int(height / line), int((height - base) / line) + 1)
    assert height >= needed(font, lines)


@pytest.mark.parametrize('name, lines', LINES.items())
def test_a_plot_box_shows_its_lines_and_no_more(name, lines):
    size, line, base = metrics('font_body')
    height = px(name)
    assert height == needed('font_body', lines)
    assert int(height / line) == lines  # HasNext (the ... behind a longer plot) counts these
    assert height < lines * line + base - HIGHEST * size  # the line after them starts below


def test_the_plots_take_their_height_from_the_constants():
    found = [c.findtext('height') for p in layout_files() for c in parse(p).iter('control')
             if c.get('type') == 'textbox' and c.findtext('font') == 'font_body' and 'plot' in (c.findtext('label') or '').lower()]
    assert found and set(found) <= set(LINES) | {'$PARAM[plotheight]'}
    defaults = [p.get('default') for p in parse(ROOT / '1080i' / 'Includes_Home.xml').iter('param')
                if p.get('name') == 'plotheight' and p.get('default')]
    assert defaults == ['LookPlot3Height']
