-- Launcher of Agent Snapshots. It loads the logic from Application Support, so the app
-- (and its Accessibility permission) does not have to be rebuilt when the logic changes.
on run
	set logicPath to (POSIX path of (path to application support from user domain)) & "Agent Snapshots/app.scpt"
	run script (POSIX file logicPath)
end run
