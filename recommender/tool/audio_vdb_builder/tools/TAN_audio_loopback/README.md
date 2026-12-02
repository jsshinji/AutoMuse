# TAN audio loopback

Windows 上把"当前正在播放的声音"（网页 / 播放器 / 任何应用）从默认输出设备抓回来，存成 mp3 或 wav。

走 WASAPI 环回（PyAudioWPatch），**不需要立体声混音，也不需要装虚拟声卡**，而且自动跟随
当前的默认输出设备 —— 你从显示器 HDMI 换到耳机，下一次开录就自动切过去。

命令行（`run.bat`，全局热键控制）和网页控制台（`web.bat`）两种用法，共用同一套录音核心。

> 本工具是 TAN_audio_VDBBuilder 管线的**① 采集**一段，与 [`../TAN_spotify_previewer`](../TAN_spotify_previewer/readme.md) 配合使用。建库时用 `--format wav --split`，且 `--silence-len` 要小于 previewer 的曲间停顿；录音文件的 `_NN` 序号会被盘点脚本映射到播放日志的曲目，**不要手工改名**。步骤见 [runbook](../../docs/runbook.md#1-采集)。

## 用

```powershell
.\run.bat
```

**直接双击 `run.bat` 也行**，不用开终端；出错时窗口会停住让你看清，不会一闪而过。

依赖用 [uv](https://docs.astral.sh/uv/) 管。`run.bat` 里就是一句 `uv run`，它会自己按
`uv.lock` 把 `.venv` 和依赖备好，不用手动 install。然后切到浏览器，热键控制：

| 热键 | 动作 |
| --- | --- |
| `Ctrl+Alt+R` | 开始 / 停止录音 |
| `Ctrl+Alt+P` | 暂停 / 继续 |
| `Ctrl+Alt+Q` | 退出 |

这是系统级全局热键（`RegisterHotKey`），在浏览器里也生效，不用切回控制台，也不需要管理员权限。

录完的文件默认落在上层 TAN_audio_VDBBuilder 的 `audio\`（即 `AUDIO_ROOT`，git 忽略），默认文件名 `rec_20260917_101530.mp3`。

## 常用参数

```powershell
.\run.bat --list                      # 看有哪些环回设备、当前默认输出是哪个
.\run.bat --check                     # 查 ffmpeg / ffprobe / mp3 编码器齐不齐
.\run.bat --format wav                # 只出 wav（默认 mp3；both = 两个都留）
.\run.bat --bitrate 320k              # mp3 码率
.\run.bat --normalize                 # 收尾做响度归一，见下面"音量"那节
.\run.bat --duration 300 --start      # 启动即录，满 5 分钟自动停并退出
.\run.bat --outdir D:\rec             # 换输出目录
.\run.bat --device "Realtek"          # 钉死某个设备，不跟随默认输出
.\run.bat --no-hotkey                 # 不注册热键，用 Ctrl+C 停
```

不用 `run.bat` 也行，直接 `uv run loopback_rec.py --help`。

## 网页控制台

不想记参数就开网页版：

```powershell
.\web.bat
```

浏览器会自动打开 <http://127.0.0.1:8765>，里面能干的事：

- 开始 / 停止 / 暂停，实时计时、电平表、分段进度
- 所有参数在界面上改，改完立刻生效（录音中会锁住设备、分段开关、文件名前缀这三项）
- 录音列表：页面里直接试听、下载、删除，一键打开输出目录
- 日志面板：切段、转码、报错都在上面

命令行参数照样能带，当成界面的初始值：

```powershell
.\web.bat --split --silence-len 1.5 --port 9000
```

不需要额外依赖，服务端就是标准库的 `http.server`。全局热键在网页模式下一样有效。

**只监听 127.0.0.1**，局域网里的机器连不上。`--host 0.0.0.0` 可以开出去，但那等于把
录音的控制权和录音文件的下载权一起交出去了，除非你清楚在干什么，否则别动。

## ffmpeg 自检

mp3 转码和 `--normalize` 都要 ffmpeg，但它只在录音收尾时才用得上 —— 录了半小时才发现
没装就太晚了。录之前先查一下：

```powershell
.\run.bat --check
```

会报出 ffmpeg / ffprobe 在不在、版本、这个构建带不带 `libmp3lame`，再结合你当前的
`--format` 和 `--normalize` 给一句结论。缺东西时退出码是 `1`，方便塞进脚本里。

```
ffmpeg 自检
  ffmpeg      ✓ C:\Users\you\ffmpeg\bin\ffmpeg.EXE
              ffmpeg version N-111797-gf225f8d746-20230823
  libmp3lame  ✓ 能出 mp3
  ffprobe     ✓ C:\Users\you\ffmpeg\bin\ffprobe.EXE

结论：ffmpeg 就绪（mp3 转码），没问题。
```

另外两处也接上了同一套检查：

- **开录的那一刻**就会提示，不用等到收尾：`⚠ 需要 ffmpeg（mp3 转码）但没找到，收尾只会留下 wav`
- **网页控制台**设置区有一行常驻状态，改了格式或归一开关会跟着重算，旁边有「重新检测」按钮
  （装完 ffmpeg 不用重启服务）

三种结果的含义：

| 情况 | 后果 |
| --- | --- |
| ffmpeg 不在 PATH | 照样能录，但只留 wav；`--format wav` 则完全不受影响 |
| 有 ffmpeg，但不带 libmp3lame | 同上，出不了 mp3（少见，自编译的精简版会这样） |
| ffprobe 缺失 | 只影响网页文件列表里的时长显示，录音和转码都正常 |

没装的话：`winget install Gyan.FFmpeg`，装完重开终端让 PATH 生效。

## 静音自动分段

挂机录一整个歌单/播放列表时用 `--split`：中间静音够久就自动切下一个文件，每首一个 mp3。

```powershell
.\run.bat --split
```

四个参数都能随便调：

| 参数 | 默认 | 作用 |
| --- | --- | --- |
| `--silence-db` | `-45` | 低于这个电平（dBFS）算静音。底噪大就往上调（`-35`），素材很轻就往下调（`-55`） |
| `--silence-len` | `3` | 连续静音几秒才切段。曲间停顿短就调小，播客里的长停顿别误切就调大 |
| `--min-segment` | `5` | 短于这个秒数的段直接丢掉，滤掉提示音之类的碎片。`0` = 全都留着 |
| `--keep-silence` | `0.5` | 每段结尾保留几秒静音，多出来的切掉。`0` = 切得干干净净 |

```powershell
# 曲间停顿短的专辑：1.5 秒就切，结尾不留白
.\run.bat --split --silence-len 1.5 --keep-silence 0

# 播客/有声书：停顿多，放宽到 8 秒，短于 30 秒的段不要
.\run.bat --split --silence-len 8 --min-segment 30 --silence-db -50
```

行为细节：

- 段与段之间的静音**不写进文件**，所以切出来的每段都是从第一声开始
- 切完等到下一次有声音才开新文件，不会产出一堆纯静音的段
- 段内的短停顿（不到 `--silence-len`）会原样保留，不破坏段内节奏
- 文件名 `rec_20260917_100724_01.mp3`、`_02`、`_03`…；被丢弃的段不占编号
- 转码在后台线程排队，不会卡住录音

实测：4 秒响 / 4 秒静音 的测试信号，`--silence-len 2 --keep-silence 0.3` 切出 3 个文件，
每个 4.33s / 4.31s / 4.29s，正好是 4 秒内容 + 0.3 秒尾巴。

## 两个要知道的点

**音量会影响录音电平。** 环回抓到的是调过音量之后的信号，系统音量开到 5% 录出来就比原始
信号低将近 30 dB。要么录之前把音量调到 70%~80%，要么加 `--normalize`
（收尾用 ffmpeg 的 loudnorm 拉到 -16 LUFS）。实测 -43 dBFS 的素材归一后到 -15 dBFS。

**完全没声音的时候，WASAPI 一帧数据都不给。** 所以时间轴由墙上时钟驱动，静默期由程序补静音
写进文件 —— 这样录出来的长度和真实时间对得上，中间的停顿不会被吃掉。

## 依赖 / uv

- **uv** —— 没装的话：`irm https://astral.sh/uv/install.ps1 | iex`
- Python 由 uv 自己准备，版本钉在 `.python-version`（3.13）；改版本就改这个文件再 `uv sync`
- `PyAudioWPatch` 写在 `pyproject.toml`，确切版本锁在 `uv.lock`（这两个都该提交进 git）
- ffmpeg 在 PATH 上 —— 只有输出 mp3 或用 `--normalize` 时才需要；只要 wav 的话可以不装

常用 uv 操作：

```powershell
uv sync                          # 按 lock 装好 .venv（uv run 会自动做，一般不用手敲）
uv sync --upgrade                # 升级依赖并刷新 uv.lock
uv add <包名>                    # 加依赖，自动写进 pyproject.toml 和 uv.lock
uv run loopback_rec.py --split   # 直接跑，等价于 .\run.bat --split
```

## 录不到声音？

1. `.\run.bat --list`，确认标着 `<== 当前默认输出` 的那个，就是你正在听的设备
2. 网页确实在出声（停止时如果整段静音，程序会提示）
3. 独占模式：某些播放器/ASIO 驱动会独占输出设备，环回就抓不到。去
   `声音设置 → 更多声音设置 → 该设备属性 → 高级`，取消"允许应用程序独占控制此设备"
