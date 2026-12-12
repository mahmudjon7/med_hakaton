// Qabul AI desktop — oyna skaneri va to'ldiruvchi (prototip).
// Windows UI Automation orqali ochiq oynadagi kiritish maydonlarini o'qiydi va qiymat yozadi.
// Hech narsa o'rnatish shart emas: .NET Framework 4 (Windows 7+ da bor). C# 5 sintaksisi (o'rnatilgan csc).
//
//   qabul-skaner.exe list                      — ochiq oynalar
//   qabul-skaner.exe scan "<oyna nomi qismi>"   — maydonlar JSON (stdout)
//   qabul-skaner.exe fill "<oyna nomi qismi>" <fayl.json>
//        fayl: [{"key":"...","value":"..."}]   (key — scan natijasidagi "key")
// «Saqlash»/«Yakunlash» kabi tugmalarga hech qachon tegilmaydi: faqat matn maydonlari va ro'yxatlar.
using System;
using System.Collections.Generic;
using System.IO;
using System.Text;
using System.Threading;
using System.Windows.Automation;
using System.Windows.Automation.Text;
using System.Windows.Forms;

namespace QabulDesktop
{
    public class Field
    {
        public int Index;
        public string Key;          // to'ldirishda maydonni qayta topish uchun
        public string Label;
        public string Kind;         // text | multiline | select | date
        public string AutomationId;
        public string Value;
        public string[] Options;
        public string Section;      // shablon muharriridagi bo'lim sarlavhasi ("Жалобы:"), aks holda null
        public AutomationElement Element;
    }

    public static class Scanner
    {
        public static AutomationElement FindWindow(string titlePart)
        {
            var wins = AutomationElement.RootElement.FindAll(TreeScope.Children, Condition.TrueCondition);
            foreach (AutomationElement w in wins)
            {
                string name = SafeName(w);
                if (name.IndexOf(titlePart, StringComparison.OrdinalIgnoreCase) >= 0) return w;
            }
            return null;
        }

        public static AutomationElement FromHandle(IntPtr hwnd)
        {
            try { return AutomationElement.FromHandle(hwnd); } catch { return null; }
        }

        public static List<string> ListWindows()
        {
            var res = new List<string>();
            var wins = AutomationElement.RootElement.FindAll(TreeScope.Children, Condition.TrueCondition);
            foreach (AutomationElement w in wins)
            {
                string n = SafeName(w);
                if (n.Length > 0) res.Add(n);
            }
            return res;
        }

        static string SafeName(AutomationElement e)
        {
            try { return (e.Current.Name ?? "").Trim(); } catch { return ""; }
        }

        public static List<Field> Scan(AutomationElement window)
        {
            var fields = new List<Field>();
            string lastText = "";   // yorlig'i bo'lmagan maydon uchun — undan oldingi matn (label)
            // Brauzerda: faqat sahifa (Document) ichi — manzil satri va brauzer menyulari kirmaydi
            var docCond = new PropertyCondition(AutomationElement.ControlTypeProperty, ControlType.Document);
            var docs = window.FindAll(TreeScope.Descendants, docCond);
            bool browser = IsBrowser(window);
            for (int i = 0; browser && docs.Count == 0 && i < 4; i++)
            {
                // Chrome sahifa daraxtini birinchi so'rovdan keyin quradi — biroz kutamiz
                System.Threading.Thread.Sleep(500);
                docs = window.FindAll(TreeScope.Descendants, docCond);
            }
            if (docs.Count > 0)
                foreach (AutomationElement d in docs) Walk(d, fields, ref lastText, 0);
            else if (!browser)
                Walk(window, fields, ref lastText, 0);   // oddiy Windows dasturi
            // brauzer manzil satri, qidiruv qatorlari hech qachon maydon emas
            fields.RemoveAll(f => IsChrome(f.Label));
            for (int i = 0; i < fields.Count; i++) fields[i].Index = i + 1;
            return fields;
        }

        static readonly string[] Browsers = { "chrome", "msedge", "firefox", "opera", "browser", "brave", "vivaldi", "yandex" };

