Option Explicit
Dim shell, fs, base, agent, lhm, proc, foundAgent, foundLhm, processes
Set shell = CreateObject("WScript.Shell")
Set fs = CreateObject("Scripting.FileSystemObject")
base = fs.GetParentFolderName(fs.GetParentFolderName(WScript.ScriptFullName))
agent = base & "\NotebookAIAgent.exe"
lhm = base & "\LibreHardwareMonitor\LibreHardwareMonitor.exe"
shell.CurrentDirectory = base

' O processo supervisor permanece independente da janela do NotebookAI.
' A cada ciclo, reinicia os coletores caso tenham parado.
Do While fs.FileExists(WScript.ScriptFullName) And fs.FileExists(agent)
    foundAgent = False
    foundLhm = False
    Set processes = Nothing
    On Error Resume Next
    Set processes = GetObject("winmgmts:root\cimv2").ExecQuery("SELECT Name FROM Win32_Process WHERE Name='NotebookAIAgent.exe' OR Name='LibreHardwareMonitor.exe'")
    If Err.Number = 0 Then
        For Each proc In processes
            If LCase(proc.Name) = "notebookaiagent.exe" Then foundAgent = True
            If LCase(proc.Name) = "librehardwaremonitor.exe" Then foundLhm = True
        Next
        If Err.Number = 0 Then
            If fs.FileExists(lhm) And Not foundLhm Then shell.Run """" & lhm & """", 0, False
            If Not foundAgent Then shell.Run """" & agent & """ --monitor --minutes 0 --root """ & shell.ExpandEnvironmentStrings("%APPDATA%") & "\NotebookAI\NotebookAI_runtime" & """", 0, False
        End If
    End If
    Err.Clear
    On Error GoTo 0
    WScript.Sleep 10000
Loop
