"""Right on a settings row that opens or switches something does as OK (Action(Select)): the skin
settings, the profiles, and the templates Kodi clones for its own settings and an add-on's. Rows
that change a value with left and right (a spinner, a slider, a slot's option) keep that."""
from navigation import load

SELECT = 'Action(Select)'


def _rights(control):
    return [(r.get('condition'), (r.text or '').strip()) for r in control.findall('onright')]


def _rows(root):
    for c in root.iter('control'):
        if c.get('type') in ('button', 'radiobutton', 'colorbutton') and c.findall('onclick'):
            yield c


def test_skin_settings_rows_open_on_right():
    root = load('SkinSettings.xml')
    dead = []
    for c in _rows(root):
        rights = _rights(c)
        clicks = [(x.get('condition'), (x.text or '').strip()) for x in c.findall('onclick')]
        # a cycling value row: Right steps the value as OK does, or (a slot) its option
        if rights and rights != [(None, 'noop')] and not any(SELECT in v for _, v in rights):
            continue
        if not any(SELECT in v for _, v in rights):
            dead.append((c.get('id'), clicks[0][1][:60]))
    assert not dead, dead


def test_colours_opens_on_right():
    root = load('SkinSettings.xml')
    for cid in ('602', '604'):
        c = next(c for c in root.iter('control') if c.get('id') == cid)
        assert _rights(c) == [(None, SELECT)], cid


def test_osd_delay_takes_the_slider_on_right():
    """The delay row (712) takes its slider on Right as on OK, and once taken Right moves it."""
    root = load('SkinSettings.xml')
    c = next(c for c in root.iter('control') if c.get('id') == '712')
    rights = _rights(c)
    assert ('String.IsEmpty(Window.Property(nc.hp.slide))', SELECT) in rights
    assert any('osd_hide' in v for _, v in rights)
    assert (None, 'noop') not in rights


def test_kodi_setting_templates_open_on_right():
    """Button (7), check box (8) and colour (15) do as OK; spinner (9), edit (12) and slider (13)
    keep Kodi's left and right."""
    for window in ('SettingsCategory.xml', 'DialogSettings.xml', 'DialogAddonSettings.xml'):
        root = load(window)
        ids = {c.get('id'): c for c in root.iter('control')
               if c.get('id') in {'7', '8', '9', '12', '13', '15'}}
        for cid in ('7', '8', '15'):
            assert _rights(ids[cid]) == [(None, SELECT)], (window, cid)
        for cid in ('9', '12', '13'):
            assert not _rights(ids[cid]), (window, cid)


def test_profile_rows_open_on_right():
    root = load('SettingsProfile.xml')
    for cid in ('4', '5'):
        c = next(c for c in root.iter('control') if c.get('id') == cid)
        assert _rights(c) == [(None, SELECT)], cid
