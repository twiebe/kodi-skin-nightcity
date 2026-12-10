"""The picks for a jump back in Kodi's subtitle settings (DialogSettings.xml, block 9100): only
there and while the feature is on, rows like Kodi's, right under Kodi's list, before the buttons."""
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


def _flow():
    return next(g for g in parse(DIALOG).iter('control') if g.get('id') == '9098')


def test_the_block_follows_the_end_of_kodis_list():
    """Kodi's list and the block in one vertical grouplist: the block starts where Kodi's rows
    end, however many Kodi adds (CoreELEC's five bitmap subtitle rows put Kodi's last rows under a
    block at a fixed place)."""
    flow = _flow()
    assert flow.get('type') == 'grouplist' and flow.findtext('orientation') in (None, 'vertical')
    assert [c.get('id') for c in flow.findall('control')] == ['5', '9099']
    for child in flow.findall('control'):
        assert child.find('top') is None and child.find('left') is None, child.get('id')
    # a grouplist in a grouplist is as high as its rows up to its own height: list 5 never
    # higher than the flow, or the flow would hide its last rows
    assert int(_controls()['5'].findtext('height')) <= int(flow.findtext('height'))
    assert int(_controls()['9099'].findtext('height')) == 21 + int(_controls()['9100'].findtext('height'))


def test_the_flow_ends_above_the_help():
    """The flow ends above the help of the block's rows (up to four lines) and Kodi's own."""
    flow = _flow()
    bottom = int(flow.findtext('top')) + int(flow.findtext('height'))
    helps = [c for c in parse(DIALOG).iter('control') if c.get('type') == 'label'
             and (c.get('id') == '6' or c.findtext('label') == '$VAR[RewindSettingsHelp]')]
    assert len(helps) == 2
    assert all(bottom <= int(h.findtext('top')) for h in helps)


def test_down_goes_from_kodis_list_to_the_block_and_on_to_the_buttons():
    """The flow sets its children's up and down (list 5 to the block, the block to the flow's
    down); Kodi moves past the hidden block by the block's own down, so the other settings dialogs
    still go from their list to the buttons."""
    controls, flow = _controls(), _flow()
    assert controls['5'].find('onup') is None and controls['5'].find('ondown') is None
    assert [d.text for d in flow.findall('ondown')] == ['9002']
    # up wraps to the block's last row; without the block the navigation is list 5 itself, which
    # Kodi takes as wrapping inside its list as before
    ups = [(u.get('condition'), u.text) for u in flow.findall('onup')]
    assert ups == [('$EXP[RewindSettingsBlock]', '9102'), (None, '5')]
    assert controls['9099'].findtext('defaultcontrol') == '9100'
    assert (controls['9100'].findtext('onup'), controls['9100'].findtext('ondown')) == ('5', '9002')
    ups = {u.get('condition'): u.text for u in controls['9002'].findall('onup')}
    assert ups == {'$EXP[RewindSettingsBlock]': '9100', '!$EXP[RewindSettingsBlock]': '5'}


def test_the_dialog_fills_the_values_on_open():
    onload = [o for o in parse(DIALOG).findall('onload') if o.get('condition') == '$EXP[RewindSettingsBlock]']
    assert [o.text for o in onload] == ['NotifyAll(nightcity,rewind_dialog)']
