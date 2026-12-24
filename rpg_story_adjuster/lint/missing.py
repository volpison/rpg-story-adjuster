"""The plugin rule: an event calls a plugin command, but the plugin is not installed or is switched off."""
from __future__ import annotations

from rpg_story_adjuster.lint.codes import PLUGIN_COMMAND
from rpg_story_adjuster.lint.report import Finding


def _plugin_not_installed(lists: list, installed: dict | None) -> list:
    """`installed` is {plugin name: switched on} from the project's plugin list, or None when it is not known (then
    nothing is said). The game does nothing, and says nothing, for a command of a plugin that is not loaded: an
    effect that never happens. One finding per list for each plugin and command."""
    if installed is None:
        return []
    out = []
    for cl in lists:
        seen: dict = {}
        for record in cl.records:
            if record.code != PLUGIN_COMMAND or len(record.params) < 2:
                continue
            plugin, command = record.params[0], record.params[1]
            if not isinstance(plugin, str) or not isinstance(command, str) or installed.get(plugin) is True:
                continue
            key = (plugin, command)
            first, count = seen.get(key, (record, 0))
            seen[key] = (first, count + 1)
        for (plugin, command), (record, count) in seen.items():
            why = ("is switched off in the plugin list" if plugin in installed
                   else "is not in the plugin list of the project (js/plugins.js), "
                   "unless a plugin registers its commands under another name")
            times = f" ({count} times in this list)" if count > 1 else ""
            text = (f"calls the command {command} of the plugin {plugin}, which {why}, so the game does nothing "
                    f"for it{times}. The effect it was meant to have never happens.")
            out.append(Finding("plugin-not-installed", cl.file, cl.label, record.path, text))
    return out
