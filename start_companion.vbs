' Antigravity PC Control — Silent Windowless Companion Launcher
Option Explicit

Dim fso, shell, scriptDir, pythonwPath, appPath
Set fso = CreateObject("Scripting.FileSystemObject")
Set shell = CreateObject("WScript.Shell")

scriptDir = fso.GetParentFolderName(WScript.ScriptFullName)

If fso.FileExists(scriptDir & "\companion\.venv\Scripts\pythonw.exe") Then
    pythonwPath = scriptDir & "\companion\.venv\Scripts\pythonw.exe"
    appPath = scriptDir & "\companion\app.py"
ElseIf fso.FileExists(scriptDir & "\.venv\Scripts\pythonw.exe") Then
    pythonwPath = scriptDir & "\.venv\Scripts\pythonw.exe"
    appPath = scriptDir & "\app.py"
Else
    MsgBox "Companion Python .venv not found in " & scriptDir, vbCritical, "Antigravity PC Control"
    WScript.Quit 1
End If

shell.CurrentDirectory = fso.GetParentFolderName(appPath)
shell.Run """" & pythonwPath & """ """ & appPath & """", 0, False
