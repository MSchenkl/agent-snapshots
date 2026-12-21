-- Agent Snapshots: Dock app for named snapshots of terminal windows running AI coding agents.
-- Source of the app logic. install.sh compiles it to
-- ~/Library/Application Support/Agent Snapshots/app.scpt, which the launcher app loads at run time.
-- Texts follow the first preferred language of macOS (German, otherwise English).

use AppleScript version "2.4"
use scripting additions
use framework "Foundation"
use framework "AppKit"

property appTitle : "Agent Snapshots"
property lang : "en"
property toolPath : ""

-- Controls of the restore dialog, only set while it is open (see pickRestore)
property uiPopup : missing value
property uiRadios : {}
property uiKeys : {}
property uiTitles : {}
property uiSaved : {}

on run
	set toolPath to (POSIX path of (path to application support from user domain)) & "Agent Snapshots/agent_snapshots.py"
	set lang to detectLanguage()
	repeat
		set actions to {L("Restore", "Wiederherstellen"), L("Create snapshot", "Snapshot erstellen"), L("Update snapshot", "Snapshot aktualisieren"), L("Show", "Anzeigen"), L("Rename", "Umbenennen"), L("Delete", "Löschen")}
		set picked to choose from list actions with title appTitle with prompt L("What would you like to do?", "Was möchtest du tun?") default items {item 1 of actions} OK button name L("Continue", "Weiter") cancel button name L("Quit", "Beenden")
		if picked is false then exit repeat
		set act to indexOf(item 1 of picked, actions)
		try
			if act is 1 then
				restoreSnapshot()
			else if act is 2 then
				createSnapshot("")
			else if act is 3 then
				set n to pickSnapshot(L("Which snapshot should be overwritten with the current state?", "Welchen Snapshot mit dem aktuellen Stand überschreiben?"))
				if n is not "" then createSnapshot(n)
			else if act is 4 then
				set n to pickSnapshot(L("Which snapshot do you want to see?", "Welchen Snapshot anzeigen?"))
				if n is not "" then display dialog tool("show " & quoted form of n) with title appTitle buttons {"OK"} default button 1
			else if act is 5 then
				set n to pickSnapshot(L("Which snapshot do you want to rename?", "Welchen Snapshot umbenennen?"))
				if n is not "" then
					set newName to text returned of (display dialog L("New name for “", "Neuer Name für „") & n & L("”:", "“:") default answer n with title appTitle buttons {L("Cancel", "Abbrechen"), "OK"} default button "OK" cancel button 1)
					display dialog tool("rename " & quoted form of n & " " & quoted form of newName) with title appTitle buttons {"OK"} default button 1
				end if
			else if act is 6 then
				set n to pickSnapshot(L("Which snapshot do you want to delete?", "Welchen Snapshot löschen?"))
				if n is not "" then
					display dialog L("Really delete snapshot “", "Snapshot „") & n & L("”?", "“ wirklich löschen?") with title appTitle buttons {L("Cancel", "Abbrechen"), L("Delete", "Löschen")} default button 1 cancel button 1 with icon caution
					display dialog tool("delete " & quoted form of n) with title appTitle buttons {"OK"} default button 1
				end if
			end if
		on error errMsg number errNum
			if errNum is not -128 then display dialog errMsg with title appTitle buttons {"OK"} default button 1 with icon stop
		end try
	end repeat
end run

-- English or German text, depending on the system language
on L(en, de)
	if lang is "de" then return de
	return en
end L

on detectLanguage()
	try
		set firstLang to do shell script "/usr/bin/defaults read -g AppleLanguages | /usr/bin/sed -n 2p"
		if firstLang contains "\"de" then return "de"
	end try
	return "en"
end detectLanguage

on tool(args)
	return do shell script "/usr/bin/python3 " & quoted form of toolPath & " --lang " & lang & " " & args
end tool

on indexOf(theItem, theList)
	repeat with i from 1 to count of theList
		if item i of theList is theItem then return i
	end repeat
	return 0
end indexOf

on splitLines(t)
	if t is "" then return {}
	return paragraphs of t
end splitLines

on fieldOf(lineText, idx)
	set AppleScript's text item delimiters to tab
	set parts to text items of lineText
	set AppleScript's text item delimiters to ""
	return item idx of parts
end fieldOf

