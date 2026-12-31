"""hc-example-python: a homeCore plugin in Python, reduced to the parts every
plugin has.

It adds one make-believe dimmable light per ``[[example.devices]]`` entry in
its config (two when the config names none), takes ``{"on": true}``,
``{"brightness_pct": 40}`` and ``{"action": "toggle"}``, and publishes back
what it applied. Put your own device talking where ``lights.py`` is and the
shape stays the same.

In the order it has to happen:

1. Read the config path from argv: homeCore, or the plugin runtime it placed
   the plugin on, starts it as ``python -m hc_example_python.main <config>``.
2. Connect to the broker with what ``[homecore]`` in that file says.
3. On every connect: management (heartbeat, settings, log level), then each
   light's registration, schema, state and availability.
4. Retire lights the config no longer names.
5. Take commands, and publish what happened, not what was asked.

Ctrl-C and SIGTERM are the SDK's: they mark every light and the plugin offline
and disconnect. What has to happen first goes in ``on_stop``.
"""

from __future__ import annotations

import json
import logging
import os
import sys
import threading

from homecore_plugin_sdk import PluginBase, PluginNotice, command_fields

from . import __version__
from .lights import SCHEMA, Light, apply, lights_from

logger = logging.getLogger("hc_example_python")

_LOG_LEVELS = ("trace", "debug", "info", "warn", "error")


def _count(n: int) -> str:
    return f"{n} light" if n == 1 else f"{n} lights"


