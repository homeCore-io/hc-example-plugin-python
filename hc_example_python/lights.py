"""The make-believe lights: what homeCore is told about each, and what a
command does to one. Nothing here talks to homeCore, so it is tested alone.

A light speaks homeCore's shared names and units: ``on``, and
``brightness_pct`` from 0 to 100, where 0 means off. A real light converts its
own scale (0 to 255, say) to that inside the plugin, both ways.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any

#: The two lights the plugin makes when its config names none.
DEFAULT_LIGHTS = (
    ("light_1", "Example light 1"),
    ("light_2", "Example light 2"),
)

_LOCAL_ID = re.compile(r"[a-z0-9][a-z0-9_-]{0,63}")

#: What a light reports and accepts, declared once. A screen offers only what
#: is declared here, so this and :func:`apply` must agree on every name.
SCHEMA: dict[str, Any] = {
    "attributes": {
        "on": {
            "kind": "bool",
            "writable": True,
            "display_name": "Power",
            "states": {
                "when_true": {"label": "on", "verb": "turns on"},
                "when_false": {"label": "off", "verb": "turns off"},
            },
        },
        "brightness_pct": {
            "kind": "float",
            "writable": True,
            "display_name": "Brightness",
            "unit": "%",
            "min": 0,
            "max": 100,
            "step": 1,
        },
    },
    # What a light does beyond setting a value, sent as {"action": "toggle"}.
    "actions": [
        {"id": "toggle", "label": "Toggle", "icon": "power", "sentence": "toggle {device}"},
    ],
}


@dataclass
class Light:
    """A light as the plugin knows it. It starts off, and comes on at half."""

    name: str
    on: bool = False
    level_pct: float = 50.0

    def state(self) -> dict[str, Any]:
        """What homeCore sees. On never reports 0 %; off reports 0 %."""
        return {"on": self.on, "brightness_pct": self.level_pct if self.on else 0}


def lights_from(config: dict[str, Any]) -> tuple[list[tuple[str, str]], list[str]]:
    """The lights the config asks for, as ``(local id, name)`` pairs, and one
    line for each entry that was left out, saying why."""
    section = config.get("example")
    if not isinstance(section, dict) or "devices" not in section:
        return list(DEFAULT_LIGHTS), []
    entries = section["devices"]
    if not isinstance(entries, list):
        return [], ["[example] devices is not a list of [[example.devices]] entries"]
    lights: list[tuple[str, str]] = []
    refused: list[str] = []
    seen: set[str] = set()
    for i, entry in enumerate(entries, start=1):
        where = f"[[example.devices]] entry {i}"
        local = entry.get("id") if isinstance(entry, dict) else None
        if not isinstance(local, str) or not _LOCAL_ID.fullmatch(local):
            refused.append(
                f"{where} has the id {json.dumps(local)}, which is not a-z, 0-9, _ or - (64 at most)"
            )
            continue
        if local in seen:
            refused.append(f"{where} repeats the id {local}")
            continue
        seen.add(local)
        name = entry.get("name")
        lights.append((local, name.strip() if isinstance(name, str) and name.strip() else local))
    return lights, refused


def apply(light: Light, fields: dict[str, Any]) -> str | None:
    """Apply one command to a light: an attribute write (``{"on": true}``,
    ``{"brightness_pct": 40}``) or the declared action (``{"action":
    "toggle"}``). *fields* is the command without homeCore's own bookkeeping
    keys.

    Returns why the command was refused, or ``None`` when it was applied. A
    refused command changes nothing.
    """
    if "action" in fields:
        if fields["action"] != "toggle":
            return f"it has no action called {json.dumps(fields['action'])}"
        light.on = not light.on
        return None
    unknown = [k for k in fields if k not in ("on", "brightness_pct")]
    if unknown:
        return f"it has no setting called {', '.join(unknown)}"
    if not fields:
        return "the command was empty"
    if "on" in fields and not isinstance(fields["on"], bool):
        return "`on` must be true or false"
    pct = None
    if "brightness_pct" in fields:
        pct = fields["brightness_pct"]
        # bool is an int in Python, and true is not a brightness.
        if isinstance(pct, bool) or not isinstance(pct, (int, float)) or not 0 <= pct <= 100:
            return "`brightness_pct` must be a number from 0 to 100"
    if "on" in fields:
        light.on = fields["on"]
    if pct is not None:
        if pct == 0:
            light.on = False  # 0 % is off; the level is kept for the next on
        else:
            light.level_pct = pct
            if "on" not in fields:
                light.on = True
    return None
