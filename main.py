
import ctypes
import sys
import wx
from models import ImageRect
from main_frame import MainFrame

def _enable_windows_dpi_awareness() -> None:
    if sys.platform != "win32":
        return
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
        return
    except Exception:
        pass
    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass

_enable_windows_dpi_awareness()

class App(wx.App):
    def OnInit(self) -> bool:
        frame = MainFrame()
        frame.Show(True)
        return True

if __name__ == "__main__":
    app = App(False)
    app.MainLoop()
