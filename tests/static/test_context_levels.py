"""The levels of the context menu (DialogContextMenu.xml): Right goes into an entry, Left and Back
come back from the select dialog or the group it opened. The way back is remembered in
Window(Home), so what is left of it must not reach a dialog that has nothing to do with the menu."""
from conftest import ROOT, parse
from navigation import load

SKIN = ROOT / '1080i'
PROP = 'Window(Home).Property({})'


def _actions(el, tag):
    return [(a.get('condition') or '', a.text) for a in el.findall(tag)]


def _control(root, cid):
    return next(c for c in root.iter('control') if c.get('id') == cid)


def _timer(name):
    return next(t for t in parse(SKIN / 'Timers.xml').iter('timer') if t.findtext('name') == name)


def test_right_takes_the_entry_as_ok():
    entries = _control(load('DialogContextMenu.xml'), '996')
    free = 'String.IsEmpty({})'.format(PROP.format('nc.menu.held'))
    assert _actions(entries, 'onright') == [(free, 'SetProperty(nc.menu.held,1,home)'), (free, 'Action(Select)'),
                                            ('!' + free, 'NotifyAll(nightcity,menu_right)')]
    assert _actions(entries, 'onleft') == [('', 'Action(Back)')]


def test_right_acts_or_tells_the_service():
    """A Right the dialog does not act on, as it may still be held, goes to the service (MenuRight), which
    tells a new press from a held key."""
    root, held = load('DialogSelect.xml'), PROP.format('nc.menu.held')
    for cid in ('3', '6'):
        acts, tells = _actions(_control(root, cid), 'onright')[1:]
        assert tells[1] == 'NotifyAll(nightcity,menu_right)'
        locked = 'String.IsEmpty({})'.format(held)
        moved = acts[0].split(' | ')[1][:-1]
        assert acts[0] == '!$EXP[SelectMulti] + [{} | {}]'.format(locked, moved)
        assert tells[0] == '!$EXP[SelectMulti] + !{} + !{}'.format(locked, moved)
    for name in ('DialogContextMenu.xml', 'DialogSelect.xml'):
        assert ('!String.IsEmpty({})'.format(held), 'NotifyAll(nightcity,menu_opened)') in _actions(load(name), 'onload')


def test_a_chosen_entry_is_remembered():
    """By the entry the focus was on: an onclick runs after Kodi closed the menu. In a group's menu
    by the group, for the menu that opens again is the first one."""
    button = _control(load('DialogContextMenu.xml'), '1000')
    clicks = [text for _, text in _actions(button, 'onclick')]
    at = clicks.index('SetProperty(nc.menu.from,$INFO[Window(Home).Property(nc.menu.at)],home)')
    up = clicks.index('SetProperty(nc.menu.from,$INFO[Window(Home).Property(nc.menu.up)],home)')
    assert max(at, up) < clicks.index('ClearProperty(nc.menu.at,home)') < clicks.index('Skin.TimerStart(nc_menu_from)')


def test_both_dialogs_take_the_entry_over_once():
    for name in ('DialogContextMenu.xml', 'DialogSelect.xml'):
        loads = [text for _, text in _actions(load(name), 'onload')]
        assert 'ClearProperty(nc.menu.from,home)' in loads, name


def test_a_key_time_or_a_video_forgets_the_entry():
    timer = _timer('nc_menu_from')
    stop = timer.findtext('stop')
    assert 'Integer.IsGreaterOrEqual(Skin.TimerElapsedSecs(nc_menu_from),10)' in stop
    assert '!System.IdleTime(1)' in stop and 'Window.IsActive(fullscreenvideo)' in stop
    assert _actions(timer, 'onstop') == [('', 'ClearProperty(nc.menu.from,home)')]


def test_the_menu_opens_again_outside_the_closing_dialog():
    """Kodi runs an onunload in the closing dialog's own loop: a menu opened there keeps the add-on
    waiting for the answer of its select until the menu closes. A timer's action is queued."""
    for name in ('DialogContextMenu.xml', 'DialogSelect.xml'):
        unloads = [text for _, text in _actions(load(name), 'onunload')]
        assert 'Skin.TimerStart(nc_menu_reopen)' in unloads and 'Action(ContextMenu)' not in unloads, name
    assert 'Action(ContextMenu)' in [text for _, text in _actions(_timer('nc_menu_reopen'), 'onstart')]


def test_back_leads_to_the_menu_from_everywhere_in_the_select():
    """Left on the lists is Back, so both keys take the same way; the buttons know Back only."""
    root = load('DialogSelect.xml')
    came = '!String.IsEmpty({})'.format(PROP.format('nc.select.menu'))
    for cid in ('3', '6', '9001'):
        assert _actions(_control(root, cid), 'onback')[0] == (
            came, 'SetProperty(nc.menu.back,$INFO[Window(Home).Property(nc.select.menu)],home)'), cid
