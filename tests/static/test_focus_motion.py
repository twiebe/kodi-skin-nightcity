"""How focus moves on cards and spotlight buttons: no frame of a stale state in between."""
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[2]


def _include(name, file):
    text = (ROOT / '1080i' / file).read_text()
    return re.search(r'<include name="{}">(.*?)\n    </include>'.format(name), text, re.S).group(1)


def test_card_zoom_runs_on_each_focus_of_a_list_card():
    """A Conditional zoom on Control.HasFocus(list) ran only for a card whose focused layout was
    new: one the list had been on came back at full size at once, frame and glow with it."""
    card = _include('CutCard', 'Includes_Base.xml')
    assert '<param name="zoom" default="Focus"/>' in card
    zooms = re.findall(r'<animation effect="zoom"[^>]*>([^<]*)</animation>', card)
    assert zooms == ['$PARAM[zoom]', '$PARAM[zoom]'], zooms
    # a card outside a list: Kodi focuses no layout there
    empty = _include('RowLoadingCard', 'Includes_Home.xml')
    assert re.search(r'<include content="CutCard">.*?<param name="zoom" value="Conditional"/>', empty, re.S)


def test_spotlight_pills_hide_by_fade_not_visibility():
    """An auto-width button hidden by <visible> is laid out again only once it shows: the fill
    came up for a frame with the size and text place of its last showing (none after a start)."""
    pill = _include('SpotlightPill', 'Includes_Home.xml')
    for visible in re.findall(r'<visible>(.*?)</visible>', pill):
        assert 'HasFocus' not in visible, visible
    for layer, cond in (('SpotlightPillPlate', 'Control.HasFocus'), ('SpotlightPillFill', '!Control.HasFocus')):
        body = _include(layer, 'Includes_Home.xml')
        assert re.search(r'<animation effect="fade" start="100" end="0" time="0"(?: reversible="false")? condition="{}\(\$PARAM\[button\]\)">Conditional</animation>'.format(re.escape(cond)), body), layer
    pills = _include('SpotlightPills', 'Includes_Home.xml')
    plates, glows, fills = re.findall(r'<control type="grouplist">(.*?)</control>', pills, re.S)
    strip = lambda g: re.sub(r'\s*<param name="(layer|color|textcolor)" value="[^"]*"/>|\s*<include>SpotlightMore</include>', '', g)
    # the same pills in both layers, so each fill stands on its plate
    assert strip(plates) == strip(glows) == strip(fills)
