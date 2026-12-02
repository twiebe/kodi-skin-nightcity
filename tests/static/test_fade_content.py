"""Something fading out keeps its look until it is gone (CLAUDE.md, Fades). Kodi plays a fade on
what the controls show in each frame: a property cleared together with the one the fade runs on
changes the content in sight, as the undo bar did (DialogSeekBar.xml 491) when its counter went
with the trigger and the other bar stepped in at full length.

For every window and control that fades on Hidden, VisibleChange or WindowClose: no Python
function and no action list of the skin clears both a Home property its <visible> hangs on and
one only its content reads."""
import ast
import re
import xml.etree.ElementTree as ET

from conftest import ROOT, parse_shared, window_files
from navigation import load

LAYOUT = ROOT / '1080i'
HOME_PROP = re.compile(r'Window\((?:Home|home|10000)\)\.Property\(([^)$]+)\)')
EXP = re.compile(r'\$EXP\[([^\]]+)\]')
VAR = re.compile(r'\$VAR\[([^\],]+)[^\]]*\]')
CLEAR = re.compile(r'ClearProperty\(([^,)]+),\s*home\)', re.I)
FADE_TYPES = {'Hidden', 'VisibleChange', 'WindowClose'}


def _definitions():
    expressions, variables = {}, {}
    for path in LAYOUT.glob('*.xml'):
        root = parse_shared(path)
        for el in root.iter('expression'):
            expressions[el.get('name')] = el.text or ''
        for el in root.iter('variable'):
            variables[el.get('name')] = ' '.join('{} {}'.format(v.get('condition') or '', v.text or '') for v in el)
    return expressions, variables


EXPRESSIONS, VARIABLES = _definitions()


def _expand(text, depth=0):
    text = text or ''
    expanded = EXP.sub(lambda m: '(' + EXPRESSIONS.get(m.group(1), '') + ')', text)
    expanded = VAR.sub(lambda m: ' ' + VARIABLES.get(m.group(1), '') + ' ', expanded)
    return expanded if expanded == text or depth > 8 else _expand(expanded, depth + 1)


def _props(text):
    return set(HOME_PROP.findall(_expand(text)))


def _fades(el):
    for anim in el.findall('animation'):
        kind = anim.get('type') or (anim.text or '').strip()
        if kind in FADE_TYPES and (anim.get('effect') == 'fade' or any(e.get('type') == 'fade' for e in anim)):
            return True
    return False


def _trigger(el):
    return set().union(*(_props(v.text) for v in el.findall('visible')))


def _content(el):
    """Home properties of what EL shows: conditions, labels and textures inside it, not actions."""
    out, own = set(), set(el.findall('visible'))
    for node in el.iter():
        if node is el or node in own or node.tag.startswith('on') or node.tag in ('animation', 'effect'):
            continue
        out |= _props(node.text)
        for value in node.attrib.values():
            out |= _props(value)
    return out


def fading():
    """[(where, trigger props, content props)] of every fading window and control."""
    found = []
    for path in window_files():
        if parse_shared(path).tag != 'window':
            continue
        window = load(path.name)
        for el in [window] + list(window.iter('control')):
            if not _fades(el):
                continue
            trigger = _trigger(el)
            content = _content(el) - trigger
            if trigger and content:
                found.append(('{} {}'.format(path.name, el.get('id') or el.tag), trigger, content))
    return found


def _constants(tree):
    """Module level tuples and lists of strings, by name."""
    out = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and isinstance(node.value, (ast.Tuple, ast.List)):
            values = [e.value for e in node.value.elts if isinstance(e, ast.Constant) and isinstance(e.value, str)]
            for target in node.targets:
                if isinstance(target, ast.Name) and len(values) == len(node.value.elts):
                    out[target.id] = set(values)
    return out


def python_clears():
    """{function name: Home properties it clears by name}, a loop over a constant tuple too."""
    tree = ast.parse((ROOT / 'scripts' / 'nightcity.py').read_text(encoding='utf-8'))
    constants = _constants(tree)
    out = {}
    for func in ast.walk(tree):
        if not isinstance(func, ast.FunctionDef):
            continue
        loops = {}
        for node in ast.walk(func):
            if isinstance(node, ast.For) and isinstance(node.target, ast.Name):
                if isinstance(node.iter, ast.Name) and node.iter.id in constants:
                    loops[node.target.id] = constants[node.iter.id]
                elif isinstance(node.iter, (ast.Tuple, ast.List)):
                    loops[node.target.id] = {e.value for e in node.iter.elts if isinstance(e, ast.Constant)}
        keys = set()
        for node in ast.walk(func):
            if isinstance(node, ast.Call) and getattr(node.func, 'attr', None) == 'clearProperty' and node.args:
                arg = node.args[0]
                if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                    keys.add(arg.value)
                elif isinstance(arg, ast.Name) and arg.id in loops:
                    keys |= loops[arg.id]
        if keys:
            out[func.name] = keys
    return out


def skin_clears():
    """{where: Home properties one action list of the skin clears}: the actions of one tag on one
    element (a window's onunload, a button's onclick, a timer's onstop)."""
    out = {}
    for path in LAYOUT.glob('*.xml'):
        for el in parse_shared(path).iter():
            lists = {}
            for child in el:
                if child.tag.startswith('on'):
                    lists.setdefault(child.tag, set()).update(CLEAR.findall(child.text or ''))
            for tag, keys in lists.items():
                if keys:
                    out['{} {} {}'.format(path.name, el.get('id') or el.findtext('name') or el.tag, tag)] = keys
    return out


def test_the_check_sees_the_undo_hint():
    """The case it was made for is among what it checks."""
    hints = {where: (trigger, content) for where, trigger, content in fading()}
    assert hints['DialogSeekBar.xml 491'] == ({'nc.undo.time'}, {'nc.undo.n', 'nc.undo.wait'})
    assert python_clears()['seek_tick'] >= {'nc.undo.wait'}


def test_nothing_clears_a_fade_and_its_content_at_once():
    clears = {'nightcity.py ' + name: keys for name, keys in python_clears().items()}
    clears.update(skin_clears())
    found = []
    for where, trigger, content in fading():
        for place, keys in clears.items():
            if keys & trigger and keys & content:
                found.append('{}: {} clears {} with {}'.format(where, place, sorted(keys & content), sorted(keys & trigger)))
    assert not found
