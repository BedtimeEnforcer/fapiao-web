// Win11 轻量版。每个报告使用同一个运行环境中的独立窗口。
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
    readonly bool primary;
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
        using (var main = new Assistant(true)) {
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
                    await main.Initialize();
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

    Assistant(bool isMain) {
        primary = isMain;
        Text = primary ? "报销助手" : "报销助手 · 预览";
        Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath);
        StartPosition = FormStartPosition.CenterScreen;
        Size = new Size(1240, 850);
        MinimumSize = new Size(720, 500);
        if (primary) WindowState = FormWindowState.Maximized;
        BackColor = view.DefaultBackgroundColor = Color.FromArgb(16, 24, 36);
        view.Dock = DockStyle.Fill;
        Controls.Add(view);
        if (primary) FormClosing += CheckClose;
    }

    static bool Local(string url) {
        return String.IsNullOrEmpty(url) || url == "about:blank" || url.StartsWith(origin, StringComparison.Ordinal);
    }

    async Task Initialize() {
        await view.EnsureCoreWebView2Async(environment);
        var page = view.CoreWebView2;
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
        page.WindowCloseRequested += (s, e) => BeginInvoke(new Action(Close));
        page.NewWindowRequested += OpenPreview;
        if (!primary) page.DocumentTitleChanged += (s, e) => {
            if (!String.IsNullOrEmpty(page.DocumentTitle)) Text = page.DocumentTitle + " · 报销助手";
        };
    }

    async void OpenPreview(object sender, CoreWebView2NewWindowRequestedEventArgs args) {
        args.Handled = true;
        if (!Local(args.Uri)) return;
        using (var pending = args.GetDeferral()) {
            var child = new Assistant(false);
            try {
                child.Show(this);
                await child.Initialize();
                args.NewWindow = child.view.CoreWebView2;
            } catch (Exception) {
                if (child.IsDisposed) return;
                child.Close();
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
            if (state == "2" || OwnedForms.Length > 0) {
                var message = (state == "2" ? "还有未保存的行程修改。" : "")
                    + (OwnedForms.Length > 0 ? "退出后将关闭所有预览窗口。" : "") + "确认退出？";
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
