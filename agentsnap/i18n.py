"""Texts in English and German."""
import os
import subprocess

LANG = "en"

TEXTS = {
    "window": ("Window", "Fenster"),
    "tab_1": ("tab", "Tab"),
    "tab_n": ("tabs", "Tabs"),
    "window_1": ("window", "Fenster"),
    "window_n": ("windows", "Fenster"),
    "as_of": ("as of", "Stand"),
    "guessed": ("guessed", "geschätzt"),
    "unmatched": ("no session found, starts fresh in", "keine Sitzung gefunden, startet neu in"),
    "unmatched_shell": ("no session found, only a shell opens in", "keine Sitzung gefunden, nur eine Shell öffnet sich in"),
    "agent_1": ("running agent", "laufenden Agenten"),
    "agent_n": ("running agents", "laufende Agenten"),
    "notes": ("Note:", "Hinweis:"),
    "left_out": ("Window %d (%s) is not included, but has %s.",
                 "Fenster %d (%s) ist nicht dabei, hat aber %s."),
    "unreadable": ("A %s window (%s) could not be read and is missing: %s",
                   "Ein %s-Fenster (%s) ließ sich nicht lesen und fehlt: %s"),
    "shell": ("Shell", "Shell"),
    "was_running": ("was running", "lief"),
    "saved": ("Saved", "Gespeichert"),
    "snapshot_head": ("Snapshot “%s” (created %s, as of %s)", "Snapshot „%s“ (angelegt %s, Stand %s)"),
    "not_found": ("Snapshot not found: %s", "Snapshot nicht gefunden: %s"),
    "exists": ("A snapshot named %s already exists", "Es gibt schon einen Snapshot mit dem Namen %s"),
    "renamed": ("Renamed: %s → %s", "Umbenannt: %s → %s"),
    "deleted": ("Deleted: %s", "Gelöscht: %s"),
    "bad_name": ("Invalid name: %s", "Ungültiger Name: %s"),
    "no_window": ("There is no window %d.", "Fenster %d gibt es nicht."),
    "restored": ("Restored: %s (%d %s).", "Wiederhergestellt: %s (%d %s)."),
    "fallback": ("%d tab(s) were opened as separate windows because tabs could not be created. "
                 "Allow Accessibility for this app: System Settings > Privacy & Security > Accessibility.",
                 "%d Tab(s) kamen als eigenes Fenster, weil Tabs nicht angelegt werden konnten. "
                 "Bedienungshilfen für diese App erlauben: Systemeinstellungen > Datenschutz & Sicherheit > "
                 "Bedienungshilfen."),
    "error": ("Error: %s", "Fehler: %s"),
    "as_saved": ("as saved", "wie gespeichert"),
    "as_saved_mixed": ("As saved (mixed)", "Wie gespeichert (gemischt)"),
    "bad_terminal": ("Unknown terminal: %s (use apple_terminal, iterm2 or saved)",
                     "Unbekanntes Terminal: %s (möglich: apple_terminal, iterm2 oder saved)"),
    "usage": (
        "Agent Snapshots: named snapshots of terminal windows running AI coding agents\n"
        "(Claude Code, Codex, opencode) in Apple Terminal and iTerm2.\n\n"
        "  groups                      list open windows: <no>\\t<description>\\t<tick>\n"
        "  preview <no>[,<no>...]      show the tabs of the chosen windows\n"
        "  save <name> <no>[,<no>...]  create or overwrite a snapshot\n"
        "  list                        saved snapshots: <name>\\t<description>\\t<terminal>\n"
        "  show <name>                 content of a snapshot\n"
        "  conflicts <name>            sessions of the snapshot that already run in an open tab\n"
        "  terminals [name]            installed terminals, or the choices for one snapshot\n"
        "  restore <name> [terminal]   reopen the windows and resume the sessions,\n"
        "                              optionally in apple_terminal or iterm2\n"
        "  plan <name> [terminal]      print the AppleScript that restore runs\n"
        "  rename <old> <new>          rename a snapshot\n"
        "  delete <name>               delete a snapshot\n\n"
        "Option: --lang en|de",
        "Agent Snapshots: benannte Snapshots von Terminal-Fenstern mit KI-Agenten\n"
        "(Claude Code, Codex, opencode) in Apple Terminal und iTerm2.\n\n"
        "  groups                      offene Fenster auflisten: <nr>\\t<beschreibung>\\t<vorauswahl>\n"
        "  preview <nr>[,<nr>...]      Tabs der gewählten Fenster anzeigen\n"
        "  save <name> <nr>[,<nr>...]  Snapshot anlegen oder überschreiben\n"
        "  list                        gespeicherte Snapshots: <name>\\t<beschreibung>\\t<terminal>\n"
        "  show <name>                 Inhalt eines Snapshots\n"
        "  conflicts <name>            Sitzungen des Snapshots, die schon in einem offenen Tab laufen\n"
        "  terminals [name]            installierte Terminals oder die Auswahl für einen Snapshot\n"
        "  restore <name> [terminal]   Fenster wieder öffnen und Sitzungen fortsetzen,\n"
        "                              wahlweise in apple_terminal oder iterm2\n"
        "  plan <name> [terminal]      AppleScript ausgeben, das restore ausführt\n"
        "  rename <alt> <neu>          Snapshot umbenennen\n"
        "  delete <name>               Snapshot löschen\n\n"
        "Option: --lang en|de"),
}


def system_language():
    """First preferred language of macOS, falling back to $LANG."""
    try:
        out = subprocess.run(["/usr/bin/defaults", "read", "-g", "AppleLanguages"],
                             capture_output=True, text=True).stdout
        for line in out.splitlines():
            line = line.strip().strip('",')
            if line and line not in "()":
                return "de" if line.lower().startswith("de") else "en"
    except OSError:
        pass
    return "de" if os.environ.get("LANG", "").lower().startswith("de") else "en"


def set_language(lang=None):
    global LANG
    LANG = lang if lang in ("en", "de") else system_language()


def count(n, key):
    """'1 tab' / '3 tabs' in the current language."""
    return "%d %s" % (n, T(key + ("_1" if n == 1 else "_n")))


def T(key, *args):
    text = TEXTS[key][1 if LANG == "de" else 0]
    return text % args if args else text
