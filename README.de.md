# Agent Snapshots

Benannte Snapshots deiner Terminal-Fenster samt den KI-Sitzungen darin, für macOS.

Speichere eine Gruppe von Terminal-Fenstern unter einem Namen. Nach einem Neustart oder Absturz öffnet ein Klick alle Fenster und Tabs an ihrer alten Position und setzt jedes Gespräch dort fort, wo es aufgehört hat.

*English version: [README.md](README.md)*

| | |
|---|---|
| Agenten | Claude Code, Codex CLI, opencode |
| Terminals | Apple Terminal, iTerm2 |
| Bedienung | Dock-App (Deutsch und Englisch) und Kommandozeile |
| Voraussetzung | macOS, Python 3.9 oder neuer unter `/usr/bin/python3` (kommt mit den Xcode Command Line Tools) |

Keine weiteren Abhängigkeiten. Alles bleibt auf deinem Mac, die Dateien der Agenten werden nur gelesen.

## Installation

```sh
git clone https://github.com/MSchenkl/agent-snapshots.git
cd agent-snapshots
./install.sh
```

Das kopiert das Programm nach `~/Library/Application Support/Agent Snapshots` und baut `~/Applications/Agent Snapshots.app`. Zieh die App ins Dock.

Berechtigungen, nach denen macOS fragt:

- **Automation** (Terminal, iTerm2, System Events): Abfrage beim ersten Benutzen.
- **Bedienungshilfen** für „Agent Snapshots“: nur nötig, um in Apple Terminal Tabs zu öffnen und ihre genaue Reihenfolge zu lesen. Ohne sie kommt jeder Tab als eigenes Fenster zurück. Erlauben unter Systemeinstellungen > Datenschutz & Sicherheit > Bedienungshilfen. iTerm2 braucht das nicht.

Zum Aktualisieren das Repository neu holen und `./install.sh` noch einmal ausführen. Die App selbst bleibt unverändert und behält ihre Berechtigungen. `./install.sh --app` baut die App neu; danach den Eintrag bei den Bedienungshilfen aus- und wieder einschalten.

Zum Entfernen die App und den Ordner in Application Support löschen.

Umstieg vom früheren „OC Sessions“: Die alten Dateien `snapshots/*.json` nach `~/Library/Application Support/Agent Snapshots/snapshots` kopieren. Das alte Format wird unverändert gelesen. Liegt ein Ordner `snapshots` neben `install.sh`, kopiert das Installationsskript ihn selbst.

## Bedienung

Klick aufs Dock-Symbol, dann: Wiederherstellen, Snapshot erstellen, Snapshot aktualisieren, Anzeigen, Umbenennen, Löschen.

Beim Speichern ist jedes Fenster mit laufendem Agenten vorausgewählt. Die Vorschau nennt Fenster mit Agenten, die nicht dabei sind, und Fenster, die das Terminal nicht lesen konnte.

Beim Wiederherstellen lässt sich das Terminal wählen. Vorausgewählt ist das, in dem der Snapshot gespeichert wurde; mit dem anderen ziehen die Fenster dorthin um. Position, Größe, Tab-Reihenfolge und Sitzungen bleiben erhalten, das gespeicherte Profil nicht.

Dieselben Funktionen auf der Kommandozeile:

```sh
cd ~/Library/Application\ Support/Agent\ Snapshots
./agent_snapshots.py groups              # offene Fenster, nummeriert
./agent_snapshots.py preview 1,2         # was gespeichert würde
./agent_snapshots.py save Arbeit 1,2
./agent_snapshots.py list
./agent_snapshots.py show Arbeit
./agent_snapshots.py restore Arbeit
./agent_snapshots.py restore Arbeit iterm2  # in einem anderen Terminal öffnen
```

Ohne Argumente zeigt das Programm die vollständige Liste. `--lang de` oder `--lang en` legt die Sprache fest.

Snapshots sind JSON-Dateien in `~/Library/Application Support/Agent Snapshots/snapshots`.

## Funktionsweise

Für jeden Tab nimmt das Programm das tty, listet die Prozesse darauf und sucht einen Agenten. Dann ermittelt es die Sitzung dieses Prozesses:

