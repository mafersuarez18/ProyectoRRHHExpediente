' Expedientes RRHH - abre el sistema en el navegador.
' Si el servidor no esta encendido, lo enciende en segundo plano (sin ventana), avisa que se esta encendiendo
' y abre el navegador solo cuando ya responde. Lo usa el acceso directo del escritorio (ver tools\crear_acceso_directo.ps1).
Option Explicit
Dim sh, fso, dir, url, i, aviso
Set sh = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
dir = fso.GetParentFolderName(WScript.ScriptFullName)
url = "http://127.0.0.1:8000"
Const ESPERA_MAX = 180  ' segundos: al prender el equipo, o con poca memoria libre, puede tardar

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

' Ya hay un servidor de este sistema arrancando (p. ej. doble clic en el acceso directo): no se lanza otro.
' Se reconoce por el puerto 8000: otros programas del equipo tambien usan "uvicorn app.main:app" en otros puertos.
Function Arrancando()
  Dim wmi, p
  Arrancando = False
  On Error Resume Next
  Set wmi = GetObject("winmgmts:\\.\root\cimv2")
  For Each p In wmi.ExecQuery("SELECT CommandLine FROM Win32_Process WHERE Name = 'python.exe'")
    If InStr(1, p.CommandLine, "uvicorn", 1) > 0 And InStr(1, p.CommandLine, "--port 8000", 1) > 0 Then Arrancando = True
  Next
  Err.Clear
  On Error GoTo 0
End Function

' PostgreSQL apagado: se intenta encender (solo funciona si Windows lo permite sin ser administrador)
Sub EncenderPostgres()
  Dim wmi, s
  On Error Resume Next
  Set wmi = GetObject("winmgmts:\\.\root\cimv2")
  For Each s In wmi.ExecQuery("SELECT * FROM Win32_Service WHERE Name LIKE 'postgresql%'")
    If s.State <> "Running" Then s.StartService()
  Next
  Err.Clear
  On Error GoTo 0
End Sub

' Ventanita "Encendiendo..." que se cierra sola cuando el sistema abre
Function MostrarAviso()
  Dim f, ruta
  ruta = fso.GetSpecialFolder(2) & "\expedientes_encendiendo.hta"
  Set f = fso.CreateTextFile(ruta, True)
  f.WriteLine "<html><head><title>Expedientes RRHH</title><hta:application border=""dialog"" caption=""yes"" maximizebutton=""no"" minimizebutton=""no"" showintaskbar=""yes"" sysmenu=""yes"" scroll=""no"" />"
  f.WriteLine "<script>window.resizeTo(420,170);window.moveTo((screen.width-420)/2,(screen.height-170)/2);</script></head>"
  f.WriteLine "<body style=""font-family:Segoe UI,Arial;background:#fff;margin:24px;color:#161616"">"
  f.WriteLine "<div style=""font-size:16px;font-weight:600"">Encendiendo el sistema&hellip;</div>"
  f.WriteLine "<div style=""font-size:13px;color:#525252;margin-top:8px"">Se abrir&aacute; solo en el navegador en unos segundos. No hace falta hacer nada m&aacute;s.</div>"
  f.WriteLine "</body></html>"
  f.Close
  Set MostrarAviso = sh.Exec("mshta.exe """ & ruta & """")
End Function

Sub CerrarAviso()
  On Error Resume Next
  If IsObject(aviso) Then
    If aviso.Status = 0 Then aviso.Terminate
  End If
  Err.Clear
  On Error GoTo 0
End Sub

If Not Activo() Then
  If Not fso.FileExists(dir & "\.venv\Scripts\python.exe") Then
    MsgBox "El sistema no esta instalado en este equipo." & vbCrLf & "Ejecute backend\instalar.ps1 primero.", vbExclamation, "Expedientes RRHH"
    WScript.Quit 1
  End If
  If Arrancando() Then
    ' otro clic ya lo esta encendiendo y mostrando el aviso: solo se espera
  Else
    EncenderPostgres
    If Not fso.FolderExists(dir & "\logs") Then fso.CreateFolder dir & "\logs"
    sh.CurrentDirectory = dir
    ' 0 = ventana oculta, False = no esperar. Primero el servidor y despues el aviso, para que un segundo clic ya lo vea arrancando
    sh.Run "cmd /c .venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 >> logs\servidor.log 2>&1", 0, False
    On Error Resume Next
    Set aviso = MostrarAviso()
    On Error GoTo 0
  End If
  For i = 1 To ESPERA_MAX
    WScript.Sleep 1000
    If Activo() Then Exit For
  Next
  CerrarAviso
  If Not Activo() Then
    MsgBox "No se pudo encender el servidor." & vbCrLf & "Verifique que PostgreSQL este encendido y revise backend\logs\servidor.log", vbCritical, "Expedientes RRHH"
    WScript.Quit 1
  End If
End If
sh.Run url
