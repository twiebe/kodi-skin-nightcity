"""The picks for a jump back in Kodi's subtitle settings (DialogSettings.xml, block 9100): only
there and while the feature is on, rows like Kodi's, between Kodi's list and the buttons."""
import sys

from conftest import ROOT, parse

sys.path.insert(0, str(ROOT / 'scripts'))
import nightcity  # noqa: E402

DIALOG = ROOT / '1080i' / 'DialogSettings.xml'


def _controls():
    return {c.get('id'): c for c in parse(DIALOG).iter('control') if c.get('id')}


def _expression():
    root = parse(ROOT / '1080i' / 'Includes_Dialogs.xml')
    return next(e.text for e in root.iter('expression') if e.get('name') == 'RewindSettingsBlock')


def test_the_block_shows_only_in_the_subtitle_settings_while_the_feature_is_on():
    expression = _expression()
    assert 'Window.IsActive(osdsubtitlesettings)' in expression
    assert '!Skin.HasSetting(nc.rewind.off)' in expression
    block = next(g for g in parse(DIALOG).iter('control')
                 if g.get('id') == '9099' and g.find("control[@id='9100']") is not None)
    assert block.findtext('visible') == '$EXP[RewindSettingsBlock]'


def test_the_rows_look_like_kodis_and_name_their_values():
    controls = _controls()
    for row, label, value, command in (('9101', '31823', 'nc.rewind.row.pick', 'rewind_pick'),
                                       ('9102', '31825', 'nc.rewind.row.over', 'rewind_over_pick')):
        el = controls[row]
        assert el.findtext('include') == 'SettingsRowLook'
        assert el.findtext('label') == '$LOCALIZE[{}]'.format(label)
        assert value in el.findtext('label2')
        assert el.findtext('onclick') == 'NotifyAll(nightcity,{})'.format(command)
        assert command in nightcity.COMMANDS


def test_down_goes_from_kodis_list_to_the_block_and_on_to_the_buttons():
    controls = _controls()
    downs = {d.get('condition'): d.text for d in controls['5'].findall('ondown')}
    assert downs == {'$EXP[RewindSettingsBlock]': '9100', '!$EXP[RewindSettingsBlock]': '9002'}
    # up wraps to the block's last row; without the block Kodi wraps inside its list as before
    ups = {u.get('condition'): u.text for u in controls['5'].findall('onup')}
    assert ups == {'$EXP[RewindSettingsBlock]': '9102'}
    assert (controls['9100'].findtext('onup'), controls['9100'].findtext('ondown')) == ('5', '9002')
    ups = {u.get('condition'): u.text for u in controls['9002'].findall('onup')}
    assert ups == {'$EXP[RewindSettingsBlock]': '9100', '!$EXP[RewindSettingsBlock]': '5'}


def test_the_dialog_fills_the_values_on_open():
    onload = [o for o in parse(DIALOG).findall('onload') if o.get('condition') == '$EXP[RewindSettingsBlock]']
    assert [o.text for o in onload] == ['NotifyAll(nightcity,rewind_dialog)']