| Agent | So wird die Sitzung gefunden | Fortsetzen mit |
|---|---|---|
| Claude Code | `~/.claude/sessions/<pid>.json`, geprüft gegen die Startzeit des Prozesses. Ersatzwege: Argument `--resume`, dann das neueste Transkript des Ordners (als geschätzt markiert). | `claude --resume <id>` |
| Codex CLI | Die Rollout-Datei, die der Prozess offen hält. Ersatzwege: Argument `codex resume <id>`, dann der neueste Terminal-Thread des Ordners, der seit dem Prozessstart geschrieben wurde (als geschätzt markiert). | `codex resume <id>` |
| opencode | Ältere Versionen: Logdatei. Dann das Argument `-s`, dann der Tab-Titel `OC \| <Titel>`, dann die Sitzung des Ordners, die seit dem Prozessstart benutzt wurde (als geschätzt markiert). opencode 2.x kennt keine feste Verbindung zwischen Prozess und Sitzung. Diese Wege liefern nur die Sitzung, mit der ein Prozess gestartet wurde. Darum werden danach alle opencode-Tabs gemeinsam mit der Datenbank abgeglichen: Wurde eine Sitzung des Ordners später geöffnet oder geändert und hält sie kein anderer Tab, bekommt der Tab diese (in opencode gewechselt; als geschätzt markiert). Keine Sitzung geht an zwei Tabs. | `opencode -s <id>` |

Andere Tabs werden nur mit ihrem Ordner gespeichert und kommen als Shell in diesem Ordner zurück. Ein opencode-Tab, dessen Sitzung nicht gefunden wurde, kommt ebenfalls nur als Shell zurück: ein nacktes `opencode` würde sofort eine neue, leere Sitzung anlegen.

Zum Wiederherstellen schreibt das Programm ein AppleScript für den Snapshot. Es öffnet die Fenster, setzt Position und Größe, öffnet die Tabs der Reihe nach und tippt in jeden den Befehl zum Fortsetzen. Die Agenten werden mit ihrem bloßen Namen gestartet, sie müssen also im `PATH` deiner Shell liegen.

Getestet mit Claude Code 2.1, Codex CLI 0.154, opencode 2.4, iTerm2 3.7 unter macOS 27. Der Weg über die opencode-Logdatei stammt von einer älteren opencode-Version und ist nur durch Unit-Tests abgedeckt.

## Grenzen

- Die Sitzungsdateien der Agenten sind interne Formate und können sich mit jeder Version ändern.
- Eine Schätzung kann falsch sein. Geschätzte Sitzungen sind in der Vorschau markiert, also vor dem Speichern prüfen.
- Agenten, die noch keine Nachricht bekommen haben, haben keine Sitzung; sie starten neu in ihrem Ordner.
- Laufende Befehle (ein Build, ein Entwicklungsserver) werden nicht neu gestartet, nur das Gespräch kommt zurück.
- Apple Terminal: getrennte Fenster mit exakt gleicher Position und Größe gelten als ein Fenster.
- iTerm2: geteilte Bereiche werden als einzelne Einträge gespeichert und kommen als zusätzliche Tabs zurück.
- Wechselt ein Tab die Sitzung, gilt die zuletzt benutzte.
- Snapshots gelten nur auf dem Mac, auf dem sie entstanden sind, weil die Sitzungen dort liegen.
- Ist iTerm2 beim Wiederherstellen nicht installiert, öffnen sich dessen Fenster in Apple Terminal.
- `CLAUDE_CONFIG_DIR`, `CODEX_HOME` und `XDG_DATA_HOME` werden auf der Kommandozeile beachtet. Die Dock-App sieht die Umgebung deiner Shell nicht und nimmt die Standardordner.

## Entwicklung

```sh
/usr/bin/python3 -m unittest discover -s tests -v
```

`agentsnap/agents/` enthält ein Modul je Agent, `agentsnap/terminals/` eines je Terminal. Ein neuer Agent braucht `NAME`, `LABEL`, `BINARIES`, `resolve()` und `resume_command()`; ein neues Terminal braucht `list_windows()`, `installed()`, `HANDLERS` und `restore_script()`.

Das Wiederherstellungs-Skript darf keine Befehle der Scripting Additions benutzen (`do shell script`, `display dialog`, `ASCII character`, `run script` ...) und läuft immer in einem eigenen `osascript`-Prozess. Unter neuerem macOS weist Terminal `do script` und `count` mit Fehler -1708 ab, sobald ein solcher Befehl im selben Prozess gelaufen ist.

Das Symbol zeichnet `icon/make_icon.swift`.

## Verwandte Projekte

Werkzeuge mit ähnlichem Ziel für andere Umgebungen: [crex](https://github.com/drolosoft/cmux-resurrect) (cmux, Ghostty), [tmux-assistant-resurrect](https://github.com/timvw/tmux-assistant-resurrect) (tmux), [ghostsnap](https://github.com/maximetinu/ghostsnap) (Ghostty), [iterm2-claude-restore](https://github.com/pauoliver1/iterm2-claude-restore) (iTerm2), [Agent Sessions](https://github.com/jazzyalex/agent-sessions) (Verlaufs-Browser).

## Lizenz

MIT, siehe [LICENSE](LICENSE).
