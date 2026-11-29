Option Explicit
Dim shell, fs, base, agent, lhm, proc, foundAgent, foundLhm
Set shell = CreateObject("WScript.Shell")
Set fs = CreateObject("Scripting.FileSystemObject")
base = fs.GetParentFolderName(fs.GetParentFolderName(WScript.ScriptFullName))
agent = base & "\NotebookAIAgent.exe"
lhm = base & "\LibreHardwareMonitor\LibreHardwareMonitor.exe"
foundAgent = False
foundLhm = False
On Error Resume Next
For Each proc In GetObject("winmgmts:root\cimv2").ExecQuery("SELECT Name FROM Win32_Process WHERE Name='NotebookAIAgent.exe' OR Name='LibreHardwareMonitor.exe'")
    If LCase(proc.Name) = "notebookaiagent.exe" Then foundAgent = True
    If LCase(proc.Name) = "librehardwaremonitor.exe" Then foundLhm = True
Next
On Error GoTo 0
shell.CurrentDirectory = base
If fs.FileExists(lhm) And Not foundLhm Then shell.Run """" & lhm & """", 0, False
If fs.FileExists(agent) And Not foundAgent Then shell.Run """" & agent & """ --monitor --minutes 0 --root """ & shell.ExpandEnvironmentStrings("%APPDATA%") & "\NotebookAI\NotebookAI_runtime" & """", 0, False