class ExamplePlugin(PluginBase):
    """The example lights, as a homeCore plugin."""

    # Only the name used before the config is read: homeCore says who the
    # plugin is, in [homecore] plugin_id, and from_config() takes it from there.
    PLUGIN_ID = "plugin.example-python"

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        # Device id to light. Filled by load_lights(), once the plugin knows
        # the id homeCore gave it.
        self.lights: dict[str, Light] = {}
        self.refused: list[str] = []
        self._forward_level = "info"
        self._forwarding = False
        self._remembering = False
        # Commands arrive on the connection's thread; a stop can come from
        # another.
        self._lock = threading.Lock()

    def load_lights(self) -> None:
        """Make the lights the config asks for. Raises when the config cannot
        be read, which the caller turns into a line saying what to do."""
        config = self.read_own_config()
        named, self.refused = lights_from(config)
        self.lights = {self.device_id(local): Light(name) for local, name in named}
        level = config.get("logging", {}).get("forward_level") if isinstance(config.get("logging"), dict) else None
        self._forward_level = level if level in _LOG_LEVELS else "info"

    # ------------------------------------------------------------------
    # The SDK's hooks
    # ------------------------------------------------------------------

    def on_connect(self) -> None:
        # Runs again after every reconnect, so everything here is safe to
        # repeat. The config path is the one from_config() read, so homeCore's
        # settings editor edits the same file.
        self.enable_management(version=__version__)
        if not self._forwarding:
            # homeCore's live log gets the same lines as this process's output.
            # "trace" and "warn" are homeCore's names; Python says DEBUG and WARNING.
            names = {"trace": "DEBUG", "warn": "WARNING"}
            self.enable_log_forwarding(names.get(self._forward_level, self._forward_level.upper()))
            self._forwarding = True

        # Remember which lights were registered, so one taken out of the
        # config while the plugin was stopped is still retired below.
        if not self._remembering and self._bootstrap_config_path:
            self.enable_device_persistence(
                os.path.join(os.path.dirname(os.path.abspath(self._bootstrap_config_path)),
                             ".published-device-ids.json")
            )
            self._remembering = True

        with self._lock:
            for device_id, light in self.lights.items():
                self.register_device_full(device_id, light.name, device_type="light")
                self.register_device_schema(device_id, SCHEMA)
                self.publish_state(device_id, light.state())
                self.publish_availability(device_id, True)

            # The config is the whole truth about which lights exist, so
            # anything registered before and not in it now is gone.
            report = self.reconcile_devices(set(self.lights))
        if report.stale_unregistered:
            gone = sorted(report.stale_unregistered)
            logger.info(
                "Removed %s from homeCore: the config no longer names %s",
                ", ".join(gone), "it" if len(gone) == 1 else "them",
            )

        self._tell_what_is_wrong()
        self.publish_plugin_status("active" if self.lights else "degraded")
        logger.info(
            "Connected to homeCore at %s:%s and registered %s: %s. Waiting for commands",
            self.broker_host, self.broker_port, _count(len(self.lights)),
            ", ".join(self.lights) or "none",
        )

    def _tell_what_is_wrong(self) -> None:
        """Notices are state: set what is true now, clear what no longer is."""
        if not self.lights:
            self.notices.raise_(PluginNotice.warning(
                "no_devices_configured",
                "No lights are set up, so this plugin adds nothing to homeCore.",
                remedy="Add a light in the plugin's settings, or remove the empty devices "
                       "list to get the two example lights back.",
            ))
        else:
            self.notices.clear("no_devices_configured")
        if self.refused:
            self.notices.raise_(PluginNotice.warning(
                "device_entries_refused",
                f"Left out of the lights: {'; '.join(self.refused)}.",
                remedy="Give each light its own id made of a-z, 0-9, _ and - in the plugin's settings.",
            ))
            for why in self.refused:
                logger.warning(
                    "A light in the config was left out: %s. The other lights run; "
                    "fix the entry in the plugin's settings", why,
                )
        else:
            self.notices.clear("device_entries_refused")

    def on_command(self, device_id: str, payload: dict) -> None:
        light = self.lights.get(device_id)
        if light is None:
            logger.warning(
                "A command arrived for %s, which is not one of this plugin's lights, so "
                "nothing was done. It was probably removed from the config", device_id,
            )
            self.publish_command_result(
                device_id, False, code="unknown_device",
                message="This light is no longer set up in the plugin.", command=payload,
            )
            return
        fields = command_fields(payload)
        with self._lock:
            refused = apply(light, fields)
            state = light.state()
        if refused:
            logger.warning(
                "%s (%s) did not take %s: %s. Its state is unchanged",
                light.name, device_id, json.dumps(fields), refused,
            )
            self.publish_command_result(
                device_id, False, code="bad_command",
                message=f"{light.name} did not take the command: {refused}.", command=payload,
            )
            return
        # What happened, not what was asked: the state the light is in now.
        self.publish_state_for_command(device_id, state, payload, fallback_source="example")
        logger.info(
            "%s (%s) took %s and is now %s", light.name, device_id, json.dumps(fields),
            f"on at {state['brightness_pct']:g} %" if state["on"] else "off",
        )

    def on_stop(self) -> None:
        # A real plugin leaves what it controls safe here. These lights are
        # not real, so there is only the line to write.
        logger.info(
            "Stopping as asked: marking %s and the plugin offline in homeCore, then disconnecting",
            _count(len(self.lights)),
        )


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)-7s %(name)s: %(message)s",
        stream=sys.stderr,
    )
    # Reads [homecore] from the file named in argv[1]: the broker, the port,
    # the plugin's id and the password homeCore made for it. It exits with a
    # line naming the problem when there is no file or it is not TOML.
    plugin = ExamplePlugin.from_config()
    try:
        plugin.load_lights()
    except Exception as exc:  # noqa: BLE001 - whatever it is, say it and stop
        logger.error(
            "Could not start with the config %s: %s. The plugin is exiting; fix the "
            "config in the plugin's settings and it starts again",
            sys.argv[1] if len(sys.argv) > 1 else "(none given)", exc,
        )
        raise SystemExit(1) from exc

    logger.info(
        "Starting %s version %s with %s, connecting to homeCore at %s:%s",
        plugin.PLUGIN_ID, __version__, _count(len(plugin.lights)),
        plugin.broker_host, plugin.broker_port,
    )
    plugin.run()
    logger.info("Stopped: disconnected from homeCore")


if __name__ == "__main__":
    main()
