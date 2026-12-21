'use strict';
// 内置引擎只承载报销助手，页面不拥有 Node 权限。
const { app, BrowserWindow, Menu, session, dialog } = require('electron');
const path = require('node:path');
const fs = require('node:fs');
const port = Number(process.argv[1]);
if (!Number.isInteger(port) || port <= 0 || port > 65535) process.exit(1);
const origin = 'http://127.0.0.1:' + port;
const profile = path.join(process.env.LOCALAPPDATA, '发票助手', 'Desktop', 'Chromium');
fs.mkdirSync(profile, { recursive: true });
app.setPath('userData', profile);
app.setPath('sessionData', profile);
app.setName('报销助手');
app.setAppUserModelId('BaoXiaoAssistant.Desktop');
for (const name of ['disable-background-networking', 'disable-component-update', 'no-proxy-server']) {
  app.commandLine.appendSwitch(name);
}
const local = url => !url || url === 'about:blank' || url.startsWith(origin + '/');
const options = {
  title: '报销助手', width: 1360, height: 900, minWidth: 780, minHeight: 540,
  backgroundColor: '#101824', autoHideMenuBar: true,
  icon: path.join(__dirname, 'app.ico'),
  webPreferences: { nodeIntegration: false, contextIsolation: true, sandbox: true, webSecurity: true }
};
let main;
let exiting = false;

app.on('web-contents-created', (_, contents) => {
  contents.on('will-navigate', (event, url) => {
    if (!local(url)) event.preventDefault();
  });
  contents.setWindowOpenHandler(({ url }) => local(url)
    ? { action: 'allow', overrideBrowserWindowOptions: { ...options, title: '报销助手 · 预览' } }
    : { action: 'deny' });
  contents.on('will-prevent-unload', event => {
    if (exiting || dialog.showMessageBoxSync({
      type: 'warning', message: '还有未保存的修改，确认放弃并离开？',
      buttons: ['继续编辑', '放弃修改'], cancelId: 0
    }) === 1) event.preventDefault();
  });
});

app.whenReady().then(async () => {
  Menu.setApplicationMenu(null);
  const ses = session.defaultSession;
  ses.setPermissionRequestHandler((_, permission, reply) => reply(false));
  ses.webRequest.onBeforeRequest((details, reply) => {
    const url = details.url;
    reply({ cancel: !local(url) && !/^(data:|blob:|chrome-extension:|chrome:)/.test(url) });
  });
  main = new BrowserWindow({ ...options, show: false });
  main.maximize();
  main.show();
  let checking = false, closing = false;
  main.on('close', async event => {
    if (exiting || closing) return;
    event.preventDefault();
    if (checking) return;
    checking = true;
    try {
      const busy = await main.webContents.executeJavaScript(
        "typeof wbRunBusy !== 'undefined' && wbRunBusy");
      if (busy) {
        dialog.showMessageBoxSync(main, { message: '任务正在处理，请等待完成后再退出。' });
        return;
      }
      if (BrowserWindow.getAllWindows().length > 1 && dialog.showMessageBoxSync(main, {
        message: '退出后将关闭所有预览窗口，确认退出？',
        buttons: ['取消', '退出'], cancelId: 0
      }) !== 1) return;
    } catch { /* 页面未就绪或渲染进程退出时，仍允许用户关闭窗口。 */ }
    finally { checking = false; }
    // 由页面的 beforeunload 再检查未保存的行程。
    closing = true;
    main.close();
    closing = false;
  });
  main.on('closed', () => { exiting = true; app.quit(); });
  await main.loadURL(origin + '/');
}).catch(() => {
  dialog.showErrorBox('报销助手', '无法加载工作台，请检查本机安全软件是否阻止了回环连接。');
  app.exit(2);
});
app.on('window-all-closed', () => app.quit());
