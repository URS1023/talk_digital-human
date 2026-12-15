"""Check rendered editor colors against the active theme and text contrast."""

import re


def contrast(first, second):
    def luminance(color):
        if color.startswith("#"):
            if len(color) == 4:
                color = "#" + "".join(c * 2 for c in color[1:])
            values = [int(color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
        else:
            values = [int(value) / 255 for value in re.findall(r"\d+", color)[:3]]
        assert len(values) == 3, color
        linear = [value / 12.92 if value <= .04045 else ((value + .055) / 1.055) ** 2.4 for value in values]
        return sum(a * b for a, b in zip(linear, (.2126, .7152, .0722)))

    dark, light = sorted((luminance(first), luminance(second)))
    return (light + .05) / (dark + .05)


def assert_primary_action(control, *, exact=True):
    # Hover styles transition from the neutral background to the theme color.
    control.evaluate("""async node => {
      await new Promise(requestAnimationFrame);
      await Promise.allSettled(node.getAnimations().filter(a => a instanceof CSSTransition).map(a => a.finished));
    }""")
    colors = control.evaluate("""node => {
        const style = getComputedStyle(node);
        const tokens = getComputedStyle(document.documentElement);
        const probe = document.createElement('span');
        document.body.append(probe);
        function resolve(key) {
            probe.style.color = tokens.getPropertyValue('--lp-' + key);
            return getComputedStyle(probe).color;
        }
        const result = {
            ink: style.color, background: style.backgroundColor,
            expectedInk: resolve('on-primary'), expectedBackground: resolve('primary')
        };
        probe.remove();
        return result;
    }""")
    if exact:
        assert colors["ink"] == colors["expectedInk"], colors
        assert colors["background"] == colors["expectedBackground"], colors
    assert contrast(colors["ink"], colors["background"]) >= 4.5, colors
