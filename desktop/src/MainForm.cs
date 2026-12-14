// Qabul AI desktop oynasi: kirish -> qabulni yozish -> AI yozuv -> oynani tanlash -> maydonlar ro'yxati -> to'ldirish.
// Dastur hech qachon «Saqlash»/«Yakunlash» tugmalarini bosmaydi va hech qayerga o'zi yubormaydi.
using System;
using System.Collections.Generic;
using System.Drawing;
using System.IO;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;
using System.Windows.Automation;
using System.Windows.Forms;

namespace QabulDesktop
{
    class WinItem
    {
        public IntPtr Hwnd;
        public string Title;
        public override string ToString() { return Title; }
    }

    class PlanRow
    {
        public string Key, Label, Value, By;
    }

    public class MainForm : Form
    {
        [DllImport("user32.dll")] static extern IntPtr GetForegroundWindow();
        [System.Runtime.InteropServices.DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr hWnd, out uint pid);
        static readonly uint OwnPid = (uint)System.Diagnostics.Process.GetCurrentProcess().Id;
        [DllImport("user32.dll")] static extern bool SetForegroundWindow(IntPtr hWnd);

        static readonly Color Blue = Color.FromArgb(31, 111, 235), Green = Color.FromArgb(26, 127, 55),
            Red = Color.FromArgb(207, 34, 46), Gray = Color.FromArgb(87, 96, 106), Light = Color.FromArgb(246, 248, 250);
        const int MaxSeconds = 7 * 60;

        readonly Api api = new Api();
        readonly Recorder rec = new Recorder();
        float k = 1f;

        Panel loginPanel, workPanel;
        TextBox tbUser, tbPass, tbServer;
        Button btnLogin, btnDemo;
        Label lblLoginStatus;
        LinkLabel lnkServer;

        Label lblDoctor, lblRecHint, lblStatus;
        LinkLabel lnkLogout, lnkExt, lnkFile;
        Button btnRec, btnRefresh, btnScan, btnPick;
        Label lblWin, lblWinState, lblNoteState, lblFillState;
        bool picking;
        TextBox tbSummary;
        ComboBox cbWindows, cbNotes;
        Button btnNotes;
        bool notesLoading;
        DateTime notesAt = DateTime.MinValue;
        ListView lv;
        System.Windows.Forms.Timer tick;

        int noteId;
        List<Field> fields;
        IntPtr targetHwnd, lastExternal;
        bool busy;

        public MainForm()
        {
            Text = "Qabul AI — AI-kotib";
            Font = new Font("Segoe UI", 10f);
            BackColor = Color.White;
            using (var g = CreateGraphics()) k = g.DpiX / 96f;
            ClientSize = new Size(S(440), S(780));
            MinimumSize = new Size(S(400), S(600));
            TopMost = true;   // DMED ustida turadi
            StartPosition = FormStartPosition.Manual;
            var wa = Screen.PrimaryScreen.WorkingArea;
            Location = new Point(wa.Right - Width - S(8), wa.Top + S(8));
            try { Icon = Icon.ExtractAssociatedIcon(System.Reflection.Assembly.GetExecutingAssembly().Location); } catch { }

            BuildLogin();
            BuildWork();
            tick = new System.Windows.Forms.Timer { Interval = 300 };
            tick.Tick += OnTick;
            tick.Start();
            Load += delegate { Startup(); };
            Activated += delegate { if (workPanel != null && workPanel.Visible && !busy && (DateTime.Now - notesAt).TotalSeconds > 8) LoadNotes(0); };
            FormClosing += delegate { if (rec.Recording) rec.Cancel(); };
        }

        int S(int px) { return (int)Math.Round(px * k); }

        // ---------- umumiy elementlar ----------
        Label AddLabel(Control parent, string text, int y, float size = 10f, FontStyle style = FontStyle.Regular, Color? color = null, int h = 0)
        {
            var l = new Label { Text = text, Left = S(20), Top = y, Width = parent.Width - S(40), AutoSize = false,
                Font = new Font("Segoe UI", size, style), ForeColor = color ?? Color.FromArgb(31, 35, 40),
                Anchor = AnchorStyles.Left | AnchorStyles.Right | AnchorStyles.Top };
            l.Height = h > 0 ? h : S((int)(size * 2.1f));
            parent.Controls.Add(l);
            return l;
        }

        Button AddButton(Control parent, string text, int y, Color back, int h = 40)
        {
            var b = new Button { Text = text, Left = S(20), Top = y, Width = parent.Width - S(40), Height = S(h),
                FlatStyle = FlatStyle.Flat, BackColor = back, ForeColor = back == Light ? Color.FromArgb(31, 35, 40) : Color.White,
                Font = new Font("Segoe UI", 10.5f, FontStyle.Bold), Cursor = Cursors.Hand,
                Anchor = AnchorStyles.Left | AnchorStyles.Right | AnchorStyles.Top };
            b.FlatAppearance.BorderSize = back == Light ? 1 : 0;
            b.FlatAppearance.BorderColor = Color.FromArgb(208, 215, 222);
            parent.Controls.Add(b);
            return b;
        }

        TextBox AddInput(Control parent, int y, bool password = false)
        {
            var t = new TextBox { Left = S(20), Top = y, Width = parent.Width - S(40), UseSystemPasswordChar = password,
                Font = new Font("Segoe UI", 11f), Anchor = AnchorStyles.Left | AnchorStyles.Right | AnchorStyles.Top };
            parent.Controls.Add(t);
            return t;
        }