        public static bool IsBrowser(AutomationElement window)
        {
            try
            {
                string pn = System.Diagnostics.Process.GetProcessById(window.Current.ProcessId).ProcessName.ToLowerInvariant();
                foreach (var b in Browsers) if (pn == b) return true;
            }
            catch { }
            return false;
        }

        static bool IsChrome(string label)
        {
            string l = (label ?? "").ToLowerInvariant();
            return l.Contains("адресная строка") || l.Contains("address and search") || l.Contains("address bar") ||
                   l.Contains("manzil satri") || l.StartsWith("search ") || l.StartsWith("поиск") || l == "search";
        }

        static void Walk(AutomationElement el, List<Field> fields, ref string lastText, int depth)
        {
            if (depth > 60) return;
            AutomationElement child = TreeWalker.ControlViewWalker.GetFirstChild(el);
            while (child != null)
            {
                ControlType ct;
                try { ct = child.Current.ControlType; } catch { child = Next(child); continue; }
                string name = SafeName(child);
                bool offscreen = false;
                try { offscreen = child.Current.IsOffscreen; } catch { }

                if (ct == ControlType.Text)
                {
                    if (name.Length > 0 && name.Length < 120) lastText = name;
                }
                else if (ct == ControlType.Edit || ct == ControlType.ComboBox)
                {
                    if (!IsPassword(child) && IsEnabled(child))
                    {
                        var f = new Field();
                        f.Index = fields.Count + 1;
                        f.Element = child;
                        f.AutomationId = Aid(child);
                        f.Label = name.Length > 0 ? name : (Labeled(child) ?? lastText);
                        f.Kind = ct == ControlType.ComboBox ? "select" : (IsMultiline(child) ? "multiline" : "text");
                        f.Value = CurrentValue(child);
                        if (ct == ControlType.ComboBox) f.Options = Options(child);
                        f.Key = (f.AutomationId.Length > 0 ? "id:" + f.AutomationId : "label:" + f.Label) + "#" + f.Index;
                        List<string> heads = f.Kind == "multiline" ? Headings(f.Value) : null;
                        if (heads != null && heads.Count >= 2)
                        {
                            // Shablonli muharrir: har bo'lim — alohida "maydon" (sarlavhadan keyingi matn almashtiriladi)
                            foreach (string h in heads)
                            {
                                var sf = new Field();
                                sf.Index = fields.Count + 1;
                                sf.Element = child;
                                sf.AutomationId = f.AutomationId;
                                sf.Section = h;
                                sf.Label = h.TrimEnd(':', ' ');
                                sf.Kind = "section";
                                sf.Value = SectionText(f.Value, h);
                                sf.Key = "sec:" + f.Key + ":" + h;
                                fields.Add(sf);
                            }
                        }
                        else fields.Add(f);
                    }
                    child = Next(child); continue;  // maydon ichiga kirmaymiz
                }
                else if (ct == ControlType.Button || ct == ControlType.Hyperlink)
                {
                    // tugmalar — e'tiborsiz (hech qachon bosilmaydi)
                }
                if (!offscreen || ct == ControlType.Pane || ct == ControlType.Document || ct == ControlType.Group || ct == ControlType.Custom)
                    Walk(child, fields, ref lastText, depth + 1);
                child = Next(child);
            }
        }

        // "Жалобы: ..." kabi qator boshidagi sarlavhalar (2–40 belgi, ikki nuqta bilan)
        static readonly System.Text.RegularExpressions.Regex HeadRe =
            new System.Text.RegularExpressions.Regex(@"^\s*([^\s:][^:\n]{1,39}:)");

        public static List<string> Headings(string text)
        {
            var res = new List<string>();
            if (string.IsNullOrEmpty(text)) return res;
            foreach (string line in text.Replace("\r", "").Split('\n'))
            {
                var m = HeadRe.Match(line);
                if (m.Success && !res.Contains(m.Groups[1].Value.Trim())) res.Add(m.Groups[1].Value.Trim());
            }
            return res;
        }

