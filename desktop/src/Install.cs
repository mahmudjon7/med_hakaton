// "O'rnatish": birinchi ochilganda dastur o'zini %LOCALAPPDATA%\Programs\QabulAI ga ko'chiradi, ish stoli va
// Start menyusiga yorliq qo'yadi, brauzer kengaytmasini (exe ichida) yoniga chiqaradi. Admin huquqi kerak emas.
using System;
using System.Diagnostics;
using System.IO;
using System.IO.Compression;
using System.Reflection;

namespace QabulDesktop
{
    public static class Install
    {
        public static string Dir
        {
            get { return Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "Programs", "QabulAI"); }
        }

        public static string ExtensionDir { get { return Path.Combine(Dir, "kengaytma"); } }

        public static void EnsureInstalled()
        {
            string self = Assembly.GetExecutingAssembly().Location;
            string selfDir = Path.GetDirectoryName(self);
            // Ishlab chiquvchi nusxasi (yonida portable.txt) — o'rnatilmaydi
            if (File.Exists(Path.Combine(selfDir, "portable.txt"))) { ExtractExtension(Path.Combine(selfDir, "kengaytma")); return; }
            try
            {
                Directory.CreateDirectory(Dir);
                string target = Path.Combine(Dir, "QabulAI.exe");
                if (!string.Equals(Path.GetFullPath(self), Path.GetFullPath(target), StringComparison.OrdinalIgnoreCase))
                {
                    File.Copy(self, target, true);
                    Shortcut(Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory), "Qabul AI.lnk"), target);
                    string menu = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.Programs), "Qabul AI.lnk");
                    Shortcut(menu, target);
                }
                ExtractExtension(ExtensionDir);
            }
            catch { /* o'rnatib bo'lmasa ham dastur shu joydan ishlayveradi */ }
        }

        public static void ExtractExtension(string dir)
        {
            try
            {
                using (var s = Assembly.GetExecutingAssembly().GetManifestResourceStream("kengaytma.zip"))
                {
                    if (s == null) return;
                    if (Directory.Exists(dir)) Directory.Delete(dir, true);
                    Directory.CreateDirectory(dir);
                    using (var zip = new ZipArchive(s, ZipArchiveMode.Read))
                        foreach (var e in zip.Entries)
                        {
                            string p = Path.GetFullPath(Path.Combine(dir, e.FullName));
                            if (!p.StartsWith(Path.GetFullPath(dir), StringComparison.OrdinalIgnoreCase)) continue;
                            if (e.FullName.EndsWith("/")) { Directory.CreateDirectory(p); continue; }
                            Directory.CreateDirectory(Path.GetDirectoryName(p));
                            e.ExtractToFile(p, true);
                        }
                }
            }
            catch { }
        }

        static void Shortcut(string lnkPath, string target)
        {
            Type t = Type.GetTypeFromProgID("WScript.Shell");
            if (t == null) return;
            object shell = Activator.CreateInstance(t);
            object lnk = t.InvokeMember("CreateShortcut", BindingFlags.InvokeMethod, null, shell, new object[] { lnkPath });
            Type lt = lnk.GetType();
            lt.InvokeMember("TargetPath", BindingFlags.SetProperty, null, lnk, new object[] { target });
            lt.InvokeMember("WorkingDirectory", BindingFlags.SetProperty, null, lnk, new object[] { Path.GetDirectoryName(target) });
            lt.InvokeMember("Description", BindingFlags.SetProperty, null, lnk, new object[] { "Qabul AI — AI-kotib" });
            lt.InvokeMember("Save", BindingFlags.InvokeMethod, null, lnk, null);
        }

        public static void OpenFolder(string dir)
        {
            try { Process.Start("explorer.exe", "\"" + dir + "\""); } catch { }
        }

        public static void OpenBrowserExtensionsPage(string browser)
        {
            try
            {
                if (browser == "chrome") Process.Start("chrome.exe", "chrome://extensions");
                else Process.Start("msedge.exe", "edge://extensions");
            }
            catch { }
        }
    }
}