        // ---------- kirish ----------
        void BuildLogin()
        {
            loginPanel = new Panel { Dock = DockStyle.Fill, BackColor = Color.White };
            Controls.Add(loginPanel);
            loginPanel.Width = ClientSize.Width;
            int y = S(28);
            AddLabel(loginPanel, "Qabul AI", y, 20f, FontStyle.Bold, Blue); y += S(46);
            AddLabel(loginPanel, "AI-kotib: qabul suhbatini yozadi va ochiq formani (DMED va boshqalar) o'zi to'ldiradi. " +
                                 "«Saqlash»ni faqat siz bosasiz.", y, 10f, FontStyle.Regular, Gray, S(48)); y += S(62);
            AddLabel(loginPanel, "Kirish kaliti (QK-…) yoki panel logini", y, 9.5f, FontStyle.Bold); y += S(22);
            tbUser = AddInput(loginPanel, y); y += S(38);
            AddLabel(loginPanel, "Parol (kalit bilan kirsangiz — bo'sh qoldiring)", y, 9.5f, FontStyle.Bold); y += S(22);
            tbPass = AddInput(loginPanel, y, true); y += S(44);
            tbUser.KeyDown += (s, e) => { if (e.KeyCode == Keys.Enter && tbPass.Text.Length == 0 && IsKey(tbUser.Text)) { e.SuppressKeyPress = true; DoLogin(false); } };
            tbPass.KeyDown += (s, e) => { if (e.KeyCode == Keys.Enter) { e.SuppressKeyPress = true; DoLogin(false); } };
            btnLogin = AddButton(loginPanel, "Kirish", y, Blue, 42); y += S(54);
            btnLogin.Click += delegate { DoLogin(false); };
            btnDemo = AddButton(loginPanel, "Demo shifokor sifatida kirish (parolsiz)", y, Light, 40); y += S(52);
            btnDemo.Click += delegate { DoLogin(true); };
            btnDemo.Visible = false;
            lblLoginStatus = AddLabel(loginPanel, "", y, 9.5f, FontStyle.Regular, Red, S(60)); y += S(66);
            lnkServer = new LinkLabel { Text = "Server manzili", Left = S(20), Top = y, AutoSize = true, LinkColor = Gray };
            loginPanel.Controls.Add(lnkServer); y += S(26);
            tbServer = AddInput(loginPanel, y);
            tbServer.Visible = false;
            lnkServer.LinkClicked += delegate { tbServer.Visible = !tbServer.Visible; };
        }

        void DoLogin(bool demo)
        {
            if (busy) return;
            string server = (tbServer.Text ?? "").Trim();
            if (server.Length > 0 && server.StartsWith("http")) { api.BaseUrl = server.TrimEnd('/'); Settings.SaveServer(api.BaseUrl); }
            var body = new Dictionary<string, object> { { "client", "desktop " + Environment.MachineName } };
            if (demo) body["demo"] = true;
            else if (tbPass.Text.Length == 0 && IsKey(tbUser.Text))
                body["key"] = tbUser.Text.Trim();   // paneldagi «🧩 Kengaytma» bo'limidan olingan kalit
            else
            {
                if (tbUser.Text.Trim().Length == 0 || tbPass.Text.Length == 0) { lblLoginStatus.Text = "Kalitni yoki login va parolni kiriting."; return; }
                body["username"] = tbUser.Text.Trim();
                body["password"] = tbPass.Text;
            }
            SetBusy(true);
            lblLoginStatus.ForeColor = Gray;
            lblLoginStatus.Text = "Kirilmoqda…";
            Run(() =>
            {
                var r = api.PostJson("/api/desktop/login", body);
                return r;
            }, r =>
            {
                api.Token = Api.Str(r, "token");
                Settings.SaveToken(api.Token);
                tbPass.Text = "";
                ShowWork(r);
            }, err => { lblLoginStatus.ForeColor = Red; lblLoginStatus.Text = err; });
        }

        static bool IsKey(string text)
        {
            var sb = new System.Text.StringBuilder();
            foreach (char ch in (text ?? "").ToUpperInvariant()) if (char.IsLetterOrDigit(ch)) sb.Append(ch);
            string t = sb.ToString();
            return t.StartsWith("QK") && t.Length == 10;
        }

        void Startup()
        {
            api.BaseUrl = Settings.LoadServer();
            tbServer.Text = api.BaseUrl;
            api.Token = Settings.LoadToken();
            ShowLogin("");
            Run(() => api.Get("/api/desktop/config"), r => { btnDemo.Visible = Api.Str(r, "demo") == "True"; }, err => { });
            if (string.IsNullOrEmpty(api.Token)) return;
            lblLoginStatus.ForeColor = Gray;
            lblLoginStatus.Text = "Tekshirilmoqda…";
            Run(() => api.Get("/api/desktop/me"), ShowWork, err => { lblLoginStatus.Text = ""; });
        }

        void ShowLogin(string message)
        {
            workPanel.Visible = false;
            loginPanel.Visible = true;
            lblLoginStatus.ForeColor = Red;
            lblLoginStatus.Text = message;
        }

        // ---------- asosiy ish oynasi ----------
        // Qadam sarlavhasi: "① Qaysi oynaga yozamiz?" + o'ng tomonda holat (✓ / tanlanmagan)
        Label AddStep(string text, int y, out Label state)
        {
            var l = AddLabel(workPanel, text, y, 11.5f, FontStyle.Bold, Blue, S(26));
            state = new Label { Top = y + S(3), AutoSize = false, Width = S(150), Height = S(22), TextAlign = ContentAlignment.TopRight,
                Font = new Font("Segoe UI", 9f, FontStyle.Bold), ForeColor = Gray, Anchor = AnchorStyles.Top | AnchorStyles.Right };
            state.Left = workPanel.Width - S(20) - state.Width;
            workPanel.Controls.Add(state);
            state.BringToFront();
            return l;
        }