-- Returns the name of the chosen snapshot or ""
on pickSnapshot(promptText)
	set rows to splitLines(tool("list"))
	if rows is {} then
		display dialog L("There are no snapshots yet.", "Es gibt noch keine Snapshots.") with title appTitle buttons {"OK"} default button 1
		return ""
	end if
	set labels to {}
	repeat with r in rows
		set end of labels to fieldOf(r, 1) & "  —  " & fieldOf(r, 2)
	end repeat
	set picked to choose from list labels with title appTitle with prompt promptText OK button name L("Select", "Auswählen") cancel button name L("Back", "Zurück")
	if picked is false then return ""
	set i to indexOf(item 1 of picked, labels)
	if i is 0 then return ""
	return fieldOf(item i of rows, 1)
end pickSnapshot

-- existingName = "" creates a new snapshot, otherwise that snapshot is overwritten
on createSnapshot(existingName)
	set rows to splitLines(tool("groups"))
	if rows is {} then
		display dialog L("No terminal windows found.", "Keine Terminal-Fenster gefunden.") with title appTitle buttons {"OK"} default button 1
		return
	end if
	set labels to {}
	set ticked to {}
	repeat with r in rows
		set end of labels to fieldOf(r, 2)
		-- third field: 1 = tick in advance (windows with a running agent)
		if fieldOf(r, 3) is "1" then set end of ticked to fieldOf(r, 2)
	end repeat
	if ticked is {} then set ticked to {item 1 of labels}
	set picked to choose from list labels with title appTitle with prompt L("Which windows belong in the snapshot? (⌘-click for several)", "Welche Fenster sollen in den Snapshot? (Mehrfachauswahl mit ⌘)") default items ticked OK button name L("Continue", "Weiter") cancel button name L("Back", "Zurück") with multiple selections allowed
	if picked is false then return
	set nums to {}
	repeat with p in picked
		set i to indexOf(p as text, labels)
		if i is not 0 then set end of nums to fieldOf(item i of rows, 1)
	end repeat
	set AppleScript's text item delimiters to ","
	set spec to nums as text
	set AppleScript's text item delimiters to ""
	set prev to tool("preview " & spec)
	if existingName is "" then
		set snapName to text returned of (display dialog prev & return & return & L("Name of the snapshot:", "Name des Snapshots:") default answer "" with title appTitle buttons {L("Cancel", "Abbrechen"), L("Save", "Speichern")} default button 2 cancel button 1)
		if snapName is "" then return
		repeat with r in splitLines(tool("list"))
			if fieldOf(r, 1) is snapName then
				display dialog L("A snapshot named “", "Es gibt schon einen Snapshot „") & snapName & L("” already exists. Overwrite it?", "“. Überschreiben?") with title appTitle buttons {L("Cancel", "Abbrechen"), L("Overwrite", "Überschreiben")} default button 1 cancel button 1 with icon caution
			end if
		end repeat
	else
		set snapName to existingName
		display dialog prev & return & return & L("Overwrite snapshot “", "Snapshot „") & snapName & L("” with this state?", "“ mit diesem Stand überschreiben?") with title appTitle buttons {L("Cancel", "Abbrechen"), L("Overwrite", "Überschreiben")} default button 2 cancel button 1
	end if
	display dialog tool("save " & quoted form of snapName & " " & spec) with title appTitle buttons {"OK"} default button 1
end createSnapshot

