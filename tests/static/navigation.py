"""Remote-control reachability for skin windows.

Kodi has no spatial navigation: a control is reachable only through explicit onup/ondown/onleft/
onright actions, its grouplist neighbours, or the window's defaultcontrol/menucontrol. This module
expands includes (params, defaults, <nested/>) and walks those links like a D-pad would.
"""
import functools
import re
import xml.etree.ElementTree as ET

from conftest import ROOT

LAYOUT = ROOT / '1080i'
FOCUSABLE = {'button', 'radiobutton', 'togglebutton', 'list', 'panel', 'wraplist', 'fixedlist', 'edit',
             'spincontrol', 'spincontrolex', 'slider', 'sliderex', 'colorbutton', 'scrollbar', 'epggrid'}
DIRS = ('onup', 'ondown', 'onleft', 'onright')
PARAM = re.compile(r'\$PARAM\[([^\]]+)\]')
SETFOCUS = re.compile(r'SetFocus\((\d+)[,)]')
ATOM = re.compile(r'[A-Za-z][\w.]*(?:\((?:[^()]|\([^()]*\))*\))?')
SKIN_STRING = re.compile(r'String\.(IsEqual|IsEmpty)\((Skin\.String|Window(?:\(Home\))?\.Property)\(([^)]+)\)(?:,([^)]*))?\)$')
# the library has titles of a kind: in `skin` as 'Library.HasContent(movies)', true when missing
LIBRARY = re.compile(r'Library\.HasContent\(\w+\)$')
# the colour scheme, the default one when missing
COLOUR_SCHEME = re.compile(r'String\.IsEqual\(Skin\.CurrentColourTheme,(\w+)\)$')
# live TV in the player: in `skin` by the condition itself, false when missing
LIVE = {'VideoPlayer.Content(livetv)', 'PVR.CanRecordPlayingChannel', 'PVR.IsPlayingRadio', 'Player.SeekEnabled',
        'Player.PauseEnabled'}


def _atom(text, skin):
    if text in ('true', 'false'):
        return text == 'true'
    m = SKIN_STRING.match(text)
    if m:
        key = m.group(3) if m.group(2) == 'Skin.String' else '{}({})'.format(m.group(2), m.group(3))
        value = skin.get(key, '')
        return value == '' if m.group(1) == 'IsEmpty' else value.lower() == (m.group(4) or '').lower()
    m = re.match(r'Skin\.HasSetting\(([^)]+)\)$', text)
    if m:
        return bool(skin.get(m.group(1)))
    if LIBRARY.match(text):
        return skin.get(text, True)
    if text in LIVE:
        return bool(skin.get(text))
    m = COLOUR_SCHEME.match(text)
    if m:
        return skin.get('Skin.CurrentColourTheme', 'SKINDEFAULT') == m.group(1)
    raise ValueError('cannot evaluate include condition ' + text)


def evaluate(condition, skin):
    """Value of an include condition for the skin settings in `skin` (Skin.String and
    Skin.HasSetting names to values, 'Window.Property(name)' or 'Window(Home).Property(name)' for
    properties, missing ones empty; 'Library.HasContent(movies)' and the like, missing ones true):
    Kodi builds a window with the includes whose condition holds when it loads it."""
    needed = _needed(condition)
    return _evaluate(condition, tuple(sorted((k, v) for k, v in skin.items() if k in needed)))


@functools.lru_cache(maxsize=None)
def _needed(condition):
    """Names of the skin settings `condition` reads: only they decide its value."""
    names = set()
    for m in ATOM.finditer(condition):
        s, h = SKIN_STRING.match(m.group(0)), re.match(r'Skin\.HasSetting\(([^)]+)\)$', m.group(0))
        if s:
            names.add(s.group(3) if s.group(2) == 'Skin.String' else '{}({})'.format(s.group(2), s.group(3)))
        elif h:
            names.add(h.group(1))
        elif LIBRARY.match(m.group(0)) or m.group(0) in LIVE:
            names.add(m.group(0))
        elif COLOUR_SCHEME.match(m.group(0)):
            names.add('Skin.CurrentColourTheme')
    return names