        Button SmallButton(string text, int y, ComboBox nextTo)
        {
            var b = new Button { Text = text, Top = y - S(3), Width = S(84), Height = nextTo.Height + S(6), FlatStyle = FlatStyle.Flat,
                Anchor = AnchorStyles.Right | AnchorStyles.Top, Cursor = Cursors.Hand, Font = new Font("Segoe UI", 9f), Padding = new Padding(0) };
            b.Left = workPanel.Width - S(20) - S(84);
            workPanel.Controls.Add(b);
            return b;
        }

        ComboBox AddCombo(int y)
        {
            var c = new ComboBox { Left = S(20), Top = y, Width = workPanel.Width - S(40) - S(90), DropDownStyle = ComboBoxStyle.DropDownList,
                Anchor = AnchorStyles.Left | AnchorStyles.Right | AnchorStyles.Top, Font = new Font("Segoe UI", 9.5f) };
            workPanel.Controls.Add(c);
            return c;
        }

        void BuildWork()
        {
            workPanel = new Panel { Dock = DockStyle.Fill, BackColor = Color.White, Visible = false };
            Controls.Add(workPanel);
            workPanel.Width = ClientSize.Width;
            workPanel.Height = ClientSize.Height;
            int y = S(12);
            lblDoctor = AddLabel(workPanel, "", y, 10f, FontStyle.Bold, Color.FromArgb(31, 35, 40), S(40));
            lblDoctor.Width -= S(70);
            lnkLogout = new LinkLabel { Text = "Chiqish", Top = y, AutoSize = true, LinkColor = Gray,
                Anchor = AnchorStyles.Top | AnchorStyles.Right };
            lnkLogout.Left = workPanel.Width - S(70);
            lnkLogout.LinkClicked += delegate { Logout(); };
            workPanel.Controls.Add(lnkLogout);
            y += S(44);

            // ① OYNA
            AddStep("①  Qaysi oynaga yozamiz?", y, out lblWinState); y += S(30);
            btnPick = AddButton(workPanel, "👆  Oynani ko'rsatish", y, Light, 44); y += S(50);
            btnPick.Click += delegate { StartPick(); };
            lblWin = AddLabel(workPanel, "Tugmani bosing, keyin DMED (ko'rik) oynasini bir marta bosing.", y, 9f, FontStyle.Regular, Gray, S(34)); y += S(36);
            cbWindows = AddCombo(y);
            cbWindows.SelectionChangeCommitted += delegate { var w = cbWindows.SelectedItem as WinItem; if (w != null) targetHwnd = w.Hwnd; UpdateButtons(); };
            btnRefresh = SmallButton("Yangilash", y, cbWindows);
            btnRefresh.Click += delegate { RefreshWindows(); };
            y += S(44);

            // ② QABUL
            AddStep("②  Qaysi qabul?", y, out lblNoteState); y += S(30);
            btnRec = AddButton(workPanel, "●  Qabulni yozish", y, Red, 46); y += S(52);
            btnRec.Font = new Font("Segoe UI", 11.5f, FontStyle.Bold);
            btnRec.Click += delegate { ToggleRecord(); };
            lblRecHint = AddLabel(workPanel, "Bemor bilan gaplashing, tugagach shu tugmani yana bosing.", y, 9f, FontStyle.Regular, Gray, S(20)); y += S(22);
            lnkFile = new LinkLabel { Text = "yoki audio faylni yuklash", Left = S(20), Top = y, AutoSize = true, LinkColor = Blue };
            lnkFile.LinkClicked += delegate { PickFile(); };
            workPanel.Controls.Add(lnkFile); y += S(26);
            AddLabel(workPanel, "yoki oldingi qabullardan (dastur, Telegram bot, panel):", y, 9f, FontStyle.Regular, Gray); y += S(22);
            cbNotes = AddCombo(y);
            cbNotes.SelectionChangeCommitted += delegate { OpenNote(); };
            btnNotes = SmallButton("Yangilash", y, cbNotes);
            btnNotes.Click += delegate { LoadNotes(0); };
            y += S(36);
            tbSummary = new TextBox { Left = S(20), Top = y, Width = workPanel.Width - S(40), Height = S(74), Multiline = true,
                ReadOnly = true, ScrollBars = ScrollBars.Vertical, BackColor = Light, BorderStyle = BorderStyle.FixedSingle,
                Font = new Font("Segoe UI", 9.5f), Anchor = AnchorStyles.Left | AnchorStyles.Right | AnchorStyles.Top,
                Text = "Qabul tanlanmagan." };
            workPanel.Controls.Add(tbSummary); y += S(84);

            // ③ YOZISH
            AddStep("③  Yozish", y, out lblFillState); y += S(30);
            btnScan = AddButton(workPanel, "DMED'ga yozish", y, Green, 52); y += S(58);
            btnScan.Font = new Font("Segoe UI", 12f, FontStyle.Bold);
            btnScan.Click += delegate { ScanAndMap(false); };

            lv = new ListView { Left = S(20), Top = y, Width = workPanel.Width - S(40), Height = workPanel.Height - y - S(70),
                View = View.Details, CheckBoxes = false, FullRowSelect = true, GridLines = false, HeaderStyle = ColumnHeaderStyle.Nonclickable,
                Anchor = AnchorStyles.Left | AnchorStyles.Right | AnchorStyles.Top | AnchorStyles.Bottom, Font = new Font("Segoe UI", 9.5f) };
            lv.Columns.Add("Maydon", S(130));
            lv.Columns.Add("Qiymat", S(190));
            lv.Columns.Add("", S(56));
            workPanel.Controls.Add(lv);

            lblStatus = new Label { Left = S(20), Width = workPanel.Width - S(40), Height = S(40), Top = workPanel.Height - S(62),
                ForeColor = Gray, Font = new Font("Segoe UI", 9.5f, FontStyle.Bold), Anchor = AnchorStyles.Left | AnchorStyles.Right | AnchorStyles.Bottom };
            workPanel.Controls.Add(lblStatus);
            lnkExt = new LinkLabel { Text = "Brauzer kengaytmasi", Left = S(20), Top = workPanel.Height - S(24), AutoSize = true,
                LinkColor = Gray, Anchor = AnchorStyles.Left | AnchorStyles.Bottom, Font = new Font("Segoe UI", 8.5f) };
            lnkExt.LinkClicked += delegate { ShowExtensionHelp(); };
            workPanel.Controls.Add(lnkExt);
            var foot = new Label { Text = "Dastur «Saqlash»ni bosmaydi — tekshirib, o'zingiz saqlaysiz.", AutoSize = true,
                ForeColor = Gray, Font = new Font("Segoe UI", 8.5f), Anchor = AnchorStyles.Right | AnchorStyles.Bottom };
            workPanel.Controls.Add(foot);
            foot.Top = workPanel.Height - S(24);
            foot.Left = workPanel.Width - S(20) - foot.PreferredWidth;
            UpdateButtons();
        }

