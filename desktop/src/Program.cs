// Qabul AI desktop: kirish nuqtasi. Argumentsiz — oyna (shifokor uchun); argument bilan — sinov buyruqlari.
//   QabulAI.exe                         — dastur oynasi
//   QabulAI.exe list | scan "<oyna>" | fill "<oyna>" <fayl.json>
using System;
using System.IO;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;
using System.Windows.Forms;

namespace QabulDesktop
{
    public static class Program
    {
        [DllImport("user32.dll")] static extern bool SetProcessDPIAware();
        [DllImport("kernel32.dll")] static extern bool AttachConsole(int pid);

        [STAThread]
        public static int Main(string[] args)
        {
            if (args.Length == 1 && args[0] == "--test")
            {
                // Ishlab chiquvchi sinovi: o'rnatmaydi, ochiq nusxaga va uning kirishiga tegmaydi
                Settings.TestDir = Path.Combine(Path.GetTempPath(), "QabulAI-test");
                try { SetProcessDPIAware(); } catch { }
                Application.EnableVisualStyles();
                Application.SetCompatibleTextRenderingDefault(false);
                Application.Run(new MainForm());
                return 0;
            }
            if (args.Length > 0) { AttachConsole(-1); return Cli(args); }
            bool created;
            using (var mutex = new Mutex(true, "QabulAI.Desktop.Single", out created))
            {
                if (!created) { MessageBox.Show("Qabul AI allaqachon ochiq.", "Qabul AI"); return 0; }
                try { SetProcessDPIAware(); } catch { }
                Application.EnableVisualStyles();
                Application.SetCompatibleTextRenderingDefault(false);
                Install.EnsureInstalled();
                Application.Run(new MainForm());
            }
            return 0;
        }

        static int Cli(string[] args)
        {
            Console.OutputEncoding = Encoding.UTF8;
            if (args[0] == "list")
            {
                foreach (var n in Scanner.ListWindows()) Console.WriteLine(n);
                return 0;
            }
            if (args.Length < 2) { Console.Error.WriteLine("Foydalanish: scan|fill \"oyna nomi\" [fayl.json]"); return 2; }
            var win = Scanner.FindWindow(args[1]);
            if (win == null) { Console.Error.WriteLine("Oyna topilmadi: " + args[1]); return 3; }
            Scanner.TargetWindow = new IntPtr(win.Current.NativeWindowHandle);
            var fields = Scanner.Scan(win);
            if (args[0] == "scan")
            {
                Console.WriteLine(Json.Fields(win.Current.Name, fields));
                return 0;
            }
            if (args[0] == "fill" && args.Length >= 3)
            {
                var pairs = MiniJson.ParsePairs(File.ReadAllText(args[2], Encoding.UTF8));
                foreach (var kv in pairs)
                {
                    Field target = null;
                    foreach (var f in fields) if (f.Key == kv.Key) { target = f; break; }
                    if (target == null) { Console.WriteLine(kv.Key + " -> topilmadi"); continue; }
                    Console.WriteLine("[" + target.Index + "] " + target.Label + " -> " + Scanner.Fill(target, kv.Value));
                    Thread.Sleep(120);
                }
                return 0;
            }
            Console.Error.WriteLine("Noma'lum buyruq");
            return 2;
        }
    }
}
