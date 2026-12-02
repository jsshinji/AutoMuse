#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
webui.py —— loopback_rec 的网页控制台

    uv run webui.py                      起服务并打开浏览器（http://127.0.0.1:8765）
    uv run webui.py --port 9000
    uv run webui.py --split --no-browser 带上录音参数当默认值

默认只监听 127.0.0.1，不对外。全局热键照常生效，网页和热键控制的是同一个录音器。
"""
from __future__ import annotations

import argparse
import json
import queue
import re
import subprocess
import sys
import threading
import time
import wave
import webbrowser
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlparse

import loopback_rec as core

WEB_DIR = Path(__file__).resolve().parent / "web"
AUDIO_TYPES = {".mp3": "audio/mpeg", ".wav": "audio/wav"}

# 录音期间不让改的：改了会让当前这一段的状态自相矛盾
LOCKED_WHILE_RECORDING = {"device", "split", "prefix"}

# key -> (转换函数, 合法性校验)
SETTING_SPEC = {
    "format":       (str,   lambda v: v in ("mp3", "wav", "both")),
    "bitrate":      (str,   lambda v: re.fullmatch(r"\d{2,3}k", v) is not None),
    "normalize":    (bool,  None),
    "prefix":       (str,   lambda v: re.fullmatch(r"[A-Za-z0-9_.\-]{0,32}", v) is not None),
    "device":       (str,   None),          # 空串 = 跟随默认输出
    "split":        (bool,  None),
    "silence_db":   (float, lambda v: -90.0 <= v <= 0.0),
    "silence_len":  (float, lambda v: 0.2 <= v <= 300.0),
    "min_segment":  (float, lambda v: 0.0 <= v <= 3600.0),
    "keep_silence": (float, lambda v: 0.0 <= v <= 30.0),
    "duration":     (float, lambda v: 0.0 <= v <= 86400.0),
}


def to_db(level: float) -> float:
    import math
    return round(20 * math.log10(level), 1) if level > 1e-6 else -99.0


class App:
    """把 Recorder 包一层，供 HTTP 层调用。"""

    def __init__(self, args: argparse.Namespace):
        self.args = args
        self.pa = core.pyaudio.PyAudio()
        self.rec = core.Recorder(self.pa, args)
        self.logs: deque = deque(maxlen=300)
        self.log_seq = 0
        self.rec.on_log = self._collect_log
        self._dur_cache: dict = {}
        self._cmd_q: queue.Queue = queue.Queue()
        threading.Thread(target=self._control_loop, daemon=True).start()
        threading.Thread(target=self._auto_stop_loop, daemon=True).start()

    # ------------------------------------------------------------ 控制线程

    def _control_loop(self) -> None:
        """所有开关录音流的动作都排在这一条线程上做。

        PortAudio 的 WASAPI 后端要求调用线程初始化过 COM，而 HTTP 服务是每个连接
        一条线程、用完就退：在那上面开流轻则 -9999 Unanticipated host error，
        重则流跟着线程一起消失。这条线程从头活到尾，是唯一碰 PortAudio 的地方。
        """
        core.ensure_com()
        while True:
            fn, box = self._cmd_q.get()
            try:
                box["result"] = fn()
            except BaseException as exc:      # SystemExit 也要接住，否则这条线程就没了
                box["error"] = exc
            finally:
                box["done"].set()

    def _call(self, fn, wait: bool = True, timeout: float = 30.0):
        box: dict = {"done": threading.Event()}
        self._cmd_q.put((fn, box))
        if not wait:
            return None
        if not box["done"].wait(timeout):
            raise TimeoutError("录音控制线程没响应")
        if "error" in box:
            raise box["error"]
        return box.get("result")

    # ------------------------------------------------------------ 日志

    def _collect_log(self, text: str) -> None:
        self.log_seq += 1
        self.logs.append({
            "n": self.log_seq,
            "time": time.strftime("%H:%M:%S"),
            "text": text.strip(),
        })

    def note(self, text: str) -> None:
        """WebUI 自己产生的消息也走同一条日志。"""
        print("\n" + text)
        self._collect_log(text)

    # ------------------------------------------------------------ 定时停止

    def _auto_stop_loop(self) -> None:
        while True:
            time.sleep(0.2)
            limit = float(getattr(self.args, "duration", 0.0) or 0.0)
            if not limit or self.rec.state == self.rec.IDLE or self.rec.elapsed < limit:
                continue
            self.note(f"  ⏱ 到点自动停止（{limit:g}s）")
            try:
                self._call(self.rec.stop, timeout=300.0)   # 等它真停完再看下一轮
            except Exception as exc:
                self.note(f"  ⚠ 自动停止失败: {exc}")

    # ------------------------------------------------------------ 状态

    def settings(self) -> dict:
        a = self.args
        return {
            "format": a.format,
            "bitrate": a.bitrate,
            "normalize": bool(a.normalize),
            "prefix": a.prefix,
            "device": a.device or "",
            "split": bool(a.split),
            "silence_db": a.silence_db,
            "silence_len": a.silence_len,
            "min_segment": a.min_segment,
            "keep_silence": a.keep_silence,
            "duration": a.duration,
        }

    def state(self, since: int = 0) -> dict:
        r = self.rec
        return {
            "state": r.state,
            "elapsed": round(r.elapsed, 1),
            "peak_db": to_db(r.peak),
            "session_peak_db": to_db(r.session_peak),
            "device": r.device_name,
            "rate": r.rate,
            "channels": r.channels,
            "seg_index": r.seg_index,
            "seg_open": r.seg_wav is not None,
            "seg_len": round(r.seg_frames / r.rate, 1) if r.rate else 0.0,
            "saved": r.saved_count,
            "post_pending": r.post_queue.qsize(),
            "outdir": str(self.args.outdir),
            "settings": self.settings(),
            "locked": sorted(LOCKED_WHILE_RECORDING) if r.state != r.IDLE else [],
            "logs": [item for item in self.logs if item["n"] > since],
            "log_seq": self.log_seq,
        }

    def ffmpeg(self, refresh: bool = False) -> dict:
        info = core.ffmpeg_status(self.args, refresh=refresh)
        return {
            "found": bool(info["ffmpeg"]),
            "path": info["ffmpeg"] or "",
            "ffprobe": info["ffprobe"] or "",
            "version": info["version"],
            "mp3": info["mp3"],
            "level": info["level"],
            "summary": info["summary"],
            "detail": info["detail"],
        }

    def devices(self) -> list[dict]:
        try:
            return core.loopback_devices(self.pa)
        except Exception as exc:
            self.note(f"  ⚠ 枚举设备失败: {exc}")
            return []

    # ------------------------------------------------------------ 文件

    def _duration(self, path: Path, size: int, mtime: float) -> float | None:
        key = (str(path), size, int(mtime))
        if key in self._dur_cache:
            return self._dur_cache[key]
        seconds = None
        try:
            ffprobe = core.check_ffmpeg()["ffprobe"]
            if path.suffix.lower() == ".wav":
                with wave.open(str(path), "rb") as w:
                    rate = w.getframerate()
                    seconds = w.getnframes() / rate if rate else None
            elif ffprobe:
                done = subprocess.run(
                    [ffprobe, "-v", "error", "-show_entries", "format=duration",
                     "-of", "csv=p=0", str(path)],
                    capture_output=True, text=True,
                )
                if done.returncode == 0 and done.stdout.strip():
                    seconds = float(done.stdout.strip())
        except Exception:
            seconds = None
        if seconds is not None:
            seconds = round(seconds, 1)
        self._dur_cache[key] = seconds
        return seconds

    def files(self) -> list[dict]:
        outdir: Path = self.args.outdir
        if not outdir.exists():
            return []
        active = self.rec.seg_path
        rows = []
        for path in outdir.iterdir():
            if not path.is_file() or path.suffix.lower() not in AUDIO_TYPES:
                continue
            try:
                stat = path.stat()
            except OSError:
                continue
            is_active = active is not None and path == active
            rows.append({
                "name": path.name,
                "size": stat.st_size,
                "mtime": stat.st_mtime,
                "active": is_active,
                # 正在写的那个文件头里的长度还是假的，用录音器的实时帧数
                "duration": (round(self.rec.seg_frames / self.rec.rate, 1)
                             if is_active and self.rec.rate
                             else self._duration(path, stat.st_size, stat.st_mtime)),
            })
        rows.sort(key=lambda r: r["mtime"], reverse=True)
        return rows[:200]

    def resolve_audio(self, name: str) -> Path | None:
        """把 URL 里的文件名安全地映射回输出目录内的真实文件。"""
        if not name or "/" in name or "\\" in name or name in (".", ".."):
            return None
        outdir = self.args.outdir.resolve()
        path = (outdir / name).resolve()
        if path.parent != outdir or not path.is_file():
            return None
        if path.suffix.lower() not in AUDIO_TYPES:
            return None
        return path

    # ------------------------------------------------------------ 控制

    def apply_settings(self, raw: dict) -> dict:
        recording = self.rec.state != self.rec.IDLE
        changes, rejected = {}, []
        for key, value in raw.items():
            if key not in SETTING_SPEC:
                continue
            if recording and key in LOCKED_WHILE_RECORDING:
                rejected.append(f"{key}（录音中不能改）")
                continue
            cast, check = SETTING_SPEC[key]
            try:
                value = bool(value) if cast is bool else cast(value)
            except (TypeError, ValueError):
                rejected.append(f"{key}（格式不对）")
                continue
            if check and not check(value):
                rejected.append(f"{key}（超出范围）")
                continue
            if key == "device":
                value = value.strip() or None
            changes[key] = value
        if changes:
            self.rec.apply_settings(changes)
        if rejected:
            self.note("  ⚠ 这些设置没生效：" + "、".join(rejected))
        return {"ok": not rejected, "rejected": rejected, "settings": self.settings()}

    def start(self) -> dict:
        if self.rec.state != self.rec.IDLE:
            return {"ok": False, "error": "已经在录了"}
        try:
            self._call(self.rec.start)
        except SystemExit as exc:              # pick_device 找不到设备时会 sys.exit
            msg = str(exc) or "打不开录音设备"
            self.note(f"  ⚠ {msg}")
            return {"ok": False, "error": msg}
        except BaseException as exc:
            self.note(f"  ⚠ 开始录音失败: {exc}")
            return {"ok": False, "error": str(exc)}
        return {"ok": True}

    def stop(self) -> dict:
        if self.rec.state == self.rec.IDLE:
            return {"ok": False, "error": "没有在录"}
        self._call(self.rec.stop, wait=False)   # 转码可能要一会儿，不占着 HTTP 连接
        return {"ok": True}

    def pause(self) -> dict:
        if self.rec.state == self.rec.IDLE:
            return {"ok": False, "error": "没有在录"}
        self._call(self.rec.toggle_pause)
        return {"ok": True, "state": self.rec.state}

    def toggle(self) -> None:
        """热键用：热键线程也不该直接碰流，一样走控制线程。"""
        self.stop() if self.rec.state != self.rec.IDLE else self.start()

    def delete(self, name: str) -> dict:
        path = self.resolve_audio(name)
        if path is None:
            return {"ok": False, "error": "文件不存在"}
        if self.rec.seg_path is not None and path == self.rec.seg_path:
            return {"ok": False, "error": "这个文件正在录，不能删"}
        try:
            path.unlink()
        except OSError as exc:
            return {"ok": False, "error": str(exc)}
        self.note(f"  × 删除 {name}")
        return {"ok": True}

    def reveal(self) -> dict:
        outdir: Path = self.args.outdir
        outdir.mkdir(parents=True, exist_ok=True)
        try:
            subprocess.Popen(["explorer", str(outdir)])   # explorer 返回码不可信，不检查
        except OSError as exc:
            return {"ok": False, "error": str(exc)}
        return {"ok": True}

    def shutdown(self) -> None:
        try:
            self._call(self.rec.stop, timeout=300.0)
        except Exception:
            pass
        self.pa.terminate()


class Handler(BaseHTTPRequestHandler):
    app: App = None
    protocol_version = "HTTP/1.1"
    server_version = "loopback-rec-webui"

    def log_message(self, fmt, *a):          # 别把访问日志刷满控制台
        pass

    # ------------------------------------------------------------ 工具

    def _json(self, payload, code: int = 200) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _body(self) -> dict:
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0:
            return {}
        try:
            return json.loads(self.rfile.read(length).decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            return {}

    def _send_page(self) -> None:
        page = WEB_DIR / "index.html"
        if not page.is_file():
            self._json({"error": f"缺少 {page}"}, 500)
            return
        body = page.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _send_audio(self, path: Path) -> None:
        """带 Range 支持，否则浏览器里拖不了进度条。"""
        size = path.stat().st_size
        ctype = AUDIO_TYPES[path.suffix.lower()]
        start, end = 0, size - 1
        rng = self.headers.get("Range", "")
        partial = False
        match = re.fullmatch(r"bytes=(\d*)-(\d*)", rng.strip()) if rng else None
        if match and size:
            lo, hi = match.group(1), match.group(2)
            if lo:
                start = min(int(lo), size - 1)
                end = min(int(hi), size - 1) if hi else size - 1
            elif hi:                                   # bytes=-N 取末尾 N 字节
                start = max(0, size - int(hi))
            if start > end:
                self.send_response(416)
                self.send_header("Content-Range", f"bytes */{size}")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            partial = True

        length = end - start + 1
        self.send_response(206 if partial else 200)
        self.send_header("Content-Type", ctype)
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(length))
        if partial:
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.end_headers()
        with path.open("rb") as fh:
            fh.seek(start)
            remaining = length
            while remaining > 0:
                chunk = fh.read(min(65536, remaining))
                if not chunk:
                    break
                self.wfile.write(chunk)
                remaining -= len(chunk)

    # ------------------------------------------------------------ 路由

    def do_GET(self) -> None:
        url = urlparse(self.path)
        route = url.path
        app = self.app
        try:
            if route in ("/", "/index.html"):
                self._send_page()
            elif route == "/api/state":
                since = 0
                if url.query.startswith("since="):
                    try:
                        since = int(url.query[6:])
                    except ValueError:
                        since = 0
                self._json(app.state(since))
            elif route == "/api/files":
                self._json({"files": app.files()})
            elif route == "/api/devices":
                self._json({"devices": app.devices()})
            elif route == "/api/ffmpeg":
                self._json(app.ffmpeg(refresh="refresh=1" in url.query))
            elif route.startswith("/files/"):
                path = app.resolve_audio(unquote(route[len("/files/"):]))
                if path is None:
                    self._json({"error": "找不到这个文件"}, 404)
                else:
                    self._send_audio(path)
            else:
                self._json({"error": "没有这个接口"}, 404)
        except (BrokenPipeError, ConnectionResetError):
            pass                                     # 浏览器中途断开，正常

    def do_POST(self) -> None:
        route = urlparse(self.path).path
        app = self.app
        # 不管这个接口用不用，请求体都得先读干净：留在 socket 里的字节会被
        # 当成下一个 keep-alive 请求的开头，变成 501 Unsupported method ('{}GET')
        body = self._body()
        try:
            if route == "/api/start":
                self._json(app.start())
            elif route == "/api/stop":
                self._json(app.stop())
            elif route == "/api/pause":
                self._json(app.pause())
            elif route == "/api/settings":
                self._json(app.apply_settings(body))
            elif route == "/api/delete":
                self._json(app.delete(str(body.get("name", ""))))
            elif route == "/api/reveal":
                self._json(app.reveal())
            else:
                self._json({"error": "没有这个接口"}, 404)
        except (BrokenPipeError, ConnectionResetError):
            pass


def build_parser() -> argparse.ArgumentParser:
    ap = core.build_parser()
    ap.description = "loopback_rec 的网页控制台：浏览器里控制环回录音"
    group = ap.add_argument_group("WebUI")
    group.add_argument("--port", type=int, default=8765, help="监听端口")
    group.add_argument("--host", default="127.0.0.1", help="监听地址，默认只开本机")
    group.add_argument("--no-browser", action="store_true", help="不自动打开浏览器")
    return ap


def main() -> None:
    core.setup_console()
    args = build_parser().parse_args()

    if args.check:                       # 不碰 PortAudio，纯查外部工具
        sys.exit(0 if core.report_ffmpeg(args) else 1)

    app = App(args)
    if args.list:
        core.list_devices(app.pa)
        app.shutdown()
        return

    Handler.app = app
    httpd = ThreadingHTTPServer((args.host, args.port), Handler)
    httpd.daemon_threads = True
    url = f"http://{args.host}:{args.port}/"

    listener = None
    if not args.no_hotkey:
        listener = core.HotkeyListener({
            (core.MOD_CONTROL | core.MOD_ALT, core.VK_R): ("Ctrl+Alt+R", app.toggle),
            (core.MOD_CONTROL | core.MOD_ALT, core.VK_P): ("Ctrl+Alt+P", app.pause),
        })
        listener.start()
        listener.ready.wait(2.0)

    print(f"WebUI 已启动： {url}")
    print(f"输出目录：     {args.outdir}")
    if listener is not None:
        print("全局热键：     Ctrl+Alt+R 开始/停止    Ctrl+Alt+P 暂停/继续")
        if listener.failed:
            print(f"  ⚠ 热键注册失败（被占用）: {', '.join(listener.failed)}")
    if args.host not in ("127.0.0.1", "localhost", "::1"):
        print(f"  ⚠ 正在监听 {args.host}，同网段的机器都能控制录音和下载录音文件")
    print("Ctrl+C 退出。")

    if args.start:
        app.start()
    if not args.no_browser:
        threading.Timer(0.4, lambda: webbrowser.open(url)).start()

    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\n正在退出…")
    finally:
        httpd.shutdown()
        app.shutdown()


if __name__ == "__main__":
    main()