@functools.lru_cache(maxsize=None)
def _evaluate(condition, items):
    skin = dict(items)
    expr, pos = [], 0
    for m in ATOM.finditer(condition):
        expr.append(condition[pos:m.start()])
        expr.append(' {} '.format(_atom(m.group(0), skin)))
        pos = m.end()
    expr.append(condition[pos:])
    text = ''.join(expr).replace('[', '(').replace(']', ')').replace('+', ' and ').replace('|', ' or ').replace('!', ' not ')
    return bool(eval(text, {}))


def _definitions(layout=LAYOUT):
    """Include definitions of `layout`; parsed once per state of its Includes files (a window built
    for several skin settings would otherwise parse them for each build)."""
    return _parsed(layout, tuple((p.name, p.stat().st_mtime_ns, p.stat().st_size) for p in sorted(layout.glob('Includes*.xml'))))


@functools.lru_cache(maxsize=None)
def _parsed(layout, stamp):
    defs = {}
    for path in layout.glob('Includes*.xml'):
        for el in ET.parse(path).getroot():
            if el.tag == 'include' and el.get('name'):
                defs[el.get('name')] = el
    return defs


def _subst(text, params):
    if text is None or '$PARAM[' not in text:
        return text
    return PARAM.sub(lambda m: params.get(m.group(1), ''), text)


def _expand(el, params, defs, skin):
    out = []
    for child in el:
        if child.tag == 'include' and not child.get('name'):
            if child.get('condition') and not evaluate(_subst(child.get('condition'), params), skin):
                continue
            name = _subst(child.get('content') or (child.text or '').strip(), params)
            if name not in defs and '$PARAM[' in name:
                continue  # the caller names it (_KeepParams)
            definition = defs[name]
            body = definition.find('definition')
            values = dict(params) if body is None else {}
            for p in definition.findall('param'):
                if p.get('default') is not None:
                    values[p.get('name')] = _subst(p.get('default'), params)
            for p in child.findall('param'):
                values[p.get('name')] = _subst(p.get('value') if p.get('value') is not None else p.text or '', params)
            holder = ET.Element('nested')
            for k in child:
                if k.tag != 'param':
                    holder.append(k)
            nested = _expand(holder, params, defs, skin)
            for c in _expand(body if body is not None else definition, values, defs, skin):
                if c.tag == 'param':
                    continue
                if c.tag == 'nested':
                    out.extend(nested)
                    continue
                if c.find('.//nested') is not None:
                    _fill(c, nested)
                out.append(c)
        else:
            node = ET.Element(child.tag, {k: _subst(v, params) for k, v in child.attrib.items()})
            node.text = _subst(child.text, params)
            node.extend(_expand(child, params, defs, skin))
            out.append(node)
    return out


def _fill(el, nested):
    for i, k in enumerate(list(el)):
        if k.tag == 'nested':
            el.remove(k)
            for j, n in enumerate(nested):
                el.insert(i + j, n)
        else:
            _fill(k, nested)


def with_look(el, layout=LAYOUT):
    """A copy of `el` (an include definition or a whole file) with its Look* includes replaced by
    their content, as Kodi builds them. The $PARAM of `el` itself stay as they are: a test reads a
    building block with its look, wherever that lives."""
    defs = _definitions(layout)
    node = ET.Element(el.tag, el.attrib)
    node.text, node.tail = el.text, el.tail
    for child in el:
        name = (child.get('content') or (child.text or '').strip()) if child.tag == 'include' and not child.get('name') else ''
        if name.startswith('Look'):
            holder = ET.Element('holder')
            holder.append(child)
            node.extend(_expand(holder, _KeepParams(), defs, {}))
        else:
            node.append(with_look(child, layout))
    return node


class _KeepParams(dict):
    """Params for _expand that leave every $PARAM as it is."""

    def get(self, key, default=None):
        return '$PARAM[{}]'.format(key)


def load(name, skin=None, layout=LAYOUT):
    """The window as Kodi builds it for the skin settings in `skin` (default: none set), from the
    1080i folder `layout` (default: this checkout's)."""
    root = ET.parse(layout / name).getroot()
    window = ET.Element(root.tag, root.attrib)
    window.extend(_expand(root, {}, _definitions(layout), skin or {}))
    return window


