"""The restart prompt after an update while Kodi runs (Custom_1181_Update.xml): the running
service, still the old script, notices the skin's version change (scripts/nightcity.py
update_seen); Timers.xml nc_update opens the dialog. Buttons only where the box can do them."""
import re

from conftest import ROOT, parse

WINDOW = ROOT / '1080i' / 'Custom_1181_Update.xml'


def _buttons():
    root = parse(WINDOW)
    group = next(c for c in root.iter('control') if c.get('id') == '1183')
    return {p.get('value'): {q.get('name'): q.get('value') for q in inc.findall('param')}
            for inc in group.findall('include') for p in inc.findall("param[@name='id']")}


def test_a_modal_dialog_on_its_buttons():
    root = parse(WINDOW)
    assert (root.get('type'), root.get('id'), root.get('modality')) == ('dialog', '1181', 'modal')
    assert root.findtext('defaultcontrol') == '1183'


def test_restart_exit_reboot_and_cancel_where_the_box_can():
    buttons = _buttons()
    assert [(b['label'], b['onclick'], b.get('visible')) for b in buttons.values()] == [
        ('$LOCALIZE[31147]', 'RestartApp', '$EXP[CanRestartApp]'),
        ('$LOCALIZE[31146]', 'Quit', None),
        ('$LOCALIZE[31144]', 'Reboot', 'System.CanReboot'),
        ('$LOCALIZE[222]', 'Dialog.Close(1181)', None),
    ]


def test_restart_only_where_kodi_comes_back():
    """System.Platform.Linux is true on Android too; Windows and macOS only quit. The quick menu
    follows the same rule."""
    base = (ROOT / '1080i' / 'Includes_Base.xml').read_text(encoding='utf-8')
    assert '<expression name="CanRestartApp">System.Platform.Linux + !System.Platform.Android</expression>' in base
    home = (ROOT / '1080i' / 'Includes_Home.xml').read_text(encoding='utf-8')
    assert '<onclick condition="$EXP[CanRestartApp]">RestartApp</onclick>' in home


def test_up_and_down_stay():
    """Up and Down lead nowhere; Left and Right wrap round the buttons (Kodi's grouplist)."""
    root = parse(WINDOW)
    group = next(c for c in root.iter('control') if c.get('id') == '1183')
    assert [group.findtext(m) for m in ('onup', 'ondown', 'onleft', 'onright')] == ['noop', 'noop', None, None]


def test_the_timer_waits_for_quiet_and_opens_it():
    timers = (ROOT / '1080i' / 'Timers.xml').read_text(encoding='utf-8')
    timer = re.search(r'<timer>\s*<name>nc_update</name>.*?</timer>', timers, re.S).group(0)
    start = re.search(r'<start reset="true">([^<]*)</start>', timer).group(1)
    for part in ('!String.IsEmpty(Window(Home).Property(nc.service))',
                 '[!String.IsEmpty(Window(Home).Property(nc.update.pending)) | String.IsEmpty(Window(Home).Property(nc.service.version))]',
                 '!System.HasActiveModalDialog', '!Window.IsVisible(extendedprogressdialog)', '!Window.IsActive(fullscreenvideo)'):
        assert part in start
    assert 'ActivateWindow(1181)' in timer


def test_the_dialog_clears_what_opened_it():
    text = WINDOW.read_text(encoding='utf-8')
    assert '<onload>ClearProperty(nc.update.pending,home)</onload>' in text
    assert ('<onload condition="String.IsEmpty(Window(Home).Property(nc.service.version))">'
            'SetProperty(nc.service.version,old,home)</onload>') in text
