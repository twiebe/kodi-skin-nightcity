"""A row of Home that waits for its loader (RowBox wait) keeps its list hidden until the loader
has items: a move onto it while it loads found nothing to focus and went on to the next row. The
row's loading card (RowLoadingCard) takes the focus instead and the service hands it to the row
once its cards are in (row_wait)."""
import re

from navigation import load

WAITING = re.compile(r'Integer\.IsGreater\(Container\((\d+)\)\.NumItems,0\)')
PAGES = {'nc.home.slot4': 'custom', 'nc.home.slot4.path': 'plugin://x/'}
CUSTOM = {'9204'}  # the custom rows of PAGES (keep): the other rows of Home are none


def _rows(window):
    """(group, list, loader) of the rows whose list waits for an off-screen loader."""
    for group in window.iter('control'):
        if group.get('type') != 'group':
            continue
        for row in group.findall('control'):
            visible = row.findtext('visible') or ''
            m = WAITING.search(visible)
            if row.get('type') == 'list' and row.get('id') and m and m.group(1) != row.get('id'):
                yield group, row, m.group(1)


def _card(group, row):
    for el in group.iter('control'):
        if el.get('type') == 'button' and el.get('id') == row.get('id') + '9':
            return el
    return None


def test_waiting_rows_have_a_loading_card_that_hands_the_focus_on():
    window = load('Home.xml', PAGES)
    rows = list(_rows(window))
    assert len(rows) >= 8 and any(row.get('id') == '9204' for _, row, _ in rows)
    for group, row, loader in rows:
        card = _card(group, row)
        cid, rid = row.get('id') + '9', row.get('id')
        assert card is not None, rid
        keep = 'true' if rid in CUSTOM else 'false'
        assert [e.text for e in card.findall('onfocus')] == ['NotifyAll(nightcity,row_wait:{}:{}:{}:{})'.format(cid, rid, loader, keep)], rid
        assert [e.text for e in card.findall('onup')] == [e.text for e in row.findall('onup')], rid
        assert [e.text for e in card.findall('ondown')] == [e.text for e in row.findall('ondown')], rid
        # the row stays while its card has the focus, the card while it has it
        assert 'Control.HasFocus({})'.format(cid) in group.findtext('visible'), rid
        holder = next(g for g in group.iter('control') if card in list(g))
        assert 'Control.HasFocus({})'.format(cid) in holder.findtext('visible'), rid


def test_control_ids_of_home_are_unique():
    window = load('Home.xml', PAGES)
    ids = [c.get('id') for c in window.iter('control') if c.get('id')]
    cards = [i for i in ids if len(i) == 5 and i.endswith('9')]
    assert cards and len(set(cards)) == len(cards)
    assert not set(cards) & (set(ids) - set(cards))