        static string SectionText(string text, string head)
        {
            foreach (string line in (text ?? "").Replace("\r", "").Split('\n'))
            {
                int i = line.IndexOf(head, StringComparison.Ordinal);
                if (i >= 0) return line.Substring(i + head.Length).Trim();
            }
            return "";
        }

        static AutomationElement Next(AutomationElement e)
        {
            try { return TreeWalker.ControlViewWalker.GetNextSibling(e); } catch { return null; }
        }

        static string Aid(AutomationElement e) { try { return e.Current.AutomationId ?? ""; } catch { return ""; } }
        static bool IsPassword(AutomationElement e) { try { return e.Current.IsPassword; } catch { return false; } }
        static bool IsEnabled(AutomationElement e) { try { return e.Current.IsEnabled; } catch { return false; } }

        static bool IsEditable(AutomationElement e)
        {
            object p;
            if (e.TryGetCurrentPattern(ValuePattern.Pattern, out p)) return !((ValuePattern)p).Current.IsReadOnly;
            return false;
        }

        static bool IsMultiline(AutomationElement e)
        {
            try
            {
                var r = e.Current.BoundingRectangle;
                return r.Height > 45;   // textarea balandroq
            }
            catch { return false; }
        }

        static string Labeled(AutomationElement e)
        {
            try
            {
                var l = e.Current.LabeledBy;
                if (l != null) { string n = SafeName(l); if (n.Length > 0) return n; }
            }
            catch { }
            return null;
        }

        static string CurrentValue(AutomationElement e)
        {
            object p;
            try
            {
                if (e.TryGetCurrentPattern(ValuePattern.Pattern, out p)) return ((ValuePattern)p).Current.Value ?? "";
            }
            catch { }
            return "";
        }

        static string[] Options(AutomationElement combo)
        {
            var res = ReadItems(combo);
            if (res.Length > 0) return res;
            // Brauzer yopiq ro'yxat variantlarini ko'rsatmaydi: bir zum ochib o'qiymiz va yopamiz (hech narsa tanlanmaydi)
            object p;
            if (!combo.TryGetCurrentPattern(ExpandCollapsePattern.Pattern, out p)) return res;
            var ec = (ExpandCollapsePattern)p;
            try
            {
                ec.Expand();
                Thread.Sleep(120);
                res = ReadItems(combo);
            }
            catch { }
            finally { try { ec.Collapse(); } catch { } }
            return res;
        }

        static string[] ReadItems(AutomationElement combo)
        {
            var res = new List<string>();
            try
            {
                var items = combo.FindAll(TreeScope.Descendants, new PropertyCondition(AutomationElement.ControlTypeProperty, ControlType.ListItem));
                foreach (AutomationElement it in items) { string n = SafeName(it); if (n.Length > 0) res.Add(n); }
            }
            catch { }
            return res.ToArray();
        }

        // --- to'ldirish ---
        public static string Fill(Field f, string value)
        {
            try
            {
                if (f.Kind == "select") return SelectOption(f.Element, value);
                if (f.Kind == "section") return FillSection(f, value);
                object p;
                if (f.Element.TryGetCurrentPattern(ValuePattern.Pattern, out p))
                {
                    var vp = (ValuePattern)p;
                    if (vp.Current.IsReadOnly) return "faqat o'qish uchun";
                    f.Element.SetFocus();
                    vp.SetValue(value);
                    return "ok";
                }
                // Zaxira: fokus + klaviatura (buferdan qo'yish)
                if (TargetWindow != IntPtr.Zero) SetForegroundWindow(TargetWindow);
                f.Element.SetFocus();
                Thread.Sleep(80);
                Clipboard.SetText(value);
                SendKeys.SendWait("^a");
                SendKeys.SendWait("^v");
                return "ok (klaviatura)";
            }
            catch (Exception ex) { return "xato: " + ex.Message; }
        }

        [System.Runtime.InteropServices.DllImport("user32.dll")]
        static extern bool SetForegroundWindow(IntPtr hWnd);

