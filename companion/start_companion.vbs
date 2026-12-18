' Antigravity PC Control — Silent Windowless Companion Launcher (companion/)
Option Explicit

Dim fso, shell, compDir, pythonwPath, appPath
Set fso = CreateObject("Scripting.FileSystemObject")
Set shell = CreateObject("WScript.Shell")

compDir = fso.GetParentFolderName(WScript.ScriptFullName)
pythonwPath = compDir & "\.venv\Scripts\pythonw.exe"
appPath = compDir & "\app.py"

If Not fso.FileExists(pythonwPath) Then
    MsgBox "Companion Python .venv not found at " & pythonwPath, vbCritical, "Antigravity PC Control"
    WScript.Quit 1
End If

shell.CurrentDirectory = compDir
shell.Run """" & pythonwPath & """ """ & appPath & """", 0, False
