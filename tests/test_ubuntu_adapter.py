import importlib.util, pathlib, unittest
from unittest.mock import Mock, patch
p=pathlib.Path(__file__).resolve().parents[1]/"client"/"voicelink-ubuntu.py"
spec=importlib.util.spec_from_file_location("linux_agent",p)
agent=importlib.util.module_from_spec(spec);spec.loader.exec_module(agent)

class AdapterTests(unittest.TestCase):
    @patch.dict(agent.os.environ,{"DISPLAY":":0","XDG_SESSION_TYPE":"x11"},clear=True)
    @patch.object(agent.shutil,"which",return_value="/usr/bin/test")
    @patch.object(agent.subprocess,"run")
    @patch.object(agent.subprocess,"check_output",return_value="100\n")
    def test_x11_normal_and_terminal(self,focus,run,which):
        desktop=agent.Desktop(True)
        self.assertEqual(desktop.modes,["clipboard","normal","terminal"])
        text="中文 abc"
        self.assertEqual(desktop.deliver({"mode":"terminal","text":text})[0],"paste_requested")
        self.assertEqual(run.call_args_list[0].args[0],["xclip","-selection","clipboard","-in"])
        self.assertEqual(run.call_args_list[0].kwargs["input"],text.encode())
        self.assertEqual(run.call_args_list[1].args[0],["xdotool","key","ctrl+shift+v"])
        focus.side_effect=["100","101"]
        run.reset_mock()
        self.assertEqual(desktop.deliver({"mode":"normal","text":text})[0],"clipboard_ready")
        self.assertEqual(run.call_count,1)
    @patch.dict(agent.os.environ,{"WAYLAND_DISPLAY":"wayland-0","XDG_SESSION_TYPE":"wayland"},clear=True)
    @patch.object(agent.shutil,"which",return_value="/usr/bin/test")
    @patch.object(agent.subprocess,"run")
    def test_wayland_default_clipboard(self,run,which):
        desktop=agent.Desktop(True)
        self.assertEqual(desktop.modes,["clipboard"])
        self.assertEqual(desktop.deliver({"mode":"clipboard","text":"两行\n第二行"})[0],"clipboard_ready")
        self.assertEqual(run.call_args.args[0],["wl-copy","--type","text/plain;charset=utf-8"])
        self.assertEqual(desktop.deliver({"mode":"normal","text":"x"})[0],"failed")
        self.assertEqual(run.call_count,1)

    @patch.dict(agent.os.environ,{"WAYLAND_DISPLAY":"wayland-0","XDG_SESSION_TYPE":"wayland"},clear=True)
    @patch.object(agent.shutil,"which",return_value="/usr/bin/test")
    @patch.object(agent.subprocess,"run")
    def test_wayland_direct_input_without_repair_and_revoked_permission(self,run,which):
        keyboard=Mock()
        with patch.object(agent.Desktop,"open_wayland_keyboard",return_value=keyboard):
            desktop=agent.Desktop(False,direct_input=True)
        self.assertEqual(desktop.modes,["clipboard","normal","terminal"])
        self.assertEqual(desktop.deliver({"mode":"terminal","text":"输入到终端"})[0],"paste_requested")
        keyboard.paste.assert_called_once_with(terminal=True)
        self.assertEqual(run.call_args.kwargs["input"],"输入到终端".encode())
        keyboard.paste.side_effect=RuntimeError("authorization revoked")
        self.assertEqual(desktop.deliver({"mode":"normal","text":"保留这句"})[0],"clipboard_ready")
        self.assertEqual(desktop.modes,["clipboard"])
        keyboard.close.assert_called_once()

    @patch.dict(agent.os.environ,{"DISPLAY":":0","XDG_SESSION_TYPE":"x11"},clear=True)
    @patch.object(agent.shutil,"which",return_value="/usr/bin/test")
    @patch.object(agent.subprocess,"run")
    @patch.object(agent.subprocess,"check_output",return_value="100\n")
    @patch.object(agent.time,"sleep")
    def test_x11_submit_enter_and_focus_guard(self,sleep,focus,run,which):
        desktop=agent.Desktop(True)
        self.assertEqual(desktop.deliver({"mode":"terminal","text":"执行检查","submit":True})[0],"submit_requested")
        self.assertEqual(run.call_args_list[1].args[0],["xdotool","key","ctrl+shift+v"])
        self.assertEqual(run.call_args_list[2].args[0],["xdotool","key","Return"])
        self.assertEqual(desktop.deliver({"mode":"clipboard","text":"剪贴板","submit":True})[0],"failed")
        run.reset_mock()
        focus.side_effect=["100","100","200"]
        status,detail=desktop.deliver({"mode":"normal","text":"焦点变了","submit":True})
        self.assertEqual(status,"paste_requested")
        self.assertIn("回车",detail)
        self.assertEqual(run.call_count,2)

    @patch.dict(agent.os.environ,{"WAYLAND_DISPLAY":"wayland-0","XDG_SESSION_TYPE":"wayland"},clear=True)
    @patch.object(agent.shutil,"which",return_value="/usr/bin/test")
    @patch.object(agent.subprocess,"run")
    @patch.object(agent.time,"sleep")
    def test_wayland_submit_enter_and_revoked_permission(self,sleep,run,which):
        keyboard=Mock()
        with patch.object(agent.Desktop,"open_wayland_keyboard",return_value=keyboard):
            desktop=agent.Desktop(False,direct_input=True)
        self.assertEqual(desktop.deliver({"mode":"terminal","text":"直接回车","submit":True})[0],"submit_requested")
        keyboard.paste.assert_called_once_with(terminal=True)
        keyboard.enter.assert_called_once_with()
        keyboard.enter.side_effect=RuntimeError("authorization revoked")
        status,detail=desktop.deliver({"mode":"normal","text":"回车失败","submit":True})
        self.assertEqual(status,"paste_requested")
        self.assertIn("回车",detail)
        self.assertEqual(desktop.modes,["clipboard"])
        keyboard.close.assert_called_once()

if __name__=="__main__":unittest.main()