        // ---------- ① oynani ko'rsatish: shifokor keyingi bosgan oyna tanlanadi ----------
        void StartPick()
        {
            picking = true;
            if (WindowState == FormWindowState.Maximized) WindowState = FormWindowState.Normal;   // DMED ko'rinsin
            btnPick.Text = "Endi DMED oynasini bosing…";
            Style(btnPick, true, Color.FromArgb(255, 248, 197));
            btnPick.ForeColor = Color.FromArgb(31, 35, 40);
            Status("DMED (ko'rik) oynasini bir marta bosing — dastur uni eslab qoladi.", Blue);
        }

        void FinishPick(IntPtr h)
        {
            picking = false;
            targetHwnd = h;
            RefreshWindows();
            btnPick.Text = "👆  Boshqa oynani ko'rsatish";
            Style(btnPick, true, Light);
            btnPick.ForeColor = Color.FromArgb(31, 35, 40);
            UpdateButtons();
            Activate();   // natijani ko'rsatish uchun oynamiz oldinga chiqadi
            Status(noteId > 0 ? "Oyna tanlandi. Endi ③ «DMED'ga yozish»ni bosing." : "Oyna tanlandi. Endi ② da qabulni yozing yoki tanlang.", Green);
        }

        void UpdateSteps()
        {
            if (lblWinState == null) return;
            var w = cbWindows.SelectedItem as WinItem;
            lblWinState.Text = w != null ? "✓ tanlandi" : "tanlanmagan";
            lblWinState.ForeColor = w != null ? Green : Gray;
            if (!picking)
            {
                lblWin.Text = w != null ? "✓  " + w.Title : "Tugmani bosing, keyin DMED (ko'rik) oynasini bir marta bosing.";
                lblWin.ForeColor = w != null ? Green : Gray;
            }
            lblNoteState.Text = noteId > 0 ? "✓ №" + noteId : "tanlanmagan";
            lblNoteState.ForeColor = noteId > 0 ? Green : Gray;
            bool ready = w != null && noteId > 0;
            lblFillState.Text = ready ? "tayyor" : (w == null ? "avval ①" : "avval ②");
            lblFillState.ForeColor = ready ? Green : Gray;
        }

        void ShowWork(Dictionary<string, object> profile)
        {
            lblDoctor.Text = Api.Str(profile, "doctor") + "\n" + Api.Str(profile, "specialty") + " · " + Api.Str(profile, "clinic");
            loginPanel.Visible = false;
            workPanel.Visible = true;
            RefreshWindows();
            UpdateButtons();
            LoadNotes(0);
        }

        class NoteItem
        {
            public int Id; public string Text;
            public override string ToString() { return Text; }
        }

        // Shifokorning oxirgi yozuvlari: botga yuborilgan ovoz ham shu yerda chiqadi
        void LoadNotes(int select)
        {
            if (notesLoading || api.Token == null) return;
            notesLoading = true;
            notesAt = DateTime.Now;
            var a = new Api { BaseUrl = api.BaseUrl, Token = api.Token };
            new Thread(() =>
            {
                Dictionary<string, object> r = null;
                try { r = a.Get("/api/desktop/notes"); } catch { }
                try
                {
                    BeginInvoke((Action)(() =>
                    {
                        notesLoading = false;
                        if (r == null) return;
                        int keep = select > 0 ? select : noteId;
                        cbNotes.Items.Clear();
                        int sel = -1;
                        foreach (var o in Api.List(r, "notes"))
                        {
                            var n = o as Dictionary<string, object>;
                            int id = int.Parse(Api.Str(n, "id"));
                            string dx = Api.Str(n, "diagnosis");
                            var item = new NoteItem { Id = id, Text = "№" + id + " · " + Api.Str(n, "when") + " · " + Api.Str(n, "source") + " · " +
                                Api.Str(n, "patient") + (dx.Length > 0 ? " — " + dx : "") };
                            cbNotes.Items.Add(item);
                            if (id == keep) sel = cbNotes.Items.Count - 1;
                        }
                        if (cbNotes.Items.Count == 0) { cbNotes.Items.Add(new NoteItem { Id = 0, Text = "Hali yozuv yo'q — qabulni yozing yoki botga ovoz yuboring" }); sel = 0; }
                        cbNotes.SelectedIndex = sel;
                        if (sel < 0 && noteId == 0 && cbNotes.Items.Count > 0 && !busy)
                        {
                            cbNotes.SelectedIndex = 0;   // eng oxirgi yozuv
                            OpenNote();
                        }
                    }));
                }
                catch (InvalidOperationException) { }
            }) { IsBackground = true }.Start();
        }

