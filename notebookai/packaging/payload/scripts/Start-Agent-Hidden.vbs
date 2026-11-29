Option Explicit

Dim shell
Dim app
Dim exe
Dim cmd

Set shell = CreateObject("WScript.Shell")

app = CreateObject("Scripting.FileSystemObject").GetParentFolderName(WScript.ScriptFullName)
app = CreateObject("Scripting.FileSystemObject").GetParentFolderName(app)

exe = app & "\NotebookAIAgent.exe"

If Not CreateObject("Scripting.FileSystemObject").FileExists(exe) Then
    WScript.Quit 2
End If

cmd = """" & exe & """ --monitor --minutes 0"

shell.CurrentDirectory = app
shell.Run cmd, 0, False

WScript.Quit 0