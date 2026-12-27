"""Two small charts as SVG: the weeks of a product, and the range of the forecast beside the past.

Every number in them is also in the table under the charts. The colours come from the style sheet.
"""
import math
from html import escape

from markupsafe import Markup


def steps(highest):
    """Three to five round lines for the axis."""
    if highest <= 4:
        return list(range(0, max(1, math.ceil(highest)) + 1))
    rough = highest / 4
    size = 10 ** math.floor(math.log10(rough))
    step = next(size * m for m in (1, 2, 5, 10) if size * m >= rough)
    return [int(step * i) for i in range(math.ceil(highest / step) + 1)]


class Frame:
    """The plot area with its lines and numbers. The narrow one is for phones."""

    def __init__(self, width, height, highest, bands):
        self.lines = steps(highest)
        self.left = 12 + 7.5 * max(len(f"{n:,}") for n in self.lines)
        self.width, self.height, self.top, self.floor = width, height, 26, height - 26
        self.band = (width - self.left - 6) / bands
        self.bar = min(24, self.band * 0.72)
        self.parts = []
        for n in self.lines:
            y = self.y(n)
            self.parts.append(f'<line class="{"axis" if n == 0 else "rule"}" x1="{self.left:.1f}" x2="{width - 2}" y1="{y:.1f}" y2="{y:.1f}"/>')
            self.text(self.left - 7, y + 4, f"{n:,}", "end")

    def y(self, units):
        return self.floor - (self.floor - self.top) * units / (self.lines[-1] or 1)

    def middle(self, i):
        return self.left + self.band * (i + 0.5)

    def text(self, x, y, words, anchor="middle", kind=""):
        if anchor == "middle":
            # A letter is about 6.5 wide. The last words move to the left instead of being cut off at the edge.
            x = min(x, self.width - 1 - 3.25 * len(str(words)))
        self.parts.append(f'<text class="{kind}" x="{x:.1f}" y="{y:.1f}" text-anchor="{anchor}">{escape(str(words))}</text>')

    def column(self, i, units, kind="bar"):
        """A bar with round shoulders that stands on the line."""
        if units <= 0:
            return
        x, y, w = self.middle(i) - self.bar / 2, self.y(units), self.bar
        r = min(4, w / 2, self.floor - y)
        self.parts.append(f'<path class="{kind}" d="M{x:.1f} {self.floor:.1f}V{y + r:.1f}q0 {-r:.1f} {r:.1f} {-r:.1f}h{w - 2 * r:.1f}'
                          f'q{r:.1f} 0 {r:.1f} {r:.1f}V{self.floor:.1f}z"/>')

    def over(self, i, words):
        """The place that reacts to the pointer: the whole height of the band."""
        self.parts.append(f'<rect class="hit" x="{self.left + self.band * i:.1f}" y="{self.top}" width="{self.band:.1f}" '
                          f'height="{self.floor - self.top:.1f}" data-words="{escape(words)}"/>')

    def svg(self, words, kind):
        return (f'<svg class="chart {kind}" viewBox="0 0 {self.width} {self.height}" role="img" aria-label="{escape(words)}">'
                f'{"".join(self.parts)}</svg>')


def both_sizes(draw):
    """The same chart for a wide page and for a phone. The style sheet shows one of them."""
    return Markup(draw(720, "wide-only") + draw(330, "narrow-only"))


def weeks_chart(weeks, words):
    """`weeks` holds for each week: first (short date), units, large, gap."""
    def draw(width, kind):
        shown = weeks if width > 500 else weeks[-13:]
        frame = Frame(width, 230, max(max(w["units"] for w in shown), 1), len(shown))
        top = max(range(len(shown)), key=lambda i: shown[i]["units"])
        every = 4 if width > 500 else 3
        for i, week in enumerate(shown):
            if week["gap"]:
                frame.parts.append(f'<rect class="gap" x="{frame.left + frame.band * i:.1f}" y="{frame.top}" width="{frame.band:.1f}" '
                                   f'height="{frame.floor - frame.top:.1f}"/>')
            frame.column(i, week["units"])
            if week["large"]:
                x, y = frame.middle(i), frame.top - 12
                frame.parts.append(f'<path class="mark" d="M{x:.1f} {y + 8:.1f}l-5 -8h10z"/>')
            if (len(shown) - 1 - i) % every == 0:
                frame.text(frame.middle(i), frame.height - 8, week["first"])
            if week["units"] > 0 and i in (top, len(shown) - 1):
                frame.text(frame.middle(i), frame.y(week["units"]) - 5, f'{week["units"]:,}', kind="value")
        for i, week in enumerate(shown):
            sold = "nothing sold, the shelf may have been empty" if week["gap"] else f'{week["units"]:,} units'
            extra = f', and {week["large"]:,} in very large orders' if week["large"] else ""
            frame.over(i, f'Week of {week["first"]}: {sold}{extra}')
        return frame.svg(words, kind)
    return both_sizes(draw)


def range_chart(blocks, need, low, high, words):
    """`blocks` holds the past in pieces as long as the forecast: words, units. The range stands beside them."""
    def draw(width, kind):
        shown = blocks if width > 500 else blocks[-4:]
        frame = Frame(width, 200, max([b["units"] for b in shown] + [need, high or 0, 1]), len(shown) + 1)
        for i, block in enumerate(shown):
            frame.column(i, block["units"], "bar past")
            frame.text(frame.middle(i), frame.height - 8, block["words"])
            if i == len(shown) - 1 and block["units"]:
                frame.text(frame.middle(i), frame.y(block["units"]) - 5, f'{block["units"]:,}', kind="value")
        i, x = len(shown), frame.middle(len(shown))
        if high is not None:
            y, end = frame.y(high), frame.y(low)
            frame.parts.append(f'<rect class="range-bar" x="{x - frame.bar / 2:.1f}" y="{y:.1f}" width="{frame.bar:.1f}" '
                               f'height="{max(end - y, 2):.1f}" rx="4"/>')
        y = frame.y(need)
        frame.parts.append(f'<rect class="need-line" x="{x - frame.bar / 2 - 5:.1f}" y="{y - 1.5:.1f}" width="{frame.bar + 10:.1f}" height="3"/>')
        frame.text(x, frame.height - 8, "next", kind="value")
        for i, block in enumerate(shown):
            frame.over(i, f'{block["whole"]}: {block["units"]:,} units')
        frame.over(len(shown), f"Likely need {need:,}" + (f", in 8 of 10 cases {low:,} to {high:,}" if high is not None else ""))
        return frame.svg(words, kind)
    return both_sizes(draw)