        void OpenNote()
        {
            var it = cbNotes.SelectedItem as NoteItem;
            if (it == null || it.Id == 0 || busy) return;
            SetBusy(true);
            Status("Yozuv ochilmoqda…", Gray);
            int id = it.Id;
            Run(() => api.Get("/api/desktop/notes/" + id), r =>
            {
                ShowNote(r, false);
                Status(cbWindows.SelectedItem != null ? "№" + id + " qabul tanlandi. Endi ③ «DMED'ga yozish»ni bosing." : "№" + id + " qabul tanlandi. Endi ① da DMED oynasini ko'rsating.", Green);
            }, err => Status(err, Red));
        }

        void Logout()
        {
            if (rec.Recording) rec.Cancel();
            var a = new Api { BaseUrl = api.BaseUrl, Token = api.Token };
            new Thread(() => { try { a.PostJson("/api/desktop/logout", null); } catch { } }) { IsBackground = true }.Start();
            api.Token = null;
            Settings.SaveToken(null);
            noteId = 0;
            cbNotes.Items.Clear();
            lv.Items.Clear();
            tbSummary.Text = "Qabul tanlanmagan.";
            ShowLogin("");
        }

        void UpdateButtons()
        {
            btnRec.Enabled = !busy || rec.Recording;
            lnkFile.Enabled = !busy && !rec.Recording;
            if (cbNotes != null) { cbNotes.Enabled = !busy && !rec.Recording; btnNotes.Enabled = !busy && !rec.Recording; }
            Style(btnScan, !busy && !rec.Recording && noteId > 0 && cbWindows.SelectedItem != null, Green);
            if (btnPick != null && !picking) Style(btnPick, !busy && !rec.Recording, Light);
            if (btnPick != null) btnPick.ForeColor = Color.FromArgb(31, 35, 40);
            UpdateSteps();
            if (btnLogin != null) { Style(btnLogin, !busy, Blue); btnDemo.Enabled = !busy; }
        }

        static void Style(Button b, bool enabled, Color color)
        {
            b.Enabled = enabled;
            b.BackColor = enabled ? color : Color.FromArgb(216, 222, 228);
            b.ForeColor = enabled ? Color.White : Color.FromArgb(110, 119, 129);
        }

        void SetBusy(bool b) { busy = b; UseWaitCursor = b && !rec.Recording; UpdateButtons(); }

        // ---------- yozish ----------
        void ToggleRecord()
        {
            if (!rec.Recording)
            {
                if (busy) return;
                try { rec.Start(); }
                catch (Exception ex) { Status("Mikrofon ishlamadi: " + ex.Message, Red); return; }
                btnRec.BackColor = Color.FromArgb(36, 41, 47);
                lblRecHint.Text = "Yozilmoqda… Gaplashavering. Tugagach tugmani bosing (7 daqiqagacha).";
                Status("", Gray);
                UpdateButtons();
                return;
            }
            StopAndSend();
        }

        void StopAndSend()
        {
            double secs = (DateTime.Now - rec.Started).TotalSeconds;
            byte[] wav;
            try { wav = rec.Stop(); }
            catch (Exception ex) { ResetRecButton(); Status("Yozuvni saqlab bo'lmadi: " + ex.Message, Red); return; }
            ResetRecButton();
            if (secs < 3 || wav == null || wav.Length < 4000) { Status("Juda qisqa yozuv. Qayta yozing.", Red); return; }
            SendAudio(wav, "qabul.wav", "audio/wav");
        }

        void PickFile()
        {
            using (var d = new OpenFileDialog { Filter = "Audio|*.wav;*.mp3;*.ogg;*.oga;*.opus;*.m4a;*.aac;*.flac|Hammasi|*.*" })
            {
                if (d.ShowDialog(this) != DialogResult.OK) return;
                var info = new FileInfo(d.FileName);
                if (info.Length > 15 * 1024 * 1024) { Status("Fayl juda katta (15 MB gacha).", Red); return; }
                string ext = info.Extension.TrimStart('.').ToLowerInvariant();
                string mime = ext == "mp3" ? "audio/mpeg" : ext == "wav" ? "audio/wav" : ext == "m4a" ? "audio/mp4" :
                    ext == "aac" ? "audio/aac" : ext == "flac" ? "audio/flac" : "audio/ogg";
                SendAudio(File.ReadAllBytes(d.FileName), "qabul." + ext, mime);
            }
        }

        void SendAudio(byte[] data, string name, string mime)
        {
            SetBusy(true);
            btnRec.Text = "AI tahlil qilmoqda…";
            btnRec.BackColor = Gray;
            Status("Audio serverga yuborildi. AI suhbatni tahlil qilmoqda (10–60 soniya)…", Gray);
            Run(() => api.PostFile("/api/desktop/scribe", "audio", name, mime, data), ShowNoteAndFill, err =>
            {
                ResetRecButton();
                Status(err, Red);
            });
        }

