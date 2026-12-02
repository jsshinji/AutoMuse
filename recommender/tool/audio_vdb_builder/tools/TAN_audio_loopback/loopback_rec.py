#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
loopback_rec.py —— Windows WASAPI 环回录音

把"当前正在播放的声音"（网页 / 播放器 / 任何应用）直接从默认输出设备抓回来，
存成 wav 或 mp3。不需要立体声混音，不需要虚拟声卡。

依赖:  pip install PyAudioWPatch
可选:  ffmpeg 在 PATH 上（输出 mp3 或用 --normalize 时才需要）

全局热键（在浏览器里也生效，不用切回控制台）:
    Ctrl+Alt+R   开始 / 停止录音
    Ctrl+Alt+P   暂停 / 继续
    Ctrl+Alt+Q   退出
"""
from __future__ import annotations

import argparse
import array
import ctypes
import ctypes.wintypes as wt
import math
import queue
import shutil
import subprocess
import sys
import threading
import time
import wave
from datetime import datetime
from pathlib import Path

try:
    import pyaudiowpatch as pyaudio
except ImportError:
    sys.exit("缺少依赖，先执行:  pip install PyAudioWPatch")


# --------------------------------------------------------------- 控制台

def setup_console() -> None:
    """让中文在 cmd / PowerShell 里都不乱码。"""
    try:
        ctypes.WinDLL("kernel32").SetConsoleOutputCP(65001)
    except OSError:
        pass
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, OSError):
            pass


def fmt_dur(seconds: float) -> str:
    seconds = int(seconds)
    return f"{seconds // 60:02d}:{seconds % 60:02d}"


def meter(level: float, width: int = 20) -> str:
    """0..1 的峰值画成电平条 + dBFS 读数。"""
    db = 20 * math.log10(level) if level > 1e-6 else -99.0
    filled = int(max(0.0, min(1.0, (db + 60.0) / 60.0)) * width)
    return "[" + "#" * filled + "-" * (width - filled) + f"]{db:6.1f} dBFS"


# --------------------------------------------------------------- 全局热键

WM_HOTKEY = 0x0312
MOD_ALT, MOD_CONTROL, MOD_NOREPEAT = 0x0001, 0x0002, 0x4000
VK_R, VK_P, VK_Q = 0x52, 0x50, 0x51

_user32 = ctypes.WinDLL("user32", use_last_error=True)
_user32.RegisterHotKey.argtypes = (wt.HWND, ctypes.c_int, wt.UINT, wt.UINT)
_user32.RegisterHotKey.restype = wt.BOOL
_user32.GetMessageW.argtypes = (ctypes.POINTER(wt.MSG), wt.HWND, wt.UINT, wt.UINT)
_user32.GetMessageW.restype = ctypes.c_int


# --------------------------------------------------------------- ffmpeg 自检

_FFMPEG_CACHE: dict | None = None


def check_ffmpeg(refresh: bool = False) -> dict:
    """探测 ffmpeg / ffprobe 在不在，以及这个构建能不能编 mp3。

    结果缓存起来：一次运行里不会变，而且 -encoders 要起进程，别在录音收尾的
    热路径上反复跑。装完 ffmpeg 想重新探测就传 refresh=True。
    """
    global _FFMPEG_CACHE
    if _FFMPEG_CACHE is not None and not refresh:
        return _FFMPEG_CACHE

    info = {
        "ffmpeg": shutil.which("ffmpeg"),
        "ffprobe": shutil.which("ffprobe"),
        "version": "",
        "mp3": False,
        "detail": "",
    }
    if info["ffmpeg"]:
        run = lambda *a: subprocess.run(                       # noqa: E731
            [info["ffmpeg"], "-hide_banner", *a],
            capture_output=True, text=True, encoding="utf-8",
            errors="replace", timeout=20,
        )
        try:
            done = run("-version")
            if done.returncode == 0 and done.stdout:
                info["version"] = done.stdout.splitlines()[0].strip()
        except (OSError, subprocess.SubprocessError) as exc:
            info["detail"] = f"ffmpeg -version 跑不起来：{exc}"
        try:
            done = run("-encoders")
            info["mp3"] = done.returncode == 0 and "libmp3lame" in done.stdout
        except (OSError, subprocess.SubprocessError) as exc:
            info["detail"] = info["detail"] or f"列编码器失败：{exc}"

    _FFMPEG_CACHE = info
    return info


def ffmpeg_status(args, refresh: bool = False) -> dict:
    """在 check_ffmpeg 的基础上，结合当前设置给一句结论。"""
    info = dict(check_ffmpeg(refresh))
    needs = []
    if getattr(args, "format", "wav") in ("mp3", "both"):
        needs.append("mp3 转码")
    if getattr(args, "normalize", False):
        needs.append("响度归一")
    info["needs"] = needs

    if not needs:
        info["level"], info["summary"] = "ok", "当前设置用不到 ffmpeg"
    elif not info["ffmpeg"]:
        info["level"] = "bad"
        info["summary"] = f"需要 ffmpeg（{'、'.join(needs)}）但没找到，收尾只会留下 wav"
    elif "mp3 转码" in needs and not info["mp3"]:
        info["level"] = "bad"
        info["summary"] = "这个 ffmpeg 不带 libmp3lame，出不了 mp3，收尾只会留下 wav"
    else:
        info["level"] = "ok"
        info["summary"] = f"ffmpeg 就绪（{'、'.join(needs)}）"
    return info


def report_ffmpeg(args) -> bool:
    """打印自检报告，返回当前设置能不能正常收尾。"""
    info = ffmpeg_status(args)
    print("ffmpeg 自检")
    if info["ffmpeg"]:
        print(f"  ffmpeg      ✓ {info['ffmpeg']}")
        if info["version"]:
            print(f"              {info['version']}")
        print("  libmp3lame  " + ("✓ 能出 mp3" if info["mp3"] else "✗ 这个构建不带 mp3 编码器"))
    else:
        print("  ffmpeg      ✗ 不在 PATH 上")
    print("  ffprobe     " + (f"✓ {info['ffprobe']}" if info["ffprobe"]
                              else "✗ 不在 PATH 上（网页控制台读不出录音时长，不影响录音）"))
    if info["detail"]:
        print(f"  备注        {info['detail']}")

    print()
    print(("结论：" + info["summary"]) if info["level"] != "ok"
          else f"结论：{info['summary']}，没问题。")
    if not info["ffmpeg"]:
        print("装法：winget install Gyan.FFmpeg    装完重开终端让 PATH 生效。")
        print("或者先用 --format wav 录，反正 wav 不需要 ffmpeg。")
    return info["level"] == "ok"


def ensure_com() -> None:
    """给当前线程初始化 COM。

    PortAudio 的 WASAPI 后端依赖 COM，而 Pa_Initialize 只给创建它的那条线程办了
    这件事。在别的线程上开流会直接拿到 paUnanticipatedHostError（-9999）。
    调用它的线程必须活得比流长 —— 线程一退，这个套间里的 COM 对象就没了。
    """
    try:
        ctypes.WinDLL("ole32").CoInitializeEx(None, 0x2)   # COINIT_APARTMENTTHREADED
    except OSError:
        pass


class HotkeyListener(threading.Thread):
    """独立线程里跑 Windows 消息循环，接收 RegisterHotKey 的全局热键。

    走的是系统热键而不是键盘钩子，所以不需要管理员权限。
    """

    def __init__(self, bindings):
        super().__init__(daemon=True)
        self.bindings = bindings
        self.failed: list[str] = []
        self.ready = threading.Event()

    def run(self) -> None:
        ensure_com()          # 热键回调会在这条线程上开录音流
        handlers = {}
        for hk_id, ((mods, vk), (label, cb)) in enumerate(self.bindings.items(), start=1):
            if _user32.RegisterHotKey(None, hk_id, mods | MOD_NOREPEAT, vk):
                handlers[hk_id] = cb
            else:
                self.failed.append(label)   # 多半是被别的程序占用了
        self.ready.set()
        if not handlers:
            return
        msg = wt.MSG()
        while _user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            if msg.message == WM_HOTKEY:
                cb = handlers.get(msg.wParam)
                if cb is None:
                    continue
                try:
                    cb()
                except Exception as exc:        # 回调出错不能让消息循环死掉
                    print(f"\n[热键处理出错] {exc}")


# --------------------------------------------------------------- 设备

def pick_device(pa, spec):
    """spec 为 None 时返回当前默认输出设备的环回接口。"""
    if spec is None:
        try:
            return pa.get_default_wasapi_loopback()
        except Exception as exc:
            sys.exit(f"拿不到默认输出设备的环回接口: {exc}")
    want = spec.strip().lower()
    for dev in pa.get_loopback_device_info_generator():
        if want == str(dev["index"]) or want in dev["name"].lower():
            return dev
    sys.exit(f"没有匹配 {spec!r} 的环回设备，用 --list 看看有哪些")


def loopback_devices(pa) -> list[dict]:
    """列出所有 WASAPI 环回设备，标出哪个是当前默认输出。"""
    try:
        default_index = pa.get_default_wasapi_loopback()["index"]
    except Exception:
        default_index = None
    return [
        {
            "index": dev["index"],
            "name": dev["name"],
            "rate": int(dev["defaultSampleRate"]),
            "channels": int(dev["maxInputChannels"]),
            "is_default": dev["index"] == default_index,
        }
        for dev in pa.get_loopback_device_info_generator()
    ]


def list_devices(pa) -> None:
    print("可用的 WASAPI 环回设备：")
    for dev in loopback_devices(pa):
        mark = "  <== 当前默认输出" if dev["is_default"] else ""
        print(f"  [{dev['index']:>2}] {dev['name']}"
              f"   {dev['rate']}Hz / {dev['channels']}ch{mark}")


# --------------------------------------------------------------- 录音

class Recorder:
    """WASAPI 环回录音，可按静音自动切段。

    线程分工：
      - PortAudio 回调线程  只把数据塞进队列，不碰磁盘
      - 写线程              落盘、算电平、判静音、切段
      - 后处理线程          转 mp3 / 响度归一，不阻塞写线程
    """

    IDLE, RECORDING, PAUSED = "idle", "recording", "paused"

    def __init__(self, pa, args):
        self.pa = pa
        self.args = args
        self.state = self.IDLE
        self.lock = threading.RLock()
        self._closing = False
        self.on_log = None         # WebUI 挂上来收日志；控制台模式下为 None

        self.stream = None
        self.queue: queue.Queue = queue.Queue()
        self.writer: threading.Thread | None = None
        self.post_queue: queue.Queue = queue.Queue()
        self.post_worker: threading.Thread | None = None

        self.rate = 48000
        self.channels = 2
        self.bytes_per_frame = 4
        self.device_name = ""

        self.timeline_frames = 0   # 时间轴已覆盖的帧数（落盘的 + 丢弃的静音）
        self.peak = 0.0            # 当前电平
        self.session_peak = 0.0    # 整段最大电平，用来判断是不是录了个寂寞

        self.t_base = 0.0          # 之前几段"非暂停"时间的累计
        self.t_mark = None         # 当前这段的起点，暂停时为 None

        # 分段状态（只在写线程里读写）
        self.split = bool(args.split)
        self.silence_level = 10 ** (args.silence_db / 20.0)
        self.silence_frames_needed = max(1, int(args.silence_len * 48000))  # start() 里按真实采样率重算
        self.session_stamp = ""
        self.seg_index = 0
        self.seg_wav: wave.Wave_write | None = None
        self.seg_path: Path | None = None
        self.seg_frames = 0
        self.pending = bytearray()  # 未决静音：可能被切掉，也可能后面来了声音再补写
        self.pending_frames = 0
        self.silence_run = 0        # 连续静音帧数
        self.saved_count = 0

    def _log(self, text: str) -> None:
        """统一出口：控制台打一份（前面补 \\n 是为了不撞上 \\r 刷的状态行），
        同时抄送给 on_log（WebUI 用）。"""
        print("\n" + text)
        sink = self.on_log
        if sink is not None:
            try:
                sink(text)
            except Exception:
                pass

    def apply_settings(self, changes: dict) -> None:
        """运行中改参数。分段相关的派生值要跟着重算。"""
        for key, value in changes.items():
            setattr(self.args, key, value)
        self.split = bool(self.args.split)
        self.silence_level = 10 ** (self.args.silence_db / 20.0)
        self.silence_frames_needed = max(1, int(self.args.silence_len * self.rate))

    @property
    def elapsed(self) -> float:
        """已录制的时长（按墙上时钟算，不含暂停）。

        不能用已写入帧数换算：系统完全没声音时 WASAPI 环回一帧都不给，
        帧数会原地不动。时间轴必须由墙上时钟驱动，缺的部分补静音。
        """
        base = self.t_base
        return base + (time.monotonic() - self.t_mark) if self.t_mark else base

    # ----------------------------------------------------------- 采集

    def _on_audio(self, in_data, frame_count, time_info, status):
        if self.state == self.RECORDING:
            self.queue.put(in_data)
        return (None, pyaudio.paContinue)

    def _writer_loop(self) -> None:
        try:
            self._writer_loop_inner()
        except Exception as exc:            # 写线程死了等于静默丢数据，必须喊出来
            self._log(f"  ⚠ 写入线程异常终止: {exc}")

    def _writer_loop_inner(self) -> None:
        while True:
            try:
                chunk = self.queue.get(timeout=0.2)
            except queue.Empty:
                self._pad_silence()         # 没人放声音，继续走时间轴
                continue
            if chunk is None:
                break
            self._pad_silence()
            samples = array.array("h")
            samples.frombytes(chunk)
            level = (min(1.0, max(abs(min(samples)), abs(max(samples))) / 32768.0)
                     if samples else 0.0)
            self.peak = level
            self.session_peak = max(self.session_peak, level)
            self._emit(chunk, level)

    def _pad_silence(self, margin: float = 0.3) -> None:
        """设备静默期一帧都不给，这里按墙上时钟把缺口补成静音。

        留 margin 秒余量，保证永远不会补过头、跑到真实数据前面去。
        """
        if self.state == self.IDLE:
            return
        target = int(max(0.0, self.elapsed - margin) * self.rate)
        missing = target - self.timeline_frames
        if missing <= 0:
            return
        self.peak = 0.0
        block = 4096
        while missing > 0:
            n = min(block, missing)
            self._emit(b"\x00" * (n * self.bytes_per_frame), 0.0)
            missing -= n

    # ----------------------------------------------------------- 落盘 / 分段

    def _emit(self, chunk: bytes, level: float) -> None:
        """写线程唯一的落盘入口，顺便决定要不要切段。"""
        nframes = len(chunk) // self.bytes_per_frame
        self.timeline_frames += nframes

        if not self.split:
            if self.seg_wav is None:
                self._seg_open()
            self.seg_wav.writeframes(chunk)
            self.seg_frames += nframes
            return

        if level >= self.silence_level:
            if self.seg_wav is None:
                self._seg_open()            # 段间等到有声音才开新文件
            self._flush_pending()           # 短停顿补回去，保住段内时间轴
            self.seg_wav.writeframes(chunk)
            self.seg_frames += nframes
            self.silence_run = 0
            return

        # 静音
        self.silence_run += nframes
        if self.seg_wav is None:
            return                          # 段与段之间的空档，直接扔
        self.pending += chunk
        self.pending_frames += nframes
        if self.silence_run >= self.silence_frames_needed:
            self._seg_finish()

    def _flush_pending(self) -> None:
        if self.pending_frames:
            self.seg_wav.writeframes(bytes(self.pending))
            self.seg_frames += self.pending_frames
            self.pending.clear()
            self.pending_frames = 0

    def _seg_open(self) -> None:
        self.args.outdir.mkdir(parents=True, exist_ok=True)
        if self.split:
            self.seg_index += 1
            name = f"{self.args.prefix}{self.session_stamp}_{self.seg_index:02d}.wav"
        else:
            name = f"{self.args.prefix}{self.session_stamp}.wav"
        self.seg_path = self.args.outdir / name
        self.seg_wav = wave.open(str(self.seg_path), "wb")
        self.seg_wav.setnchannels(self.channels)
        self.seg_wav.setsampwidth(2)          # paInt16
        self.seg_wav.setframerate(self.rate)
        self.seg_frames = 0
        self.pending.clear()
        self.pending_frames = 0

    def _seg_finish(self) -> None:
        """收掉当前段：尾部只留 --keep-silence，太短的直接丢。"""
        if self.seg_wav is None:
            return
        keep = int(self.args.keep_silence * self.rate)
        if keep and self.pending_frames:
            n = min(keep, self.pending_frames)
            self.seg_wav.writeframes(bytes(self.pending[:n * self.bytes_per_frame]))
            self.seg_frames += n
        self.pending.clear()
        self.pending_frames = 0
        self.silence_run = 0

        self.seg_wav.close()
        path, length = self.seg_path, self.seg_frames / self.rate
        self.seg_wav, self.seg_path = None, None

        if self.split and length < self.args.min_segment:
            path.unlink(missing_ok=True)
            self.seg_index -= 1               # 编号还给下一段，别留空号
            self._log(f"  · 丢弃 {length:.1f}s 的碎片（短于 --min-segment "
                      f"{self.args.min_segment}s）")
            return

        self.saved_count += 1
        if self.split:
            self._log(f"  ▸ 第 {self.seg_index} 段  {fmt_dur(length)}  ->  {path.name}")
        self.post_queue.put(path)

    # ----------------------------------------------------------- 后处理

    def _post_loop(self) -> None:
        while True:
            path = self.post_queue.get()
            if path is None:
                break
            try:
                self._finalize(path)
            except Exception as exc:
                self._log(f"  ⚠ 后处理失败 {path.name}: {exc}")

    def _finalize(self, path: Path) -> None:
        want_mp3 = self.args.format in ("mp3", "both")
        if not want_mp3 and not self.args.normalize:
            return
        probe = check_ffmpeg()
        ffmpeg = probe["ffmpeg"]
        if not ffmpeg:
            self._log("  ⚠ PATH 里找不到 ffmpeg，后处理跳过，wav 已保留。")
            return
        if want_mp3 and not probe["mp3"]:
            self._log("  ⚠ 这个 ffmpeg 不带 libmp3lame，转不了 mp3，wav 已保留。")
            return

        # 环回抓到的是调过音量之后的信号，系统音量开得小录出来就轻，这里补一刀响度归一
        filters = ["loudnorm=I=-16:TP=-1.5:LRA=11"] if self.args.normalize else []

        if want_mp3:
            out = path.with_suffix(".mp3")
            codec = ["-c:a", "libmp3lame", "-b:a", self.args.bitrate]
        else:
            out = path.with_name(path.stem + ".norm.wav")
            codec = ["-c:a", "pcm_s16le"]

        cmd = [ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-i", str(path)]
        if filters:
            cmd += ["-af", ",".join(filters)]
        cmd += codec + [str(out)]
        if subprocess.run(cmd).returncode != 0:
            self._log(f"  ⚠ {path.name} 转码失败，wav 已保留。")
            return

        if want_mp3:
            self._log(f"  ✓ {out.name}")
            if self.args.format == "mp3":
                path.unlink(missing_ok=True)
        else:
            path.unlink(missing_ok=True)
            out.replace(path)                 # 归一后的替换原 wav
            self._log(f"  ✓ {path.name}")

    # ----------------------------------------------------------- 控制

    def _open_stream(self, index: int, rate: int, channels: int):
        """打开并真正跑起来一条环回流，失败重试一次。

        open() 和 start_stream() 都可能抛（WASAPI 在默认设备刚切换时会甩
        Unanticipated host error），两个必须都算在失败里：只要有一个漏在外面，
        就会出现"状态是录音中、流其实没跑"的假录音 —— 计时器在走、全程静音。
        """
        last_error = None
        for _ in range(2):
            stream = None
            try:
                stream = self.pa.open(
                    format=pyaudio.paInt16,
                    channels=channels,
                    rate=rate,
                    input=True,
                    input_device_index=index,
                    frames_per_buffer=self.args.blocksize,
                    stream_callback=self._on_audio,
                    start=False,
                )
                stream.start_stream()
                return stream
            except Exception as exc:
                last_error = exc
                if stream is not None:
                    try:
                        stream.close()
                    except Exception:
                        pass
                time.sleep(0.25)
        raise RuntimeError(f"打不开环回设备：{last_error}")

    def start(self) -> None:
        with self.lock:
            if self.state != self.IDLE:
                return
            # 每次开录都重新解析设备 —— 中途换了耳机/音箱也能自动跟上
            dev = pick_device(self.pa, self.args.device)
            rate = int(dev["defaultSampleRate"])
            channels = max(1, int(dev["maxInputChannels"]))

            # 先把流真正跑起来，再动任何状态：失败时这个对象必须原封不动，
            # 否则时钟已经起跑、线程已经拉起，界面上就成了"待机中还在计时"。
            # 流先跑起来这几毫秒的回调会被 _on_audio 丢掉（state 还是 IDLE），
            # 时间轴由补静音兜住，不影响长度。
            stream = self._open_stream(dev["index"], rate, channels)

            self.rate, self.channels = rate, channels
            self.bytes_per_frame = channels * 2
            self.device_name = dev["name"]
            self.silence_frames_needed = max(1, int(self.args.silence_len * rate))

            self.session_stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            self.timeline_frames = self.seg_frames = self.seg_index = 0
            self.saved_count = self.silence_run = self.pending_frames = 0
            self.pending.clear()
            self.peak = self.session_peak = 0.0

            self.queue = queue.Queue()
            self.post_queue = queue.Queue()
            self.writer = threading.Thread(target=self._writer_loop, daemon=True)
            self.post_worker = threading.Thread(target=self._post_loop, daemon=True)
            self.writer.start()
            self.post_worker.start()

            self.stream = stream
            self.t_base, self.t_mark = 0.0, time.monotonic()
            self.state = self.RECORDING

        self._log(f"● 开始录音  {self.device_name}  ({self.rate} Hz / {self.channels} ch)")
        if self.split:
            self._log(f"  自动分段：静音低于 {self.args.silence_db:g} dBFS 持续 "
                      f"{self.args.silence_len:g}s 就切段，"
                      f"短于 {self.args.min_segment:g}s 的丢弃，段尾留 "
                      f"{self.args.keep_silence:g}s")
        self._log(f"  输出目录：{self.args.outdir}")
        # 开录时就把话说清楚，别等录完半小时转码时才发现没有 ffmpeg
        status = ffmpeg_status(self.args)
        if status["level"] != "ok":
            self._log(f"  ⚠ {status['summary']}")

    def stop(self) -> None:
        with self.lock:
            if self.state == self.IDLE or self._closing:
                return
            self._closing = True
            if self.t_mark is not None:      # 冻结时钟
                self.t_base += time.monotonic() - self.t_mark
                self.t_mark = None
            stream = self.stream

        stream.stop_stream()
        stream.close()
        self.queue.put(None)                 # 通知写线程收尾
        if self.writer:
            self.writer.join(timeout=5)
        self._pad_silence(margin=0.0)        # 写线程已退出，这里独占文件，补齐尾部
        self._seg_finish()                   # 收掉最后一段
        total = self.elapsed

        with self.lock:
            self.state = self.IDLE
            self.stream = None
            self._closing = False

        self._log(f"■ 停止  总时长 {fmt_dur(total)}  共 {self.saved_count} 个文件")
        if self.session_peak < 0.001:
            self._log("  ⚠ 整段几乎全是静音。检查：网页真的在出声吗？"
                      "你在听的是不是标了「当前默认输出」的那个设备？")

        self.post_queue.put(None)            # 等后处理排完队
        if self.post_worker:
            self.post_worker.join(timeout=300)

    def toggle(self) -> None:
        self.stop() if self.state != self.IDLE else self.start()

    def toggle_pause(self) -> None:
        with self.lock:
            if self.state == self.RECORDING:
                self.state, tip = self.PAUSED, "‖ 暂停"
                if self.t_mark is not None:
                    self.t_base += time.monotonic() - self.t_mark
                    self.t_mark = None
            elif self.state == self.PAUSED:
                self.state, tip = self.RECORDING, "● 继续"
                self.t_mark = time.monotonic()
            else:
                return
        self._log(tip)

    def status_line(self) -> str:
        if self.state == self.IDLE:
            return "○ 待机   Ctrl+Alt+R 开始录音"
        tag = "●" if self.state == self.RECORDING else "‖"
        line = f"{tag} {fmt_dur(self.elapsed)}  {meter(self.peak)}"
        if self.split:
            if self.seg_wav is None:
                line += "   等待声音…"
            else:
                line += f"   #{self.seg_index} {fmt_dur(self.seg_frames / self.rate)}"
        return line


# --------------------------------------------------------------- 入口

def build_parser() -> argparse.ArgumentParser:
    here = Path(__file__).resolve().parent
    ap = argparse.ArgumentParser(
        description="Windows WASAPI 环回录音：抓当前播放的声音存成 mp3/wav，可按静音自动分段",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    ap.add_argument("--format", choices=["mp3", "wav", "both"], default="mp3", help="输出格式")
    ap.add_argument("--bitrate", default="192k", help="mp3 码率")
    ap.add_argument("--normalize", action="store_true",
                    help="收尾做 EBU R128 响度归一（系统音量小、录出来偏轻时用）")
    # 默认直接落进上层 TAN_audio_VDBBuilder 的 audio/（AUDIO_ROOT），供建库使用
    ap.add_argument("--outdir", type=Path, default=here.parents[1] / "audio", help="输出目录")
    ap.add_argument("--prefix", default="rec_", help="文件名前缀")
    ap.add_argument("--device", default=None,
                    help="环回设备索引或名字片段；不给就跟随当前默认输出设备")
    ap.add_argument("--blocksize", type=int, default=1024, help="每块帧数，越小延迟越低")
    ap.add_argument("--list", action="store_true", help="列出环回设备后退出")
    ap.add_argument("--check", action="store_true",
                    help="检查 ffmpeg / ffprobe / mp3 编码器后退出；缺东西时退出码为 1")
    ap.add_argument("--start", action="store_true", help="启动后立刻开录")
    ap.add_argument("--duration", type=float, default=0.0, help="录满 N 秒自动停止并退出（0=不限）")
    ap.add_argument("--no-hotkey", action="store_true", help="不注册全局热键")

    seg = ap.add_argument_group("静音自动分段")
    seg.add_argument("--split", action="store_true", help="开启：静音够久就切下一个文件")
    seg.add_argument("--silence-db", type=float, default=-45.0,
                     metavar="dBFS", help="低于这个电平算静音；底噪大就调高（如 -35）")
    seg.add_argument("--silence-len", type=float, default=3.0,
                     metavar="秒", help="连续静音多久触发切段")
    seg.add_argument("--min-segment", type=float, default=5.0,
                     metavar="秒", help="短于此长度的段直接丢弃；0 = 全都留着")
    seg.add_argument("--keep-silence", type=float, default=0.5,
                     metavar="秒", help="每段结尾保留多少静音，其余切掉")
    return ap


def main() -> None:
    setup_console()
    args = build_parser().parse_args()

    if args.check:                       # 不碰 PortAudio，纯查外部工具
        sys.exit(0 if report_ffmpeg(args) else 1)

    pa = pyaudio.PyAudio()
    try:
        if args.list:
            list_devices(pa)
            return

        rec = Recorder(pa, args)
        quit_event = threading.Event()

        if args.no_hotkey:
            print("已禁用全局热键，用 Ctrl+C 停止。")
        else:
            listener = HotkeyListener({
                (MOD_CONTROL | MOD_ALT, VK_R): ("Ctrl+Alt+R", rec.toggle),
                (MOD_CONTROL | MOD_ALT, VK_P): ("Ctrl+Alt+P", rec.toggle_pause),
                (MOD_CONTROL | MOD_ALT, VK_Q): ("Ctrl+Alt+Q", quit_event.set),
            })
            listener.start()
            listener.ready.wait(2.0)
            print("全局热键：  Ctrl+Alt+R 开始/停止    Ctrl+Alt+P 暂停/继续    Ctrl+Alt+Q 退出")
            if listener.failed:
                print(f"  ⚠ 注册失败（被别的程序占用了）: {', '.join(listener.failed)}")

        if args.start or args.duration:
            rec.start()

        try:
            while not quit_event.is_set():
                sys.stdout.write("\r" + rec.status_line().ljust(78))
                sys.stdout.flush()
                if args.duration and rec.state != rec.IDLE and rec.elapsed >= args.duration:
                    break
                time.sleep(0.1)
        except KeyboardInterrupt:
            pass

        rec.stop()
        print("再见。")
    finally:
        pa.terminate()


if __name__ == "__main__":
    main()
