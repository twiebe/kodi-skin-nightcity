# Where Confuse behaves differently from Nightcity

tests/static/test_fingerprint.py compares what every window does in both skins (actions, focus
and visible/enable conditions, not looks), once with no skin setting set and once for each skin
setting the include conditions of the window ask for. A difference is allowed only when it is
listed here, with a reason.

Format: one `## Window.xml` heading per window, below it one line per difference:

    - `<line of the diff, with its leading + or ->`: why Confuse differs

The reason after the colon is required. A window that skins/confuse/1080i replaces as a whole
must be listed too.

## Startup.xml

- `-label | 0 | when visible: true`: the status line and its blinking cursor belong to the terminal look of Nightcity; the filling bar shows the wait here

## SkinSettings.xml

- `-button | 604 | onclick=NotifyAll(nightcity,all_scripts) | onup=602 | ondown=606 | onleft=9005 | onright=Action(Select) | when visible: String.IsEqual(Window.Property(nc.hp.tab),menu) > visible: [true]`: the Nightcity all languages fontsets are drawn to sit with Rajdhani; Confuse sets Manrope and has no such fontsets, so it has no row for them
- `-button | 606 | onclick=NotifyAll(nightcity,tint_art) | onup=604 | ondown=noop | onleft=9005 | onright=Action(Select) | when visible: String.IsEqual(Window.Property(nc.hp.tab),menu) > visible: [true] > enable: [String.IsEqual(Skin.CurrentColourTheme,amberphosphor) | String.IsEqual(Skin.CurrentColourTheme,greenphosphor)]`: Tint artwork is for the phosphor schemes, which Confuse does not have
- `+button | 604 | onclick=NotifyAll(nightcity,all_scripts) | onup=602 | ondown=606 | onleft=9005 | onright=Action(Select) | when visible: String.IsEqual(Window.Property(nc.hp.tab),menu) > visible: [false]`: the same row, hidden
- `+button | 606 | onclick=NotifyAll(nightcity,tint_art) | onup=604 | ondown=noop | onleft=9005 | onright=Action(Select) | when visible: String.IsEqual(Window.Property(nc.hp.tab),menu) > visible: [false] > enable: [false]`: the same row, hidden
