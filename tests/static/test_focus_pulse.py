"""Focus pulse (experiment): once the focus rests, its highlight breathes slowly between full and
about three quarters. One include (FocusPulse, Includes_Base.xml) in the fade includes of the
highlight layers, so emptying it takes the pulse out everywhere; the text never pulses because it
is never in those layers."""
import pytest

from conftest import layout_files, parse, window_files
from navigation import load
from test_focus_fade import includes, ms

TEXT_CONTROLS = ('label', 'fadelabel', 'textbox', 'button', 'togglebutton', 'radiobutton', 'edit')


def pulse():
    (anim,) = includes()['FocusPulse'].iter('animation')
    return anim


def test_pulse_is_slow_and_shallow():
    """Kodi runs a pulse forth and back and waits its delay again before each run forth
    (VisibleEffect.cpp), so one breath is two times plus the delay: about 2 to 2.5 s, never a
    blink. The delay also lets the fade in finish first."""
    anim = pulse()
    assert anim.get('effect') == 'fade' and anim.get('pulse') == 'true' and anim.text == 'Conditional'
    assert anim.get('start') == '100' and 70 <= int(anim.get('end')) <= 80
    period = 2 * ms(anim.get('time')) + ms(anim.get('delay'))
    assert 2000 <= period <= 2500
    assert ms(anim.get('delay')) >= ms('FocusFadeIn')


def test_pulse_rests_while_keys_move_or_video_plays():
    """No pulse while a key is held or a list scrolls (any key resets the idle time), under a
    playing video, or under the screensaver's dim, so Kodi can stop drawing."""
    cond = pulse().get('condition')
    for part in ('$PARAM[focused]', 'System.IdleTime(1)', '!Player.HasVideo', '!System.ScreenSaverActive'):
        assert part in cond, part


def test_one_include_in_the_highlight_layers():
    defs = includes()
    for name in ('FocusFade', 'FocusFadeFill', 'FocusFadeLayer'):
        used = [i for i in defs[name].iter('include') if (i.get('content') or i.text) == 'FocusPulse']
        assert len(used) == 1, name
    for name in ('FocusFadeVisible', 'FocusFadeTextIn', 'FocusFadeTextOut'):
        assert not [i for i in defs[name].iter('include') if (i.get('content') or i.text) == 'FocusPulse'], name


@pytest.mark.parametrize('name', [p.name for p in window_files()])
def test_text_never_pulses(name):
    """A focus pulse on a text control only on a twin, whose text is not drawn. (The tour's and
    the startup's pulses are older and draw no focus.)"""
    for control in load(name).iter('control'):
        if control.get('type') not in TEXT_CONTROLS:
            continue
        if any(a.get('pulse') == 'true' and 'System.IdleTime' in (a.get('condition') or '') for a in control.findall('animation')):
            assert control.findtext('enable') == 'false', (name, control.get('id'))
            assert control.findtext('disabledcolor') == 'clear', (name, control.get('id'))