        public static IntPtr TargetWindow = IntPtr.Zero;   // to'ldirilayotgan oyna (klaviatura kerak bo'lsa oldinga)

        // Bo'lim: sarlavhadan keyingi matn (qator oxirigacha) belgilanadi va yangi qiymat bilan almashtiriladi.
        // Sarlavhaning o'zi va boshqa bo'limlar o'zgarmaydi.
        static string FillSection(Field f, string value)
        {
            object tp;
            if (!f.Element.TryGetCurrentPattern(TextPattern.Pattern, out tp)) return "matn muharriri emas";
            var pattern = (TextPattern)tp;
            var head = pattern.DocumentRange.FindText(f.Section, false, false);
            if (head == null) return "bo'lim topilmadi";
            if (TargetWindow != IntPtr.Zero) SetForegroundWindow(TargetWindow);
            f.Element.SetFocus();
            Thread.Sleep(60);
            // Brauzerlarda FindText joyi 1–2 belgiga siljishi mumkin: kursorni shu qatorga olib boramiz, keyin
            // qator boshidan sanab sarlavha oxiriga qo'yamiz va belgilangan matnni o'qib tekshiramiz.
            head.Select();
            Thread.Sleep(50);
            SendKeys.SendWait("{LEFT}");
            string line = null;
            foreach (string move in new[] { "", "{UP}", "{DOWN}{DOWN}" })
            {
                if (move.Length > 0) SendKeys.SendWait(move);
                SendKeys.SendWait("{HOME}+{END}");
                Thread.Sleep(50);
                string t = SelectionText(pattern).Replace("\r", "").TrimEnd('\n');
                if (t.TrimStart().StartsWith(f.Section)) { line = t; break; }
            }
            if (line == null) { SendKeys.SendWait("{LEFT}"); return "bo'lim topilmadi"; }
            int after = line.IndexOf(f.Section, StringComparison.Ordinal) + f.Section.Length;
            SendKeys.SendWait("{HOME}");
            if (after > 0) SendKeys.SendWait("{RIGHT " + after + "}");
            string rest = line.Substring(after);
            string old = (f.Value ?? "").Trim();
            if (rest.Trim().Length > 0 || old.Length > 0)
            {
                // Shablondagi eski matn: shu qator oxirigacha; bo'lim keyingi qatorlarga o'tgan bo'lsa — o'shalar ham
                SendKeys.SendWait("+{END}");
                for (int i = 0; i < 8; i++)
                {
                    string sel = SelectionText(pattern).Replace("\r", "");
                    if (sel.Trim().Length >= old.Length || sel.Contains("\n")) break;
                    SendKeys.SendWait("+{DOWN}+{END}");
                    Thread.Sleep(30);
                    string sel2 = SelectionText(pattern).Replace("\r", "");
                    if (sel2.TrimEnd('\n').Contains("\n")) { SendKeys.SendWait("+{UP}+{END}"); break; }   // keyingi bo'limga o'tmasin
                }
            }
            string text = value.Replace("\r", "").Replace("\n", " ").Trim();
            Clipboard.SetText((rest.StartsWith(" ") || rest.StartsWith("\u00a0") ? " " : " ") + text);
            SendKeys.SendWait("^v");
            Thread.Sleep(80);
            return "ok";
        }

        static string SelectionText(TextPattern p)
        {
            try
            {
                var sel = p.GetSelection();
                return sel != null && sel.Length > 0 ? (sel[0].GetText(-1) ?? "") : "";
            }
            catch { return ""; }
        }