        void ResetRecButton()
        {
            btnRec.Text = "●  Qabulni yozish";
            btnRec.BackColor = Red;
            lblRecHint.Text = "Bemor bilan gaplashing, tugagach shu tugmani yana bosing.";
            UpdateButtons();
        }

        void ShowNoteAndFill(Dictionary<string, object> r) { ShowNote(r, true); LoadNotes(noteId); }

        void ShowNote(Dictionary<string, object> r, bool autoFill)
        {
            ResetRecButton();
            noteId = int.Parse(Api.Str(r, "note_id"));
            var n = Api.Obj(r, "note");
            var p = Api.Obj(n, "patient");
            var body = Api.Obj(n, "note");
            var sb = new StringBuilder();
            var parts = new List<string>();
            foreach (var key in new[] { "name", "birth", "gender", "address" }) { var v = Api.Str(p, key).Trim(); if (v.Length > 0) parts.Add(v); }
            if (parts.Count > 0) sb.AppendLine("Bemor: " + string.Join(", ", parts));
            if (Api.Str(body, "complaint").Length > 0) sb.AppendLine("Shikoyat: " + Api.Str(body, "complaint"));
            if (Api.Str(body, "diagnosis").Length > 0)
                sb.AppendLine("Tashxis: " + Api.Str(body, "diagnosis") + (Api.Str(n, "icd10").Length > 0 ? " (MKB-10: " + Api.Str(n, "icd10") + ")" : ""));
            var meds = Api.List(n, "medications");
            if (meds.Count > 0)
            {
                var names = new List<string>();
                foreach (var m in meds) names.Add(Api.Str(m as Dictionary<string, object>, "name"));
                sb.AppendLine("Dorilar: " + string.Join(", ", names));
            }
            foreach (var c in Api.List(r, "checks")) sb.AppendLine("⚠ " + c);
            if (Api.Str(r, "audio_saved") == "True") sb.AppendLine("🔒 Audio o'qitish uchun shifrlangan holda saqlandi.");
            tbSummary.Text = sb.ToString().TrimEnd().Replace("\n", "\r\n");
            lv.Items.Clear();
            RefreshWindows();
            UpdateButtons();
            if (autoFill) ScanAndMap(true);   // tasdiqlash ro'yxatisiz: shifokor ishlagan oyna darhol to'ldiriladi
        }

        // ---------- oynalar ----------
        void OnTick(object sender, EventArgs e)
        {
            if (rec.Recording)
            {
                int s = (int)(DateTime.Now - rec.Started).TotalSeconds;
                btnRec.Text = "■  Tugatish   " + (s / 60) + ":" + (s % 60).ToString("00");
                if (s >= MaxSeconds) StopAndSend();
            }
            IntPtr fg = GetForegroundWindow();
            uint pid;
            if (fg != IntPtr.Zero && fg != Handle && GetWindowThreadProcessId(fg, out pid) != 0 && pid != OwnPid && !Skipped(fg))
            {
                lastExternal = fg;   // o'z oynalarimiz, Explorer va h.k. hisobga olinmaydi
                if (picking) FinishPick(fg);
            }
        }

        // Bu dasturlarga hech qachon yozmaymiz (Explorer manzil satri, terminal, messenjer, Windows oynalari)
        static readonly HashSet<string> SkipProcesses = new HashSet<string>(StringComparer.OrdinalIgnoreCase) {
            "explorer", "cmd", "powershell", "pwsh", "WindowsTerminal", "OpenConsole", "conhost", "Taskmgr", "regedit", "mmc",
            "ApplicationFrameHost", "SystemSettings", "TextInputHost", "ShellExperienceHost", "SearchHost", "SearchApp",
            "StartMenuExperienceHost", "LockApp", "Telegram", "WhatsApp", "claude", "Code", "devenv", "notepad++" };
        static readonly Dictionary<uint, bool> skipCache = new Dictionary<uint, bool>();

        static bool Skipped(IntPtr h)
        {
            uint pid;
            if (GetWindowThreadProcessId(h, out pid) == 0) return true;
            if (pid == OwnPid) return true;
            bool r;
            if (skipCache.TryGetValue(pid, out r)) return r;
            try { r = SkipProcesses.Contains(System.Diagnostics.Process.GetProcessById((int)pid).ProcessName); } catch { r = true; }
            skipCache[pid] = r;
            return r;
        }

        bool RefreshWindows()
        {
            var items = new List<WinItem>();
            try
            {
                var wins = AutomationElement.RootElement.FindAll(TreeScope.Children, Condition.TrueCondition);
                foreach (AutomationElement w in wins)
                {
                    string name; IntPtr h;
                    try { name = (w.Current.Name ?? "").Trim(); h = new IntPtr(w.Current.NativeWindowHandle); } catch { continue; }
                    if (name.Length == 0 || h == Handle || h == IntPtr.Zero || name == "Program Manager" || name.StartsWith("Qabul AI")) continue;
                    if (Skipped(h)) continue;
                    items.Add(new WinItem { Hwnd = h, Title = name.Length > 90 ? name.Substring(0, 90) + "…" : name });
                }
            }
            catch { }
            // Faqat shifokor o'zi ko'rsatgan oyna tanlanadi — tasodifiy oynaga (YouTube va h.k.) yozilmaydi
            cbWindows.Items.Clear();
            int sel = -1;
            for (int i = 0; i < items.Count; i++)
            {
                cbWindows.Items.Add(items[i]);
                if (targetHwnd != IntPtr.Zero && items[i].Hwnd == targetHwnd) sel = i;
            }
            if (sel < 0) targetHwnd = IntPtr.Zero;   // oyna yopilgan
            cbWindows.SelectedIndex = sel;
            UpdateButtons();
            return sel >= 0;
        }

