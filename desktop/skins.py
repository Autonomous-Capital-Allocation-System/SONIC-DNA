"""Sonic DNA skins: ten colour schemes for the card layout (approved by the owner 2026-12-12).

"02" Midnight glass is the default. "06" is the Founders VIP gold skin: only verified ACAS
Founders can pick it (it also gets the animated shimmer). Each skin is a background (a base
colour plus soft radial "blobs", or a linear wash on the light skins), frosted-glass panels,
and the three logo gradient stops.
"""
from __future__ import annotations

from dataclasses import dataclass, field

DEFAULT = "02"
FOUNDERS = "06"


@dataclass(frozen=True)
class Skin:
    id: str
    name: str
    c1: str  # logo / button gradient stops
    c2: str
    c3: str
    text: str
    muted: str
    base: str  # background colour
    blobs: tuple = ()  # (x, y, radius) as fractions of the window, colour
    linear: tuple = ()  # light skins: (stop, colour) pairs, top-left to bottom-right
    light: bool = False
    glass: str = "rgba(255, 255, 255, 0.07)"
    glass_hover: str = "rgba(255, 255, 255, 0.12)"
    edge: str = "rgba(255, 255, 255, 0.16)"
    button_text: str = "#ffffff"
    founders: bool = False
    status: dict = field(default_factory=dict)

    @property
    def gradient(self) -> tuple[str, str, str]:
        return (self.c1, self.c2, self.c3)


_DARK_STATUS = {"green": "#7dffc4", "amber": "#ffd08a", "red": "#ff8fa3", "blue": "#9cc0ff"}
_LIGHT_STATUS = {"green": "#11703f", "amber": "#8a4f00", "red": "#b8173f", "blue": "#1d4fc4"}
_LIGHT_GLASS = dict(glass="rgba(255, 255, 255, 0.55)", glass_hover="rgba(255, 255, 255, 0.8)", light=True)


def _dark(**kw) -> Skin:
    return Skin(status=_DARK_STATUS, **kw)


def _light(**kw) -> Skin:
    return Skin(status=_LIGHT_STATUS, **_LIGHT_GLASS, **kw)


SKINS: dict[str, Skin] = {s.id: s for s in (
    _light(id="01", name="Original", c1="#1fd3ea", c2="#3d8bf2", c3="#7a3cf0", text="#16193a", muted="#4a5278",
           base="#eef3fa", linear=((0, "#ffffff"), (0.55, "#e4ecf7"), (1, "#efe6ff")),
           edge="rgba(255, 255, 255, 0.95)"),
    _dark(id="02", name="Midnight glass", c1="#2ef2ff", c2="#5b7cff", c3="#9b4dff", text="#eef3ff", muted="#a9b4d6",
          base="#070b1a", blobs=(((0.2, 0.1, 0.55), "#1b3a8a"), ((0.9, 0.85, 0.6), "#5a1d9e"))),
    _dark(id="03", name="Aurora", c1="#3cf5b0", c2="#22c7e8", c3="#8a5cff", text="#eafff7", muted="#a6d8c8",
          base="#04140f", blobs=(((0.15, 0.1, 0.55), "#0f6b52"), ((0.9, 0.7, 0.6), "#3b2a8f")), button_text="#04140f"),
    _dark(id="04", name="Sunset synth", c1="#ffb03b", c2="#ff4f8b", c3="#9b3cff", text="#fff1f6", muted="#e0b3cc",
          base="#170824", blobs=(((0.8, 0.1, 0.55), "#8a2a5a"), ((0.1, 0.9, 0.6), "#4a1a8a")), button_text="#1a0710"),
    _dark(id="05", name="Chrome ice", c1="#ffffff", c2="#9fb0c4", c3="#e9f1ff", text="#f2f6fb", muted="#b3bfcc",
          base="#14181e", blobs=(((0.3, 0.0, 0.65), "#3a4452"),), glass="rgba(255, 255, 255, 0.08)",
          edge="rgba(255, 255, 255, 0.22)", button_text="#12161c"),
    _dark(id="06", name="Founders VIP", c1="#fff4c8", c2="#f0b94a", c3="#a86b12", text="#fbe7b0", muted="#d8c391",
          base="#0b0906", blobs=(((0.5, 0.0, 0.65), "#5a3f10"), ((1.0, 1.0, 0.6), "#3a2508")),
          glass="rgba(255, 220, 150, 0.07)", glass_hover="rgba(255, 220, 150, 0.13)",
          edge="rgba(255, 215, 140, 0.30)", button_text="#1a1205", founders=True),
    _light(id="07", name="Mono ink", c1="#16193a", c2="#16193a", c3="#16193a", text="#16193a", muted="#4f4a40",
           base="#f3efe6", linear=((0, "#fbf8f1"), (1, "#ece6d8")), edge="rgba(22, 25, 58, 0.18)"),
    _dark(id="08", name="Emerald lab", c1="#b8ff5a", c2="#2fe08a", c3="#14b8a6", text="#e9fff2", muted="#a3d4b9",
          base="#03120c", blobs=(((0.85, 0.15, 0.55), "#145a3a"), ((0.1, 0.85, 0.6), "#0a4a4a")), button_text="#03120c"),
    _dark(id="09", name="Ultraviolet", c1="#c08bff", c2="#8a3cff", c3="#ff4fd8", text="#f7efff", muted="#c9b3e6",
          base="#09051a", blobs=(((0.15, 0.15, 0.55), "#4a1a9e"), ((0.85, 0.85, 0.6), "#8a1a7a"))),
    _light(id="10", name="Ocean frost", c1="#0aa6d6", c2="#2563eb", c3="#4f46e5", text="#0f1e3d", muted="#3f5276",
           base="#e6f1fb", linear=((0, "#f2f9ff"), (0.5, "#d6e9fb"), (1, "#e3e6ff")),
           edge="rgba(255, 255, 255, 0.9)"),
)}

PUBLIC = [k for k, s in SKINS.items() if not s.founders]


def resolve(skin_id: str | None, is_founder: bool) -> str:
    """The skin to show: unknown ids fall back to the default, and the Founders skin needs a verified pass."""
    s = SKINS.get(skin_id or "")
    if s is None or (s.founders and not is_founder):
        return DEFAULT
    return s.id
