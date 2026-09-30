' drawer.vbs — Buka laci Rodi tanpa jendela console (klik 2x atau pasang di Startup).
Set shell = CreateObject("WScript.Shell")
cmd = """C:\Users\ThinkPad T14\AppData\Local\Programs\Python\Python313\pythonw.exe"" ""D:\01_Development\LifeOS\rodi\drawer.py"" --show"
shell.Run cmd, 0, False
