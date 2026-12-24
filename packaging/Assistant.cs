// Win11 轻量版。工作台和各预览使用同一 WebView2 环境，保留页面与滚动状态。
using System.Collections.Generic;
using System;
using System.IO;
using System.Drawing;
using System.Windows.Forms;
using System.Threading.Tasks;
using System.Runtime.InteropServices;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

internal sealed class Assistant : Form {
    [DllImport("user32.dll")]
    static extern bool SetProcessDpiAwarenessContext(IntPtr context);
    static string origin;
    static CoreWebView2Environment environment;
    readonly WebView2 view = new WebView2();
    readonly Panel pages = new Panel { Dock = DockStyle.Fill };
    readonly FlowLayoutPanel strip = new FlowLayoutPanel {
        Dock = DockStyle.Top, AutoSize = true, WrapContents = true, Visible = false,
        BackColor = Color.FromArgb(14, 23, 36), Padding = new Padding(6, 4, 6, 0)
    };
    readonly Dictionary<WebView2, Button> tabs = new Dictionary<WebView2, Button>();
    WebView2 current;
    bool checking, approved;

    [STAThread]
    static int Main(string[] args) {
        ushort port;
        if ((args.Length < 1 || args.Length > 2) || !ushort.TryParse(args[0], out port) || port == 0) return 1;
        origin = "http://127.0.0.1:" + port + "/";
        try { SetProcessDpiAwarenessContext(new IntPtr(-4)); }
        catch (EntryPointNotFoundException) { }
        Application.EnableVisualStyles();
        Application.SetCompatibleTextRenderingDefault(false);
        using (var main = new Assistant()) {
            main.Shown += async delegate {
                try {
                    var profile = Path.Combine(Environment.GetEnvironmentVariable("LOCALAPPDATA"),
                                               "发票助手", "Desktop", "WebView2");
                    string flags = "--disable-background-networking --disable-component-update --no-proxy-server";
                    ushort debugPort;
                    if (args.Length == 2 && ushort.TryParse(args[1], out debugPort) && debugPort > 1024)
                        flags += " --remote-debugging-port=" + debugPort;
                    var options = new CoreWebView2EnvironmentOptions(flags);
                    environment = await CoreWebView2Environment.CreateAsync(null, profile, options);
                    await main.Initialize(main.view);
                    main.view.CoreWebView2.Navigate(origin);
                } catch (Exception error) {
                    if (main.IsDisposed) return;
                    string problem = error is WebView2RuntimeNotFoundException
                        ? "系统缺少 WebView2。请使用自带运行时的 Win10 离线版，也可在 Win11 运行。"
                        : "窗口启动失败，请检查系统 WebView2 和用户目录权限，或改用 Win10 离线版。";
                    MessageBox.Show(main, problem + "\n错误码 " + error.HResult.ToString("X8"), "报销助手");
                    Environment.ExitCode = 2;
                    main.approved = true;
                    main.Close();
                }
            };
            Application.Run(main);
        }
        return Environment.ExitCode;
    }

