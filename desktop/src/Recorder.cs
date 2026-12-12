// Mikrofondan yozish: Windows MCI (winmm) — qo'shimcha kutubxonasiz. WAV, 16 kHz, mono, 16 bit (~2 MB/daqiqa).
using System;
using System.IO;
using System.Runtime.InteropServices;
using System.Text;

namespace QabulDesktop
{
    public class Recorder
    {
        [DllImport("winmm.dll", CharSet = CharSet.Unicode, EntryPoint = "mciSendStringW")]
        static extern int mciSendString(string command, StringBuilder ret, int retLen, IntPtr hwnd);
        [DllImport("winmm.dll", CharSet = CharSet.Unicode, EntryPoint = "mciGetErrorStringW")]
        static extern bool mciGetErrorString(int err, StringBuilder buf, int len);
        [DllImport("winmm.dll")] static extern int waveInGetNumDevs();

        const string Alias = "qabulrec";
        public bool Recording { get; private set; }
        public DateTime Started { get; private set; }

        static void Cmd(string c)
        {
            int err = mciSendString(c, null, 0, IntPtr.Zero);
            if (err != 0)
            {
                var sb = new StringBuilder(256);
                mciGetErrorString(err, sb, sb.Capacity);
                throw new Exception(sb.ToString());
            }
        }

        public static bool HasMicrophone() { try { return waveInGetNumDevs() > 0; } catch { return true; } }

        public void Start()
        {
            if (!HasMicrophone()) throw new Exception("Mikrofon topilmadi. Mikrofonni ulang.");
            mciSendString("close " + Alias, null, 0, IntPtr.Zero);
            Cmd("open new type waveaudio alias " + Alias);
            try
            {
                Cmd("set " + Alias + " bitspersample 16 samplespersec 16000 channels 1 bytespersec 32000 alignment 2");
                Cmd("record " + Alias);
            }
            catch { mciSendString("close " + Alias, null, 0, IntPtr.Zero); throw; }
            Recording = true;
            Started = DateTime.Now;
        }

        public byte[] Stop()
        {
            if (!Recording) return null;
            Recording = false;
            string path = Path.Combine(Path.GetTempPath(), "qabul_" + Guid.NewGuid().ToString("N") + ".wav");
            try
            {
                Cmd("stop " + Alias);
                Cmd("save " + Alias + " \"" + path + "\"");
            }
            finally { mciSendString("close " + Alias, null, 0, IntPtr.Zero); }
            try { return File.ReadAllBytes(path); }
            finally { try { File.Delete(path); } catch { } }   // audio diskda qolmaydi
        }

        public void Cancel()
        {
            Recording = false;
            mciSendString("close " + Alias, null, 0, IntPtr.Zero);
        }
    }
}
