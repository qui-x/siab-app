Option Explicit
Dim shell, app, exe, cmd, root
Set shell = CreateObject("WScript.Shell")
app = CreateObject("Scripting.FileSystemObject").GetParentFolderName(WScript.ScriptFullName)
app = CreateObject("Scripting.FileSystemObject").GetParentFolderName(app)
exe = app & "\NotebookAIAgent.exe"
If Not CreateObject("Scripting.FileSystemObject").FileExists(exe) Then WScript.Quit 2
root = shell.ExpandEnvironmentStrings("%NOTEBOOKAI_ROOT%")
If root = "%NOTEBOOKAI_ROOT%" Or root = "" Then root = shell.ExpandEnvironmentStrings("%APPDATA%") & "\NotebookAI\NotebookAI_runtime"
cmd = """" & exe & """ --monitor --minutes 0 --root """ & root & """"
shell.CurrentDirectory = app
shell.Run cmd, 0, False
