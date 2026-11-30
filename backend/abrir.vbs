' Expedientes RRHH - abre el sistema en el navegador.
' Si el servidor no esta encendido, lo enciende en segundo plano (sin ventana) y espera a que responda.
' Lo usa el acceso directo del escritorio (ver tools\crear_acceso_directo.ps1).
Option Explicit
Dim sh, fso, dir, url, i
Set sh = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
dir = fso.GetParentFolderName(WScript.ScriptFullName)
url = "http://127.0.0.1:8000"

Function Activo()
  Dim http
  Activo = False
  On Error Resume Next
  Set http = CreateObject("MSXML2.ServerXMLHTTP.6.0")
  http.setTimeouts 1000, 1000, 1000, 2000
  http.Open "GET", url & "/api/salud", False
  http.Send
  If Err.Number = 0 Then Activo = (http.Status = 200)
  Err.Clear
  On Error GoTo 0
End Function

If Not Activo() Then
  If Not fso.FileExists(dir & "\.venv\Scripts\python.exe") Then
    MsgBox "El sistema no esta instalado en este equipo." & vbCrLf & "Ejecute backend\instalar.ps1 primero.", vbExclamation, "Expedientes RRHH"
    WScript.Quit 1
  End If
  If Not fso.FolderExists(dir & "\logs") Then fso.CreateFolder dir & "\logs"
  sh.CurrentDirectory = dir
  ' 0 = ventana oculta, False = no esperar
  sh.Run "cmd /c .venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 >> logs\servidor.log 2>&1", 0, False
  For i = 1 To 60
    WScript.Sleep 500
    If Activo() Then Exit For
  Next
  If Not Activo() Then
    MsgBox "No se pudo encender el servidor." & vbCrLf & "Verifique que PostgreSQL este encendido y revise backend\logs\servidor.log", vbCritical, "Expedientes RRHH"
    WScript.Quit 1
  End If
End If
sh.Run url
