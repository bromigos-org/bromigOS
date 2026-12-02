# 20261202-113000 — A new colour theme is not held to the den pairs' shared-palette failure

Status: accepted (the coordinator, 2026-12-02)

A ticket that adds a colour theme is done when its own theme's checks pass and no check that passes on the default branch fails. The theme switcher's all-pairs check (`every preview differs from every other`) fails on the default branch today for Mire against Wick · Mire, and for Tidewell against Wick · Tidewell, because those den themes keep their world's colours on purpose ([theming.md](../theming.md), "The den in a world's colours"). That failure is not a new theme's to fix or to report as its own: the new theme's closest pair must still be at least the check's minimum. Fixing the check for those pairs is a separate ticket.

Where it lives: `tools/theme-switcher/check.py` (the all-pairs check) and the colour-theme tickets' acceptance.