def analyze(name, skin=None):
    window = load(name, skin)
    parent, controls = {}, {}

    def walk(el, par):
        for c in el.findall('control'):
            if c.get('id'):
                controls[c.get('id')] = c
            parent[c] = par
            walk(c, c)
    walk(window.find('controls'), None)

    def target(text):
        # SetFocus(id[,position,absolute]) moves like a plain id
        m = SETFOCUS.match(text)
        return m.group(1) if m else text

    def actions(c):
        return {d: [target((e.text or '').strip()) for e in c.findall(d)] for d in DIRS}

    def focusable(c):
        # an empty grouplist is filled by Kodi at runtime (settings), so it takes focus itself;
        # a disabled control (frame text in a tab chain) never takes focus
        if (c.findtext('enable') or '').strip() == 'false':
            return False
        return c.get('type') in FOCUSABLE or (c.get('type') == 'grouplist' and c.find('control') is None)

    def slot_actions(c):
        """Kodi's CGUIControlGroupList::AddControl: every direct child of a grouplist gets the
        id of its neighbour on the grouplist axis (the grouplist's own action at the ends) unless
        it has one; a control inside a group in the grouplist gets nothing from it."""
        a = actions(c)
        p = parent[c]
        if p is None or p.get('type') != 'grouplist':
            return a
        vertical = (p.findtext('orientation') or 'vertical').strip() == 'vertical'
        siblings = p.findall('control')
        i = siblings.index(c)
        pa = actions(p)
        before, after = ('onup', 'ondown') if vertical else ('onleft', 'onright')
        # a neighbour without id gives navigation 0, where Kodi stops
        a[before] = [siblings[i - 1].get('id') or '0'] if i > 0 else pa[before]
        a[after] = [siblings[i + 1].get('id') or '0'] if i < len(siblings) - 1 else pa[after]
        for d in (('onleft', 'onright') if vertical else ('onup', 'ondown')):
            a[d] = a[d] or pa[d]
        return a

    links = {cid: slot_actions(c) for cid, c in controls.items()}

    def first_focusable(c):
        """CGUIControlGroup::GetFirstFocusableControl: descend, never follow actions."""
        if focusable(c):
            return [c.get('id')]
        for k in c.findall('control'):
            found = first_focusable(k)
            if found:
                return found
        return []

    def resolve(target, direction, seen=()):
        """CGUIWindow::OnMove: focus the target, else a focusable control in it, else follow the
        target's own action in the same direction."""
        c = target if isinstance(target, ET.Element) else controls.get(target)
        if c is None:
            return []
        if focusable(c):
            return [c.get('id')]
        if c.get('type') in ('grouplist', 'group'):
            found = first_focusable(c)
            if found:
                return found
        cid = c.get('id')
        if not cid or cid in seen:
            return []
        found = []
        for t in links.get(cid, {}).get(direction, []):
            found += resolve(t, direction, seen + (cid,))
        return found

    def reach(start):
        seen, queue = set(start), list(start)
        while queue:
            for direction, targets in links.get(queue.pop(), {}).items():
                for t in targets:
                    for y in resolve(t, direction):
                        if y not in seen:
                            seen.add(y)
                            queue.append(y)
        return seen

    start = []
    for tag in ('defaultcontrol', 'menucontrol'):
        start += resolve((window.findtext(tag) or '').strip(), 'ondown')
    # a stand-in that passes the focus on when it gets it (SetFocus in onfocus): where it can
    # pass it to is where the window starts too
    hops = list(start)
    while hops:
        c = controls.get(hops.pop())
        for e in c.findall('onfocus') if c is not None else []:
            m = SETFOCUS.match((e.text or '').strip())
            for y in resolve(m.group(1), 'ondown') if m else []:
                if y not in start:
                    start.append(y)
                    hops.append(y)
    seen = reach(start)
    lost = sorted((cid for cid, c in controls.items() if focusable(c) and cid not in seen), key=int)
    traps = sorted((cid for cid in seen if not set(start) & reach([cid])), key=int)
    return lost, traps


def unreachable(name, skin=None):
    """Ids of focusable controls a D-pad cannot reach from defaultcontrol or menucontrol."""
    return analyze(name, skin)[0]


def dead_ends(name, skin=None):
    """Ids of reachable controls from which a D-pad never gets back to where the window started."""
    return analyze(name, skin)[1]


def lit(layout):
    """The lit layer of a focused layout with a fade out (rest, glow, lit: FocusRest in
    Includes_Base.xml), any other layout itself."""
    kids = layout.findall('control')
    return kids[2] if len(kids) == 3 and kids[2].get('type') == 'group' else layout
