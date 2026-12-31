Option Explicit
Dim shell, fso, scriptPath, folder, command
Set shell = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
folder = fso.GetParentFolderName(WScript.ScriptFullName)
scriptPath = fso.BuildPath(folder, "iniciar_jarvis.bat")
command = "/c " & Chr(34) & Chr(34) & scriptPath & Chr(34) & " --hidden" & Chr(34)
shell.Run "cmd.exe " & command, 0, False