-- Restore dialog: snapshot list and, below it, radio buttons for the terminal, in one window.
-- "choose from list" cannot hold extra controls, so this one is built with AppKit.
-- Returns {snapshot name, terminal key}, or {"", ""} if the user went back.
on pickRestore()
	set rows to splitLines(tool("list"))
	if rows is {} then
		display dialog L("There are no snapshots yet.", "Es gibt noch keine Snapshots.") with title appTitle buttons {"OK"} default button 1
		return {"", ""}
	end if
	set labels to {}
	set uiSaved to {}
	repeat with r in rows
		set end of labels to fieldOf(r, 1) & "  —  " & fieldOf(r, 2)
		set end of uiSaved to fieldOf(r, 3)
	end repeat
	set uiKeys to {}
	set uiTitles to {}
	repeat with r in splitLines(tool("terminals"))
		set end of uiKeys to fieldOf(r, 1)
		set end of uiTitles to fieldOf(r, 2)
	end repeat
	-- With one terminal installed there is nothing to choose.
	set showTerminals to (count of uiKeys) > 1
	-- Last radio button: only shown for a snapshot with windows from several terminals.
	set end of uiKeys to "saved"
	set end of uiTitles to L("As saved (mixed)", "Wie gespeichert (gemischt)")
	set n to count of uiKeys
	set boxWidth to 420
	set boxHeight to 26
	if showTerminals then set boxHeight to 26 + 16 + 20 + 22 * n
	
	set box to current application's NSView's alloc()'s initWithFrame:{{0, 0}, {boxWidth, boxHeight}}
	set uiPopup to current application's NSPopUpButton's alloc()'s initWithFrame:{{0, boxHeight - 26}, {boxWidth, 26}} pullsDown:false
	uiPopup's addItemsWithTitles:labels
	uiPopup's setTarget:me
	uiPopup's setAction:"snapshotChanged:"
	box's addSubview:uiPopup
	set uiRadios to {}
	if showTerminals then
		set caption to current application's NSTextField's labelWithString:L("Open in:", "Öffnen in:")
		caption's setFrame:{{0, boxHeight - 26 - 16 - 18}, {boxWidth, 18}}
		box's addSubview:caption
		repeat with i from 1 to n
			set rb to current application's NSButton's alloc()'s initWithFrame:{{0, boxHeight - 26 - 16 - 20 - 22 * i}, {boxWidth, 20}}
			rb's setButtonType:4 -- NSButtonTypeRadio; buttons with the same action in one view form a group
			rb's setTitle:(item i of uiTitles)
			rb's setTarget:me
			rb's setAction:"terminalPicked:"
			box's addSubview:rb
			set end of uiRadios to rb
		end repeat
		my snapshotChanged:(missing value)
	end if
	
	set alert to current application's NSAlert's alloc()'s init()
	alert's setMessageText:L("Which snapshot do you want to restore?", "Welchen Snapshot wiederherstellen?")
	alert's addButtonWithTitle:L("Restore", "Wiederherstellen")
	alert's addButtonWithTitle:L("Back", "Zurück")
	alert's setAccessoryView:box
	current application's NSApp's activateIgnoringOtherApps:true
	set answer to (alert's runModal()) as integer
	
	set idx to ((uiPopup's indexOfSelectedItem()) as integer) + 1
	set termKey to "saved"
	repeat with i from 1 to count of uiRadios
		if (((item i of uiRadios)'s state()) as integer) is 1 then set termKey to item i of uiKeys
	end repeat
	set uiPopup to missing value
	set uiRadios to {}
	if answer is not 1000 then return {"", ""} -- 1000 = first button
	return {fieldOf(item idx of rows, 1), termKey}
end pickRestore

-- Called when another snapshot is picked: preselect the terminal it was saved in.
on snapshotChanged:sender
	if uiRadios is {} then return
	set idx to ((uiPopup's indexOfSelectedItem()) as integer) + 1
	set savedKey to item idx of uiSaved
	set n to count of uiRadios
	(item n of uiRadios)'s setHidden:(savedKey is not "saved")
	set pick to 0
	repeat with i from 1 to n
		if item i of uiKeys is savedKey then set pick to i
	end repeat
	if pick is 0 then set pick to 1 -- saved in a terminal that is not installed any more
	repeat with i from 1 to n
		set radioTitle to item i of uiTitles
		if i < n and item i of uiKeys is savedKey then set radioTitle to radioTitle & L(" (as saved)", " (wie gespeichert)")
		(item i of uiRadios)'s setTitle:radioTitle
		if i is pick then
			(item i of uiRadios)'s setState:1
		else
			(item i of uiRadios)'s setState:0
		end if
	end repeat
end snapshotChanged:

-- Radio buttons need a common action to work as a group; nothing else to do here.
on terminalPicked:sender
end terminalPicked:

on restoreSnapshot()
	set {n, termKey} to pickRestore()
	if n is "" then return
	set c to tool("conflicts " & quoted form of n)
	if c is not "" then
		display dialog L("These sessions already run in an open tab:", "Diese Sitzungen laufen schon in einem offenen Tab:") & return & return & c & return & return & L("Open them a second time anyway? (Write in one tab only.)", "Trotzdem ein zweites Mal öffnen? (Nur in einem Tab schreiben.)") with title appTitle buttons {L("Cancel", "Abbrechen"), L("Open anyway", "Trotzdem öffnen")} default button 1 cancel button 1 with icon caution
	end if
	-- The Python tool opens the windows with a separate osascript process. Running that script
	-- here with "run script" does not work: on recent macOS, Terminal rejects "do script"
	-- (error -1708) in any process that has already used a scripting addition command such as
	-- "display dialog". macOS still counts this app as the one responsible, so its own
	-- Accessibility permission is what matters for opening tabs.
	set msg to tool("restore " & quoted form of n & " " & quoted form of termKey)
	activate
	display dialog msg with title appTitle buttons {"OK"} default button 1
end restoreSnapshot