    Assistant() {
        Text = "报销助手";
        Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath);
        StartPosition = FormStartPosition.CenterScreen;
        Size = new Size(1240, 850);
        MinimumSize = new Size(720, 500);
        WindowState = FormWindowState.Maximized;
        BackColor = Color.FromArgb(16, 24, 36);
        Controls.Add(pages);
        Controls.Add(strip);
        AddView(view);
        ShowPage(view);
        FormClosing += CheckClose;
    }

    void AddView(WebView2 browser) {
        browser.DefaultBackgroundColor = BackColor;
        browser.Dock = DockStyle.Fill;
        browser.Visible = false;
        pages.Controls.Add(browser);
        browser.KeyDown += (s, e) => {
            if (!e.Control || current != browser) return;
            if (e.KeyCode == Keys.W && browser != view) {
                e.Handled = true;
                BeginInvoke(new Action(() => ClosePage(browser)));
            } else if (e.KeyCode == Keys.Tab && tabs.Count > 1) {
                int index = strip.Controls.IndexOf(tabs[current].Parent);
                var button = strip.Controls[(index + (e.Shift ? tabs.Count - 1 : 1)) % tabs.Count];
                e.Handled = true;
                ShowPage((WebView2)button.Tag);
            }
        };
    }

    Button TabButton(string caption, DockStyle dock) {
        var button = new Button {
            Text = caption, Dock = dock, FlatStyle = FlatStyle.Flat, UseMnemonic = false,
            TextAlign = ContentAlignment.MiddleCenter, AutoEllipsis = true, Cursor = Cursors.Hand,
            BackColor = Color.Transparent, ForeColor = Color.FromArgb(187, 206, 229)
        };
        button.FlatAppearance.BorderSize = 0;
        button.FlatAppearance.MouseOverBackColor = Color.FromArgb(48, 71, 100);
        return button;
    }

    void ShowPage(WebView2 browser) {
        if (browser.IsDisposed || IsDisposed) return;
        if (!tabs.ContainsKey(browser)) {
            var slot = new Panel { Tag = browser, Margin = new Padding(2, 0, 2, 0),
                Width = (int)((browser == view ? 105 : 169) * dpi), Height = (int)(34 * dpi) };
            var name = TabButton(browser == view ? "工作台" : "预览", DockStyle.Fill);
            name.Click += (s, e) => ShowPage(browser);
            slot.Controls.Add(name);
            if (browser != view) {
                var close = TabButton("×", DockStyle.Right);
                close.AccessibleName = "关闭预览";
                close.Width = (int)(30 * dpi);
                close.Click += (s, e) => ClosePage(browser);
                slot.Controls.Add(close);
            }
            strip.Controls.Add(slot);
            tabs.Add(browser, name);
            strip.Visible = tabs.Count > 1;
        }
        current = browser;
        foreach (var item in tabs) {
            bool selected = item.Key == browser;
            item.Value.Parent.BackColor = selected ? Color.FromArgb(35, 60, 90) : strip.BackColor;
            item.Value.ForeColor = selected ? Color.FromArgb(130, 215, 255) : Color.FromArgb(184, 202, 222);
            item.Key.Visible = selected;
        }
        browser.BringToFront();
        browser.Focus();
    }

    void ClosePage(WebView2 browser) {
        if (browser.IsDisposed || IsDisposed || browser == view) return;
        Button tab;
        if (tabs.TryGetValue(browser, out tab)) {
            var slot = tab.Parent;
            int index = strip.Controls.IndexOf(slot);
            tabs.Remove(browser);
            strip.Controls.Remove(slot);
            slot.Dispose();
            strip.Visible = tabs.Count > 1;
            if (current == browser) ShowPage((WebView2)strip.Controls[Math.Max(0, index - 1)].Tag);
        }
        pages.Controls.Remove(browser);
        browser.Dispose();
    }

    float dpi {
        get { using (var g = CreateGraphics()) return g.DpiX / 96f; }
    }

    static bool Local(string url) {
        return String.IsNullOrEmpty(url) || url == "about:blank" || url.StartsWith(origin, StringComparison.Ordinal);
    }

    async Task Initialize(WebView2 browser) {
        await browser.EnsureCoreWebView2Async(environment);
        var page = browser.CoreWebView2;
        page.Settings.IsStatusBarEnabled = false;
        page.Settings.AreHostObjectsAllowed = false;
        page.Settings.IsWebMessageEnabled = false;
        page.NavigationStarting += (s, e) => { if (!Local(e.Uri)) e.Cancel = true; };
        page.AddWebResourceRequestedFilter("*", CoreWebView2WebResourceContext.All);
        page.WebResourceRequested += (s, e) => {
            string url = e.Request.Uri;
            if (!Local(url) && !url.StartsWith("data:") && !url.StartsWith("blob:")
                && !url.StartsWith("chrome-extension:") && !url.StartsWith("edge:"))
                e.Response = environment.CreateWebResourceResponse(null, 403, "Blocked", "");
        };
        page.PermissionRequested += (s, e) => e.State = CoreWebView2PermissionState.Deny;
        page.WindowCloseRequested += (s, e) => BeginInvoke(new Action(() => {
            if (browser == view) Close();
            else ClosePage(browser);
        }));
        page.NewWindowRequested += OpenPreview;
        if (browser == view) return;
        // 先占位的空白页可能直接关闭（例如只合并文件），不应闪出空标签。
        page.SourceChanged += (s, e) => {
            if (!tabs.ContainsKey(browser) && page.Source.StartsWith(origin, StringComparison.Ordinal)) {
                ShowPage(browser);
                if (tabs.ContainsKey(browser)) tabs[browser].Text =
                    page.Source.StartsWith(origin + "api/") ? "发票预览" : "报告预览";
            }
        };
        page.DocumentTitleChanged += (s, e) => {
            Button tab;
            var title = page.DocumentTitle;
            if (tabs.TryGetValue(browser, out tab) && !String.IsNullOrWhiteSpace(title)
                && !title.StartsWith("http") && title != "about:blank")
                tab.Text = title.Split('·')[0].Trim();
        };
    }

    async void OpenPreview(object sender, CoreWebView2NewWindowRequestedEventArgs args) {
        args.Handled = true;
        if (!Local(args.Uri)) return;
        using (var pending = args.GetDeferral()) {
            var child = new WebView2();
            try {
                AddView(child);
                await Initialize(child);
                args.NewWindow = child.CoreWebView2;
            } catch (Exception) {
                if (child.IsDisposed) return;
                ClosePage(child);
                MessageBox.Show(this, "预览窗口打开失败，请重新生成或查看已保存的报告。", "报销助手");
            }
        }
    }

    async void CheckClose(object sender, FormClosingEventArgs args) {
        if (approved || view.CoreWebView2 == null || args.CloseReason != CloseReason.UserClosing) return;
        args.Cancel = true;
        if (checking) return;
        checking = true;
        try {
            string state = await view.ExecuteScriptAsync(
                "typeof wbRunBusy !== 'undefined' && wbRunBusy ? 1 : " +
                "typeof journeyDirty === 'function' && (journeyDirty(el.detailBody) || journeyDirty($('vaultJourneyDrawer'))) ? 2 : 0");
            if (state == "1") {
                MessageBox.Show(this, "任务正在处理，请等待完成后再退出。", "报销助手");
                return;
            }
            if (state == "2" || tabs.Count > 1) {
                var message = (state == "2" ? "还有未保存的行程修改。" : "")
                    + (tabs.Count > 1 ? "退出后将关闭所有预览标签页。" : "") + "确认退出？";
                if (MessageBox.Show(this, message, "报销助手", MessageBoxButtons.YesNo,
                    MessageBoxIcon.Warning, MessageBoxDefaultButton.Button2) != DialogResult.Yes) return;
            }
        } catch (InvalidOperationException) { }
        catch (COMException) { }
        finally { checking = false; }
        approved = true;
        if (!IsDisposed) BeginInvoke(new Action(Close));
    }
}
