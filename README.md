# 报销助手

Windows 上本地跑的发票整理工具，起因是自己报销时发票攒了一堆，手动重命名、合并、拼行程单实在烦。

干的事就这些：导入电子发票（PDF / 部分 OFD），解析完之后核对抬头、按规则批量重命名、合并 PDF，再把火车/飞机/住宿这些凑成一张交通住宿行程单。所有东西都在本机处理，后端是 Python + FastAPI + SQLite，前端是原生 HTML/CSS/JS，没接云端，也没接什么大模型服务。

更细的说明在 `docs/ARCHITECTURE.md`（结构和数据流）和 `docs/PRIVACY.md`（数据放哪）。

## Windows 独立版 v0.5.2

新版已修复原地改名后工作台和发票库仍显示旧名的问题。轻量版使用标签页预览，自带运行时的离线版使用独立预览窗口。

两个版本均为 64 位单文件，下载一个 EXE 即可。文件名里的 Win11 和 Win10 表示推荐环境。已安装 WebView2 运行时的 Win10 电脑也可以先试轻量版。两个版本都无需安装 Python 或打开外部浏览器。

| 下载 | 适用环境 |
| --- | --- |
| [轻量版（文件名含 Win11）](https://github.com/BedtimeEnforcer/fapiao-web/releases/download/v0.5.2/BaoXiaoAssistant-v0.5.2-Win11-x64.exe) | 使用系统已有的 WebView2，支持标签页预览。适合 Win11 和已有该运行时的 Win10。 |
| [离线版（文件名含 Win10）](https://github.com/BedtimeEnforcer/fapiao-web/releases/download/v0.5.2/BaoXiaoAssistant-v0.5.2-Win10-x64.exe) | 内置 Electron，适合缺少 WebView2 或无法确认运行环境的电脑。面向 Win10 22H2 x64，也可在 Win11 使用。 |

启动时需要解压，请等工作台出现，避免连续双击。如果提示缺少 WebView2，请改用离线版。

程序在本机回环地址 `127.0.0.1:8766` 启动服务，关闭主窗口即退出。请先关闭旧版服务。单文件会解压到当前用户临时目录，启动时请留出约 1 GB 可用空间。程序未做代码签名，可用发布页的 SHA256SUMS.txt 核验下载文件。

两个版本沿用同一 Windows 用户的发票库、上传原件与报告。窗口偏好保存在各自独立的本机配置目录，首次切换请重新填写抬头、税号和输出目录。复制 EXE 不会带走这些数据。

- 先去「设置」填自己的公司抬头和税号。程序里不内置任何抬头，填错了核对结果就别信。
- 导入的发票副本会存进本机发票库；原地重命名经确认后直接修改原件名称。复制后改名只在输出目录生成新文件。
- 软件没签名，Windows 可能弹安全提示。从本仓库 Release 下的可以用附带的 SHA-256 文件对一下。
- 便携版只在我的 Windows 环境里实际跑过启动、导入和 PDF 预览，其他机器没条件逐个验。出问题先看是不是票本身的问题。
- 它不是验真工具，解析结果要人工复核一遍再交财务。

混合导入时，运单明细、审核单和行程单等材料会单独计数，待判定文件也会保留供核对。这两类文件都不会计入发票金额或合并件。合并 PDF 按实际票数命名，行程单按出行月份、票种和张数命名。再次保存同名文件会自动追加序号。

常用的几块功能：发票库里能搜索、按日期筛、攒着分批加进工作台；抬头按名称+税号核对，没识别出入住/退房日期的住宿票会拿开票日当退房日兜底、入住日留空，补上日期后自动算晚数；行程单按时间排，住宿插在对应交通段之间，也能画到地图上看看。批量重命名可以选复制输出，也可以原地改名——原地改会动原件文件名，点之前务必看预览。

局限也说一下：主要吃能提取出文字的电子 PDF 和一部分 OFD，纯扫描件、版式太怪、字段缺失的票经常要手工补；OFD 没有同名 PDF 时没法在页面里预览，也没做通用渲染；没有自动备份，数据丢了找不回来，自己记得备份。

数据默认放在 `%LOCALAPPDATA%\发票助手` 下面（`data` 是发票库和副本，`uploads` 是上传文件，`reports` 是生成的报告），抬头税号等偏好在独立窗口的配置中。把 exe 拷到另一台电脑不会把数据带过去，这个放心。

## 跑源码

在 Windows + Python 3.14 上验证过：

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe server/main.py
```

打开 `http://127.0.0.1:8765/`。注意源码版是 8765，便携版是 8766，两边的抬头等设置不互通。前端不用 npm，不用构建。

打包成单文件 exe（建议在干净克隆里打，别把个人票据混进资源目录）：

```powershell
python -m pip install -r requirements-build.txt
powershell -File packaging/build_windows.ps1 -Python python
```

在 `dist/` 生成两个带版本和平台标记的 EXE。环境是 Windows x64 + PyInstaller 6.20.0。成品只发 Release，不进 git 历史。

有个不碰发票库的小回归测试：

```powershell
node tests/test_settings_privacy.mjs
```

## 目录

```
server/     后端，main.py 是入口，routes/ 管 HTTP，core/ 放解析/核对/重命名/合并/行程的逻辑
web/        前端页面，js / css / assets
assets/     地图、机场站点目录、本地前端依赖
packaging/  Windows 打包配置
tests/      回归测试，不含真实票据
docs/       架构和隐私说明
```


## 构建依赖与离线分发

构建脚本从微软 NuGet 获取 Microsoft.Web.WebView2 1.0.3650.58，从 Electron 官方 GitHub 获取 45.8.2 的 x64 存档，按脚本固定的 SHA-256 校验。仅在构建时下载，缓存于 `%TEMP%\BaoXiaoBuildCache`，可用 `-Cache` 指定已有缓存。使用系统 .NET Framework 编译器，不安装全局组件。输出位于 `dist/`。清理构建缓存不会影响已生成的 EXE。内置引擎需要随新版应用更新。