        void ScanAndMap(bool auto)
        {
            if (auto && !RefreshWindows())   // faqat shifokor ① da ko'rsatgan oyna avtomatik to'ldiriladi
            {
                Status("Qabul tayyor. ① da DMED oynasini ko'rsating va ③ «DMED'ga yozish»ni bosing.", Green);
                return;
            }
            var w = cbWindows.SelectedItem as WinItem;
            if (w == null) { Status("Avval ① «Oynani ko'rsatish»ni bosing va DMED oynasini bosing.", Red); return; }
            targetHwnd = w.Hwnd;
            SetBusy(true);
            Status("Oyna maydonlari o'qilmoqda…", Gray);
            int id = noteId;
            RunSta(() =>
            {
                var el = Scanner.FromHandle(w.Hwnd);
                if (el == null) throw new ApiException("Oyna yopilgan. Ro'yxatni yangilang («Yangilash»).", 0);
                var fs = Scanner.Scan(el);
                if (fs.Count < 3) { Thread.Sleep(1500); var again = Scanner.Scan(el); if (again.Count > fs.Count) fs = again; }  // brauzer kechikadi
                if (fs.Count == 0)
                    throw new ApiException("Bu oynada to'ldiriladigan maydon topilmadi. Formani oching (masalan, yangi ko'rik) va qayta bosing.", 0);
                fields = fs;
                var list = new List<object>();
                foreach (var f in fs)
                {
                    var d = new Dictionary<string, object> { { "index", f.Index }, { "key", f.Key }, { "label", f.Label ?? "" }, { "kind", f.Kind } };
                    if (f.Options != null) d["options"] = f.Options;
                    list.Add(d);
                }
                return api.PostJson("/api/desktop/map", new Dictionary<string, object> { { "note_id", id }, { "fields", list } });
            }, r =>
            {
                lv.BeginUpdate();
                lv.Items.Clear();
                int filled = 0;
                foreach (var o in Api.List(r, "plan"))
                {
                    var p = o as Dictionary<string, object>;
                    if (Api.Str(p, "source").Length == 0) continue;
                    var row = new PlanRow { Key = Api.Str(p, "key"), Label = Api.Str(p, "label"), Value = Api.Str(p, "value"), By = Api.Str(p, "by") };
                    var it = new ListViewItem(row.Label);
                    it.SubItems.Add(OneLine(row.Value.Length > 0 ? row.Value : "— suhbatda yo'q"));
                    it.SubItems.Add(row.By == "AI" ? "AI" : "");
                    it.Tag = row;
                    if (row.Value.Length == 0) it.ForeColor = Gray; else filled++;
                    lv.Items.Add(it);
                }
                lv.EndUpdate();
                SetBusy(false);
                if (filled == 0)
                {
                    Status("Bu oynada yozuvga mos maydon topilmadi. DMED'da ko'rik oynasini oching va qayta bosing.", Red);
                    return;
                }
                if (filled < 3)
                {
                    // Tanlangan oyna tibbiy formaga o'xshamaydi — boshqa dasturga yozib yubormaslik uchun
                    if (auto || MessageBox.Show(this, "«" + w.Title + "» oynasi tibbiy formaga o'xshamaydi (faqat " + filled +
                            " ta maydon mos keldi).\n\nBaribir shu oynaga yozilsinmi?", "Qabul AI", MessageBoxButtons.YesNo,
                            MessageBoxIcon.Warning, MessageBoxDefaultButton.Button2) != DialogResult.Yes)
                    {
                        Status("Bu oynada tibbiy forma topilmadi — hech narsa yozilmadi. DMED oynasini tanlang.", Red);
                        return;
                    }
                }
                FillRows();
            }, err => Status(err, Red));
        }

        static string OneLine(string s) { s = s.Replace("\r", "").Replace("\n", "; "); return s.Length > 80 ? s.Substring(0, 80) + "…" : s; }

        void EditSelected()
        {
            if (lv.SelectedItems.Count == 0) return;
            var it = lv.SelectedItems[0];
            var row = (PlanRow)it.Tag;
            using (var f = new Form { Text = row.Label, Width = S(420), Height = S(260), StartPosition = FormStartPosition.CenterParent,
                FormBorderStyle = FormBorderStyle.FixedDialog, MinimizeBox = false, MaximizeBox = false, TopMost = true, Font = Font })
            {
                var tb = new TextBox { Multiline = true, Dock = DockStyle.Top, Height = S(150), Text = row.Value.Replace("\n", "\r\n"), ScrollBars = ScrollBars.Vertical };
                var ok = new Button { Text = "Saqlash", DialogResult = DialogResult.OK, Dock = DockStyle.Bottom, Height = S(36) };
                f.Controls.Add(tb); f.Controls.Add(ok); f.AcceptButton = null;
                if (f.ShowDialog(this) != DialogResult.OK) return;
                row.Value = tb.Text.Replace("\r\n", "\n").Trim();
                it.SubItems[1].Text = OneLine(row.Value.Length > 0 ? row.Value : "— bo'sh");
                it.Checked = row.Value.Length > 0;
                it.ForeColor = row.Value.Length > 0 ? Color.Black : Gray;
            }
            UpdateButtons();
        }

