using System;
using System.Diagnostics;
using System.IO;
using System.Windows.Forms;

class Program
{
    [STAThread]
    static int Main(string[] args)
    {
        string baseDir = AppDomain.CurrentDomain.BaseDirectory.TrimEnd('\\', '/');
        string pywExe = Path.Combine(baseDir, "runtime", "pythonw.exe");
        string appPy = Path.Combine(baseDir, "app", "desktop_app.py");

        if (!File.Exists(pywExe) || !File.Exists(appPy))
        {
            MessageBox.Show(
                "未找到核心运行组件 (runtime 或 app 文件夹)！\n\n" +
                "1. 请确保已将压缩包【完整解压】后再运行（不要直接在压缩包预览窗口内双击）；\n" +
                "2. 请勿将此 EXE 单独拖到桌面，如需桌面图标请双击同目录下的『创建桌面快捷方式.bat』。",
                "MatAnyone 2 启动提示",
                MessageBoxButtons.OK,
                MessageBoxIcon.Warning
            );
            return 1;
        }

        ProcessStartInfo psi = new ProcessStartInfo();
        psi.FileName = pywExe;
        string extraArgs = args.Length > 0 ? " " + string.Join(" ", args) : "";
        psi.Arguments = "-s \"" + appPy + "\"" + extraArgs;
        psi.WorkingDirectory = Path.Combine(baseDir, "app");
        psi.UseShellExecute = false;
        psi.CreateNoWindow = true;

        psi.EnvironmentVariables.Remove("PYTHONHOME");
        psi.EnvironmentVariables.Remove("PYTHONPATH");
        psi.EnvironmentVariables["PYTHONNOUSERSITE"] = "1";
        psi.EnvironmentVariables["PYTHONUTF8"] = "1";
        psi.EnvironmentVariables["TCL_LIBRARY"] = Path.Combine(baseDir, "runtime", "tcl", "tcl8.6");
        psi.EnvironmentVariables["TK_LIBRARY"] = Path.Combine(baseDir, "runtime", "tcl", "tk8.6");

        string oldPath = Environment.GetEnvironmentVariable("PATH") ?? "";
        psi.EnvironmentVariables["PATH"] =
            Path.Combine(baseDir, "runtime", "Scripts") + ";" +
            Path.Combine(baseDir, "runtime") + ";" +
            oldPath;

        try
        {
            Process proc = Process.Start(psi);
            if (Array.IndexOf(args, "--selftest") >= 0 && proc != null)
            {
                proc.WaitForExit();
                return proc.ExitCode;
            }
            return 0;
        }
        catch (Exception ex)
        {
            MessageBox.Show("启动失败：\n" + ex.Message, "MatAnyone 2 错误", MessageBoxButtons.OK, MessageBoxIcon.Error);
            return 2;
        }
    }
}
