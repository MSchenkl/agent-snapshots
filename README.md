# Agent Snapshots

Named snapshots of your terminal windows and the AI coding sessions inside them, for macOS.

Save a set of terminal windows under a name. After a reboot or crash, one click reopens every window and tab at its old position and resumes each conversation where it stopped.

*Deutsche Fassung: [README.de.md](README.de.md)*

| | |
|---|---|
| Agents | Claude Code, Codex CLI, opencode |
| Terminals | Apple Terminal, iTerm2 |
| Interface | Dock app (English and German) and command line |
| Needs | macOS, Python 3.9 or newer at `/usr/bin/python3` (comes with the Xcode Command Line Tools) |

No other dependencies. Everything stays on your Mac, and the agents' own files are only read.

## Install

```sh
git clone https://github.com/MSchenkl/agent-snapshots.git
cd agent-snapshots
./install.sh
```

This copies the program to `~/Library/Application Support/Agent Snapshots` and builds `~/Applications/Agent Snapshots.app`. Drag the app to the Dock.

Permissions macOS will ask for:

- **Automation** (Terminal, iTerm2, System Events): asked on first use.
- **Accessibility** for "Agent Snapshots": only needed to open tabs in Apple Terminal and to read their exact order. Without it, each tab comes back as its own window. Allow it under System Settings > Privacy & Security > Accessibility. iTerm2 does not need it.

To update, pull the repository and run `./install.sh` again. The app itself is left alone and keeps its permissions. `./install.sh --app` rebuilds the app; afterwards switch its Accessibility entry off and on again.

To uninstall, delete the app and the folder in Application Support.

Coming from the former "OC Sessions": copy your old `snapshots/*.json` files into `~/Library/Application Support/Agent Snapshots/snapshots`. The old format is read as it is. If a `snapshots` folder lies next to `install.sh`, the installer copies it for you.

## Use

Click the Dock icon and choose: Restore, Create snapshot, Update snapshot, Show, Rename, Delete.

When saving, every window with a running agent is ticked in advance. The preview names windows with agents that are left out, and windows the terminal could not read.

When restoring you can choose the terminal. The one the snapshot was saved in is preselected; pick the other to move the windows there. Position, size, tab order and sessions are kept, the saved profile is not.

The same functions on the command line:

```sh
cd ~/Library/Application\ Support/Agent\ Snapshots
./agent_snapshots.py groups              # open windows, numbered
./agent_snapshots.py preview 1,2         # what would be saved
./agent_snapshots.py save Work 1,2
./agent_snapshots.py list
./agent_snapshots.py show Work
./agent_snapshots.py restore Work
./agent_snapshots.py restore Work iterm2  # open it in another terminal
```

Run it without arguments for the full list. `--lang en` or `--lang de` sets the language.

Snapshots are JSON files in `~/Library/Application Support/Agent Snapshots/snapshots`.

## How it works

For every tab the program takes the tty, lists the processes on it and looks for an agent. Then it finds the session of that process:

| Agent | How the session is found | Resumed with |
|---|---|---|
| Claude Code | `~/.claude/sessions/<pid>.json`, checked against the start time of the process. Fallbacks: `--resume` argument, then the newest transcript of the folder (shown as guessed). | `claude --resume <id>` |
| Codex CLI | The rollout file the process holds open. Fallbacks: `codex resume <id>` argument, then the newest terminal thread of the folder written since the process started (shown as guessed). | `codex resume <id>` |
| opencode | Older versions: log file. Then the `-s` argument, then the tab title `OC \| <title>`, then the session of the folder used since the process started (shown as guessed). opencode 2.x has no direct link between process and session. These ways only give the session a process started with, so all opencode tabs are then checked together against the database: if a session of the folder was opened or changed later and no other tab holds it, the tab gets that one (switched inside opencode; shown as guessed). No session is given to two tabs. | `opencode -s <id>` |

Other tabs are saved with their folder only and come back as a shell in that folder. An opencode tab whose session was not found also comes back as a shell only: a bare `opencode` would create a new, empty session.

To restore, the program writes one AppleScript for the snapshot. It opens the windows, sets position and size, opens the tabs in order and types the resume command into each. Agents are started by their plain name, so they must be on the `PATH` of your shell.

Tested with Claude Code 2.1, Codex CLI 0.154, opencode 2.4, iTerm2 3.7 on macOS 27. The opencode log method comes from an older opencode version and is covered by unit tests only.

## Limits

- The agents' session files are internal formats and can change with any release.
- A guess can be wrong. Guessed sessions are marked in the preview, so check them before saving.
- Agents that have not received a message yet have no session; they start fresh in their folder.
- Running commands (a build, a dev server) are not restarted, only the conversation comes back.
- Apple Terminal: separate windows with exactly the same position and size count as one window.
- iTerm2: split panes are saved as separate entries and come back as extra tabs.
- If a tab switched sessions, the last one used counts.
- Snapshots only work on the Mac they were made on, because the sessions live there.
- If iTerm2 is not installed when restoring, its windows open in Apple Terminal.
- `CLAUDE_CONFIG_DIR`, `CODEX_HOME` and `XDG_DATA_HOME` are honoured on the command line. The Dock app does not see your shell environment and uses the default folders.

## Develop

```sh
/usr/bin/python3 -m unittest discover -s tests -v
```

`agentsnap/agents/` holds one module per agent, `agentsnap/terminals/` one per terminal. A new agent needs `NAME`, `LABEL`, `BINARIES`, `resolve()` and `resume_command()`; a new terminal needs `list_windows()`, `installed()`, `HANDLERS` and `restore_script()`.

The restore script must not use scripting addition commands (`do shell script`, `display dialog`, `ASCII character`, `run script` ...) and always runs in its own `osascript` process. On recent macOS, Terminal rejects `do script` and `count` with error -1708 once such a command ran in the same process.

The icon is drawn by `icon/make_icon.swift`.

## Related projects

Tools with a similar goal for other setups: [crex](https://github.com/drolosoft/cmux-resurrect) (cmux, Ghostty), [tmux-assistant-resurrect](https://github.com/timvw/tmux-assistant-resurrect) (tmux), [ghostsnap](https://github.com/maximetinu/ghostsnap) (Ghostty), [iterm2-claude-restore](https://github.com/pauoliver1/iterm2-claude-restore) (iTerm2), [Agent Sessions](https://github.com/jazzyalex/agent-sessions) (history browser).

## License

MIT, see [LICENSE](LICENSE).
