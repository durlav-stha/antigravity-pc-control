' Backward-compatible launcher forwarding to Kumari (companion\app.py)
Option Explicit

Dim fso, shell, scriptDir, kumariVbs, pythonwPath, appPath
Set fso = CreateObject("Scripting.FileSystemObject")
Set shell = CreateObject("WScript.Shell")

scriptDir = fso.GetParentFolderName(WScript.ScriptFullName)
kumariVbs = scriptDir & "\start_kumari.vbs"

If fso.FileExists(kumariVbs) Then
    shell.Run "wscript.exe """ & kumariVbs & """", 0, False
    WScript.Quit 0
End If

If fso.FileExists(scriptDir & "\companion\.venv\Scripts\pythonw.exe") Then
    pythonwPath = scriptDir & "\companion\.venv\Scripts\pythonw.exe"
    appPath = scriptDir & "\companion\app.py"
Else
    MsgBox "Kumari Python .venv not found in " & scriptDir, vbCritical, "Kumari"
    WScript.Quit 1
End If

shell.CurrentDirectory = fso.GetParentFolderName(appPath)
shell.Run """" & pythonwPath & """ """ & appPath & """", 0, False
