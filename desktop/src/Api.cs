// Server bilan aloqa (HTTPS, JSON). Token shifokor kompyuterida Windows DPAPI bilan shifrlangan holda saqlanadi.
using System;
using System.Collections;
using System.Collections.Generic;
using System.IO;
using System.Net;
using System.Security.Cryptography;
using System.Text;
using System.Web.Script.Serialization;

namespace QabulDesktop
{
    public class ApiException : Exception
    {
        public int Status;
        public ApiException(string message, int status) : base(message) { Status = status; }
    }

    public class Api
    {
        public const string DefaultServer = BuildConfig.Server;   // build.cmd: markaziy backend (BACKEND_URL)
        public string BaseUrl = DefaultServer;
        public string Token;
        static readonly JavaScriptSerializer Js = new JavaScriptSerializer { MaxJsonLength = int.MaxValue };

        static Api()
        {
            ServicePointManager.SecurityProtocol = (SecurityProtocolType)3072;   // TLS 1.2
            ServicePointManager.Expect100Continue = false;
        }

        public static string Serialize(object o) { return Js.Serialize(o); }

        HttpWebRequest Req(string method, string path, int timeoutMs)
        {
            var req = (HttpWebRequest)WebRequest.Create(BaseUrl.TrimEnd('/') + path);
            req.Method = method;
            req.Timeout = timeoutMs;
            req.ReadWriteTimeout = timeoutMs;
            req.UserAgent = "QabulAI-Desktop/1.0";
            req.Accept = "application/json";
            if (!string.IsNullOrEmpty(Token)) req.Headers["Authorization"] = "Bearer " + Token;
            return req;
        }

        public Dictionary<string, object> Get(string path)
        {
            return Send(Req("GET", path, 20000), null);
        }

        public Dictionary<string, object> PostJson(string path, object body, int timeoutMs = 60000)
        {
            var req = Req("POST", path, timeoutMs);
            req.ContentType = "application/json; charset=utf-8";
            return Send(req, Encoding.UTF8.GetBytes(Js.Serialize(body ?? new Dictionary<string, object>())));
        }

        public Dictionary<string, object> PostFile(string path, string field, string fileName, string mime, byte[] data)
        {
            var req = Req("POST", path, 240000);   // uzun qabul audiosini AI 1–2 daqiqa tahlil qilishi mumkin
            string boundary = "----qabul" + Guid.NewGuid().ToString("N");
            req.ContentType = "multipart/form-data; boundary=" + boundary;
            var ms = new MemoryStream();
            byte[] head = Encoding.UTF8.GetBytes("--" + boundary + "\r\nContent-Disposition: form-data; name=\"" + field +
                "\"; filename=\"" + fileName + "\"\r\nContent-Type: " + mime + "\r\n\r\n");
            byte[] tail = Encoding.UTF8.GetBytes("\r\n--" + boundary + "--\r\n");
            ms.Write(head, 0, head.Length);
            ms.Write(data, 0, data.Length);
            ms.Write(tail, 0, tail.Length);
            return Send(req, ms.ToArray());
        }

        Dictionary<string, object> Send(HttpWebRequest req, byte[] body)
        {
            try
            {
                if (body != null)
                {
                    req.ContentLength = body.Length;
                    using (var s = req.GetRequestStream()) s.Write(body, 0, body.Length);
                }
                using (var resp = (HttpWebResponse)req.GetResponse())
                    return Parse(ReadAll(resp));
            }
            catch (WebException ex)
            {
                var resp = ex.Response as HttpWebResponse;
                if (resp == null)
                    throw new ApiException(ex.Status == WebExceptionStatus.Timeout
                        ? "Server javob bermadi (vaqt tugadi). Qayta urinib ko'ring."
                        : "Server bilan aloqa yo'q. Internetni tekshiring.", 0);
                int status = (int)resp.StatusCode;
                string msg = null;
                try
                {
                    var d = Parse(ReadAll(resp));
                    object e;
                    if (d.TryGetValue("error", out e) && e != null) msg = e.ToString();
                }
                catch { }
                throw new ApiException(msg ?? ("Server xatosi (" + status + ")."), status);
            }
        }

        static string ReadAll(HttpWebResponse resp)
        {
            using (var r = new StreamReader(resp.GetResponseStream(), Encoding.UTF8)) return r.ReadToEnd();
        }

        static Dictionary<string, object> Parse(string text)
        {
            var o = Js.DeserializeObject(text) as Dictionary<string, object>;
            return o ?? new Dictionary<string, object>();
        }

        // --- yordamchilar: JSON qiymatlarini o'qish ---
        public static string Str(Dictionary<string, object> d, string key)
        {
            object v;
            return d != null && d.TryGetValue(key, out v) && v != null ? v.ToString() : "";
        }

        public static Dictionary<string, object> Obj(Dictionary<string, object> d, string key)
        {
            object v;
            return d != null && d.TryGetValue(key, out v) ? v as Dictionary<string, object> : null;
        }

        public static List<object> List(Dictionary<string, object> d, string key)
        {
            object v;
            var res = new List<object>();
            if (d != null && d.TryGetValue(key, out v) && v is IEnumerable && !(v is string))
                foreach (var x in (IEnumerable)v) res.Add(x);
            return res;
        }
    }

    // Sozlamalar: %APPDATA%\QabulAI — server manzili va token (DPAPI: faqat shu Windows foydalanuvchisi ochadi)
    public static class Settings
    {
        public static string TestDir;   // --test: alohida sozlamalar (asosiy nusxaga tegmaydi)
        static string Dir { get { return TestDir ?? Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData), "QabulAI"); } }

        public static string LoadServer()
        {
            try { var s = File.ReadAllText(Path.Combine(Dir, "server.txt")).Trim(); if (s.StartsWith("http")) return s; } catch { }
            return Api.DefaultServer;
        }

        public static void SaveServer(string url)
        {
            Directory.CreateDirectory(Dir);
            File.WriteAllText(Path.Combine(Dir, "server.txt"), url);
        }

        public static string LoadToken()
        {
            try
            {
                var enc = File.ReadAllBytes(Path.Combine(Dir, "token.bin"));
                return Encoding.UTF8.GetString(ProtectedData.Unprotect(enc, null, DataProtectionScope.CurrentUser));
            }
            catch { return null; }
        }

        public static void SaveToken(string token)
        {
            Directory.CreateDirectory(Dir);
            var p = Path.Combine(Dir, "token.bin");
            if (string.IsNullOrEmpty(token)) { try { File.Delete(p); } catch { } return; }
            File.WriteAllBytes(p, ProtectedData.Protect(Encoding.UTF8.GetBytes(token), null, DataProtectionScope.CurrentUser));
        }
    }
}