        static string SelectOption(AutomationElement combo, string value)
        {
            object p;
            if (combo.TryGetCurrentPattern(ExpandCollapsePattern.Pattern, out p))
            {
                try { ((ExpandCollapsePattern)p).Expand(); Thread.Sleep(150); } catch { }
            }
            var items = combo.FindAll(TreeScope.Descendants, new PropertyCondition(AutomationElement.ControlTypeProperty, ControlType.ListItem));
            foreach (AutomationElement it in items)
            {
                if (string.Equals(SafeName(it).Trim(), value.Trim(), StringComparison.OrdinalIgnoreCase))
                {
                    object sp;
                    if (it.TryGetCurrentPattern(SelectionItemPattern.Pattern, out sp)) { ((SelectionItemPattern)sp).Select(); }
                    if (combo.TryGetCurrentPattern(ExpandCollapsePattern.Pattern, out p))
                    {
                        try { ((ExpandCollapsePattern)p).Collapse(); } catch { }
                    }
                    return "ok";
                }
            }
            return "variant topilmadi";
        }
    }

    public static class Json
    {
        public static string Esc(string s)
        {
            if (s == null) return "null";
            var sb = new StringBuilder("\"");
            foreach (char c in s)
            {
                switch (c)
                {
                    case '"': sb.Append("\\\""); break;
                    case '\\': sb.Append("\\\\"); break;
                    case '\n': sb.Append("\\n"); break;
                    case '\r': break;
                    case '\t': sb.Append("\\t"); break;
                    default:
                        if (c < 32) sb.Append("\\u" + ((int)c).ToString("x4")); else sb.Append(c);
                        break;
                }
            }
            return sb.Append('"').ToString();
        }

        public static string Fields(string window, List<Field> fields)
        {
            var sb = new StringBuilder();
            sb.Append("{\"window\":").Append(Esc(window)).Append(",\"fields\":[");
            for (int i = 0; i < fields.Count; i++)
            {
                var f = fields[i];
                if (i > 0) sb.Append(',');
                sb.Append("\n {\"index\":").Append(f.Index)
                  .Append(",\"key\":").Append(Esc(f.Key))
                  .Append(",\"label\":").Append(Esc(f.Label))
                  .Append(",\"kind\":").Append(Esc(f.Kind))
                  .Append(",\"automation_id\":").Append(Esc(f.AutomationId))
                  .Append(",\"value\":").Append(Esc(f.Value));
                if (f.Section != null) sb.Append(",\"section\":").Append(Esc(f.Section));
                if (f.Options != null && f.Options.Length > 0)
                {
                    sb.Append(",\"options\":[");
                    for (int j = 0; j < f.Options.Length; j++) { if (j > 0) sb.Append(','); sb.Append(Esc(f.Options[j])); }
                    sb.Append(']');
                }
                sb.Append('}');
            }
            return sb.Append("\n]}").ToString();
        }
    }

    // [{"key":"..","value":".."}] uchun juda kichik o'quvchi (tashqi kutubxonasiz)
    public static class MiniJson
    {
        public static List<KeyValuePair<string, string>> ParsePairs(string s)
        {
            var res = new List<KeyValuePair<string, string>>();
            int i = 0;
            string key = null, val = null, last = null;
            while (i < s.Length)
            {
                char c = s[i];
                if (c == '"')
                {
                    string str = ReadString(s, ref i);
                    int j = i; while (j < s.Length && char.IsWhiteSpace(s[j])) j++;
                    if (j < s.Length && s[j] == ':') { last = str; i = j + 1; continue; }
                    if (last == "key") key = str; else if (last == "value") val = str;
                    continue;
                }
                if (c == '}')
                {
                    if (key != null && val != null) res.Add(new KeyValuePair<string, string>(key, val));
                    key = null; val = null;
                }
                i++;
            }
            return res;
        }

        static string ReadString(string s, ref int i)
        {
            var sb = new StringBuilder();
            i++;
            while (i < s.Length && s[i] != '"')
            {
                if (s[i] == '\\' && i + 1 < s.Length)
                {
                    i++;
                    char e = s[i];
                    if (e == 'n') sb.Append('\n');
                    else if (e == 't') sb.Append('\t');
                    else if (e == 'u' && i + 4 < s.Length) { sb.Append((char)Convert.ToInt32(s.Substring(i + 1, 4), 16)); i += 4; }
                    else sb.Append(e);
                }
                else sb.Append(s[i]);
                i++;
            }
            i++;
            return sb.ToString();
        }
    }
}
