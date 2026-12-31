' Cria o icone J.A.R.V.I.S na area de trabalho. Coloque este arquivo na pasta do Jarvis e de dois cliques.
' Com "--silencioso" (usado na primeira execucao do app): nao mostra mensagens.
Option Explicit
Dim shell, fso, pasta, atalho, silencioso
Set shell = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
pasta = fso.GetParentFolderName(WScript.ScriptFullName)
silencioso = False
If WScript.Arguments.Count > 0 Then
  If LCase(WScript.Arguments(0)) = "--silencioso" Then silencioso = True
End If

If Not fso.FileExists(fso.BuildPath(pasta, "iniciar_jarvis.vbs")) Then
  If Not silencioso Then MsgBox "Coloque este arquivo dentro da pasta do Jarvis (onde esta o iniciar_jarvis.bat) e tente de novo.", 48, "Jarvis"
  WScript.Quit 1
End If

On Error Resume Next
Set atalho = shell.CreateShortcut(fso.BuildPath(shell.SpecialFolders("Desktop"), "J.A.R.V.I.S.lnk"))
atalho.TargetPath = shell.ExpandEnvironmentStrings("%SystemRoot%\System32\wscript.exe")
atalho.Arguments = Chr(34) & fso.BuildPath(pasta, "iniciar_jarvis.vbs") & Chr(34)
atalho.WorkingDirectory = pasta
atalho.IconLocation = fso.BuildPath(pasta, "jarvis.ico") & ",0"
atalho.Save
If Err.Number <> 0 Then
  If Not silencioso Then MsgBox "Nao foi possivel criar o atalho: " & Err.Description, 48, "Jarvis"
  WScript.Quit 1
End If
On Error GoTo 0

If Not silencioso Then MsgBox "Pronto! O icone J.A.R.V.I.S esta na area de trabalho.", 64, "J.A.R.V.I.S"
