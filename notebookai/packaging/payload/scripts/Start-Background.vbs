Option Explicit
Dim shell, fs, base, agent, lhm, proc, foundAgent, foundLhm, processes, root, heartbeat, staleSince, isStale, age, terminateResult, sameRoot, maxAge, configuredAge
Set shell = CreateObject("WScript.Shell")
Set fs = CreateObject("Scripting.FileSystemObject")
base = fs.GetParentFolderName(fs.GetParentFolderName(WScript.ScriptFullName))
agent = base & "\NotebookAIAgent.exe"
lhm = base & "\LibreHardwareMonitor\LibreHardwareMonitor.exe"
root = shell.ExpandEnvironmentStrings("%NOTEBOOKAI_ROOT%")
If root = "%NOTEBOOKAI_ROOT%" Or root = "" Then root = shell.ExpandEnvironmentStrings("%APPDATA%") & "\NotebookAI\NotebookAI_runtime"
heartbeat = root & "\agent-status.json"
maxAge = 180
configuredAge = shell.ExpandEnvironmentStrings("%NOTEBOOKAI_WATCHDOG_SECONDS%")
If IsNumeric(configuredAge) Then
    If CDbl(configuredAge) >= 10 And CDbl(configuredAge) <= 3600 Then maxAge = CLng(configuredAge)
End If
shell.CurrentDirectory = base
staleSince = Empty

' A PID alone is not evidence of progress. Restart only our own executable
' after an extended period without a fresh heartbeat. A healthy but blocked
' writer keeps its heartbeat alive and retries the durable queue.
Do While fs.FileExists(WScript.ScriptFullName) And fs.FileExists(agent)
    foundAgent = False
    foundLhm = False
    isStale = True
    On Error Resume Next
    If fs.FileExists(heartbeat) Then
        age = DateDiff("s", fs.GetFile(heartbeat).DateLastModified, Now)
        If age >= 0 And age < maxAge Then isStale = False
    End If
    If isStale Then
        If IsEmpty(staleSince) Then staleSince = Now
    Else
        staleSince = Empty
    End If
    Set processes = Nothing
    Err.Clear
    Set processes = GetObject("winmgmts:root\cimv2").ExecQuery("SELECT Name,ExecutablePath,ProcessId,CommandLine FROM Win32_Process WHERE Name='NotebookAIAgent.exe' OR Name='LibreHardwareMonitor.exe'")
    If Err.Number = 0 Then
        For Each proc In processes
            If LCase(proc.Name) = "librehardwaremonitor.exe" Then foundLhm = True
            If LCase(proc.Name) = "notebookaiagent.exe" Then
                If IsNull(proc.ExecutablePath) Then
                    ' Cannot safely identify or terminate an inaccessible process.
                    foundAgent = True
                ElseIf LCase(proc.ExecutablePath) = LCase(agent) Then
                    sameRoot = True
                    If Not IsNull(proc.CommandLine) Then
                        If InStr(1, proc.CommandLine, "--root", vbTextCompare) > 0 Then
                            sameRoot = InStr(1, Replace(proc.CommandLine, """", "") & " ", "--root " & root & " ", vbTextCompare) > 0
                        End If
                    End If
                    If sameRoot Then
                        foundAgent = True
                        If isStale And Not IsEmpty(staleSince) Then
                            If DateDiff("s", staleSince, Now) >= maxAge And Not IsNull(proc.CommandLine) Then
                                terminateResult = proc.Terminate()
                            End If
                        End If
                    End If
                End If
            End If
        Next
        If fs.FileExists(lhm) And Not foundLhm Then shell.Run """" & lhm & """", 0, False
        If Not foundAgent Then
            shell.Run """" & agent & """ --monitor --minutes 0 --root """ & root & """", 0, False
            staleSince = Now
        End If
    End If
    Err.Clear
    On Error GoTo 0
    WScript.Sleep 10000
Loop