        void FillRows()
        {
            if (fields == null) return;
            var jobs = new List<KeyValuePair<ListViewItem, PlanRow>>();
            foreach (ListViewItem it in lv.Items)
            {
                var row = (PlanRow)it.Tag;
                if (row.Value.Length > 0) jobs.Add(new KeyValuePair<ListViewItem, PlanRow>(it, row));
                it.SubItems[2].Text = "";
            }
            if (jobs.Count == 0) return;
            SetBusy(true);
            Status("To'ldirilmoqda…", Gray);
            IntPtr hwnd = targetHwnd;
            var fs = fields;
            RunSta(() =>
            {
                Scanner.TargetWindow = hwnd;
                SetForegroundWindow(hwnd);
                Thread.Sleep(200);
                int ok = 0;
                foreach (var j in jobs)
                {
                    Field f = null;
                    foreach (var x in fs) if (x.Key == j.Value.Key) { f = x; break; }
                    string res = f == null ? "topilmadi" : Scanner.Fill(f, j.Value.Value);
                    if (res.StartsWith("ok")) ok++;
                    var item = j.Key;
                    BeginInvoke((Action)(() =>
                    {
                        item.SubItems[2].Text = res.StartsWith("ok") ? "✓" : "✗";
                        item.ForeColor = res.StartsWith("ok") ? Green : Red;
                        if (!res.StartsWith("ok")) item.ToolTipText = res;
                    }));
                    Thread.Sleep(150);   // birin-ketin, ko'z bilan kuzatsa bo'ladi
                }
                return new Dictionary<string, object> { { "ok", ok }, { "total", jobs.Count } };
            }, r =>
            {
                SetBusy(false);
                int ok = int.Parse(Api.Str(r, "ok")), total = int.Parse(Api.Str(r, "total"));
                Status(ok + " / " + total + " ta maydon to'ldirildi. Formani tekshiring, xato bo'lsa o'sha yerda tuzating va «Saqlash»ni o'zingiz bosing." +
                       (ok < total ? " ✗ belgili maydonlarni qo'lda to'ldiring." : ""), ok == total ? Green : Red);
            }, err => Status(err, Red));
        }

        void ShowExtensionHelp()
        {
            string dir = Directory.Exists(Install.ExtensionDir) ? Install.ExtensionDir :
                Path.Combine(Path.GetDirectoryName(System.Reflection.Assembly.GetExecutingAssembly().Location), "kengaytma");
            using (var f = new Form { Text = "Brauzer kengaytmasi", Width = S(460), Height = S(340), StartPosition = FormStartPosition.CenterParent,
                FormBorderStyle = FormBorderStyle.FixedDialog, MinimizeBox = false, MaximizeBox = false, TopMost = true, Font = Font, BackColor = Color.White })
            {
                var l = new Label { Left = S(16), Top = S(12), Width = S(410), Height = S(170), Text =
                    "Qabul AI brauzerda ham ishlaydi (Edge yoki Chrome yon paneli) — desktop dasturisiz ham.\n\n" +
                    "1. «Kengaytmalar sahifasi»ni oching va «Developer mode» (Режим разработчика) ni yoqing.\n" +
                    "2. «Load unpacked» (Загрузить распакованное) ni bosing.\n" +
                    "3. «Papkani ochish» chiqargan kengaytma papkasini tanlang.\n\n" +
                    "Keyin brauzer paneldagi Qabul AI belgisini bosing — yon panel ochiladi." };
                f.Controls.Add(l);
                var b1 = new Button { Text = "Kengaytmalar sahifasi (Edge)", Left = S(16), Top = S(190), Width = S(200), Height = S(34) };
                b1.Click += delegate { Install.OpenBrowserExtensionsPage("edge"); };
                var b2 = new Button { Text = "Chrome", Left = S(222), Top = S(190), Width = S(100), Height = S(34) };
                b2.Click += delegate { Install.OpenBrowserExtensionsPage("chrome"); };
                var b3 = new Button { Text = "Papkani ochish", Left = S(16), Top = S(232), Width = S(200), Height = S(34) };
                b3.Click += delegate { Install.OpenFolder(dir); };
                f.Controls.Add(b1); f.Controls.Add(b2); f.Controls.Add(b3);
                f.ShowDialog(this);
            }
        }

        // ---------- yordamchilar ----------
        void Status(string text, Color color) { lblStatus.ForeColor = color; lblStatus.Text = text; }

        void Run(Func<Dictionary<string, object>> work, Action<Dictionary<string, object>> done, Action<string> fail)
        {
            Start(work, done, fail, ApartmentState.MTA);
        }

        void RunSta(Func<Dictionary<string, object>> work, Action<Dictionary<string, object>> done, Action<string> fail)
        {
            Start(work, done, fail, ApartmentState.STA);   // bufer va klaviatura uchun STA kerak
        }

        void Start(Func<Dictionary<string, object>> work, Action<Dictionary<string, object>> done, Action<string> fail, ApartmentState apt)
        {
            var t = new Thread(() =>
            {
                Dictionary<string, object> r = null;
                string err = null;
                int status = 0;
                try { r = work(); }
                catch (ApiException ex) { err = ex.Message; status = ex.Status; }
                catch (Exception ex) { err = "Xato: " + ex.Message; }
                try
                {
                    BeginInvoke((Action)(() =>
                    {
                        SetBusy(false);
                        if (status == 401 && workPanel.Visible) { api.Token = null; Settings.SaveToken(null); ShowLogin("Sessiya tugagan — qayta kiring."); return; }
                        if (err != null) fail(err); else done(r);
                    }));
                }
                catch (InvalidOperationException) { }   // oyna yopilgan
            }) { IsBackground = true };
            t.SetApartmentState(apt);
            t.Start();
        }
    }
}
