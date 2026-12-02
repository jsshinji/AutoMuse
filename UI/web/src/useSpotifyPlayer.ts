// The Spotify Web Playback SDK in the cockpit's browser (02-architecture §2).
// The SDK makes this browser a Spotify device. Commands (play a track, next)
// go through the BFF to mimamori's /playback/execute against that device; this
// hook only connects it, reports what it plays, and pauses/resumes in place.
// Behaviour follows mimamori's player test page, which this replaces.

import { useCallback, useEffect, useRef, useState } from "react";

import { ApiError, getPlayerToken, reportPlayback, type PlaybackReport } from "./api";

const SDK_URL = "https://sdk.scdn.co/spotify-player.js";
const PLAYING_REPORT_MS = 5_000;
// Keeps the BFF's "player connected" light on while nothing plays.
const HEARTBEAT_MS = 30_000;

interface SdkTrack {
  uri: string;
  name: string;
  artists: { name: string }[];
  album?: { images?: { url: string }[] };
}

interface SdkState {
  paused: boolean;
  position: number;
  duration: number;
  track_window: { current_track: SdkTrack | null };
}

interface SdkPlayer {
  connect(): Promise<boolean>;
  disconnect(): void;
  addListener(event: string, cb: (arg: never) => void): void;
  getCurrentState(): Promise<SdkState | null>;
  pause(): Promise<void>;
  resume(): Promise<void>;
  activateElement?(): Promise<void>;
}

declare global {
  interface Window {
    Spotify?: { Player: new (options: Record<string, unknown>) => SdkPlayer };
    onSpotifyWebPlaybackSDKReady?: () => void;
  }
}

export type PlayerStatus = "off" | "connecting" | "ready" | "needs_login" | "error";

let sdkLoading: Promise<void> | null = null;

function loadSdk(): Promise<void> {
  if (window.Spotify) return Promise.resolve();
  sdkLoading ??= new Promise<void>((resolve, reject) => {
    window.onSpotifyWebPlaybackSDKReady = () => resolve();
    const script = document.createElement("script");
    script.src = SDK_URL;
    script.async = true;
    script.onerror = () => {
      sdkLoading = null;
      reject(new Error("Spotify SDK を読み込めません（ネットワークを確認してください）"));
    };
    document.head.appendChild(script);
  });
  return sdkLoading;
}

function toReport(deviceId: string | null, state: SdkState | null): PlaybackReport {
  const track = state?.track_window.current_track;
  if (!state || !track) return { device_id: deviceId, ready: deviceId !== null };
  return {
    device_id: deviceId,
    ready: deviceId !== null,
    track_id: track.uri,
    title: track.name,
    artist: track.artists.map((a) => a.name).join(", "),
    image_url: track.album?.images?.[0]?.url ?? null,
    is_playing: !state.paused,
    position_ms: Math.round(state.position),
    duration_ms: Math.round(state.duration),
  };
}

export interface SpotifyPlayer {
  status: PlayerStatus;
  message: string | null;
  /** Must run inside a click: browsers only let audio start from a gesture. */
  enable(): Promise<void>;
  /** Pause or resume the loaded track in place (keeps the position). */
  toggle(): Promise<boolean>;
  position(): Promise<{ positionMs: number; isPlaying: boolean } | null>;
}

export function useSpotifyPlayer(active: boolean): SpotifyPlayer {
  const [status, setStatus] = useState<PlayerStatus>("off");
  const [message, setMessage] = useState<string | null>(null);
  const player = useRef<SdkPlayer | null>(null);
  const deviceId = useRef<string | null>(null);
  const token = useRef<{ value: string; expiresAt: number } | null>(null);
  // Someone enabled the player in this page: reconnect by ourselves after a
  // replay (the attract loop comes and goes without anyone at the screen).
  const wanted = useRef(false);

  const send = useCallback((report: PlaybackReport) => {
    reportPlayback(report).catch(() => {
      // The BFF may be restarting; the next report or heartbeat catches up.
    });
  }, []);

  const fetchToken = useCallback(async (): Promise<string> => {
    const cached = token.current;
    if (cached && cached.expiresAt > Date.now() + 30_000) return cached.value;
    const fresh = await getPlayerToken();
    token.current = {
      value: fresh.access_token,
      expiresAt: Date.now() + (fresh.expires_in ?? 900) * 1000,
    };
    return fresh.access_token;
  }, []);

  const disconnect = useCallback(() => {
    if (player.current) {
      player.current.disconnect();
      player.current = null;
    }
    if (deviceId.current) send({ device_id: null, ready: false });
    deviceId.current = null;
    setStatus("off");
  }, [send]);

  const enable = useCallback(async () => {
    wanted.current = true;
    if (player.current && deviceId.current) {
      await player.current.activateElement?.();
      return;
    }
    setStatus("connecting");
    setMessage(null);
    try {
      await fetchToken();
      await loadSdk();
    } catch (error) {
      if (error instanceof ApiError && (error.status === 404 || error.status === 409)) {
        setStatus("needs_login");
        setMessage(
          error.status === 409
            ? "Spotify の再生権限が足りません。オペレーター画面から再ログインしてください"
            : "Spotify にログインしていません。オペレーター画面からログインしてください",
        );
      } else {
        setStatus("error");
        setMessage((error as Error).message);
      }
      return;
    }
    const sdk = new window.Spotify!.Player({
      name: "TAN 車載画面",
      volume: 0.6,
      getOAuthToken: (cb: (t: string) => void) => {
        fetchToken().then(cb, () => setStatus("needs_login"));
      },
    });
    sdk.addListener("ready", ({ device_id }: { device_id: string }) => {
      deviceId.current = device_id;
      setStatus("ready");
      setMessage(null);
      send({ device_id, ready: true });
    });
    sdk.addListener("not_ready", () => {
      deviceId.current = null;
      setStatus("connecting");
      send({ device_id: null, ready: false });
    });
    sdk.addListener("player_state_changed", (state: SdkState | null) => {
      send(toReport(deviceId.current, state));
    });
    for (const kind of ["initialization_error", "authentication_error", "account_error"]) {
      sdk.addListener(kind, ({ message: text }: { message: string }) => {
        setStatus(kind === "authentication_error" ? "needs_login" : "error");
        setMessage(kind === "account_error" ? "Spotify Premium のアカウントが必要です" : text);
      });
    }
    sdk.addListener("playback_error", ({ message: text }: { message: string }) => setMessage(text));
    player.current = sdk;
    await sdk.activateElement?.();
    if (!(await sdk.connect())) {
      setStatus("error");
      setMessage("Spotify プレーヤーに接続できません");
    }
  }, [fetchToken, send]);

  // Progress while playing, and a slow heartbeat otherwise.
  useEffect(() => {
    if (status !== "ready") return;
    let last = 0;
    const timer = window.setInterval(async () => {
      const state = (await player.current?.getCurrentState()) ?? null;
      const playing = state ? !state.paused : false;
      const now = Date.now();
      if (playing || now - last >= HEARTBEAT_MS) {
        last = now;
        send(toReport(deviceId.current, state));
      }
    }, PLAYING_REPORT_MS);
    return () => window.clearInterval(timer);
  }, [status, send]);

  // Replay does not touch the real player: let go of the device, and take it
  // back when live returns if it had been enabled here before.
  useEffect(() => {
    if (!active) disconnect();
    else if (wanted.current && !player.current) void enable();
  }, [active, disconnect, enable]);

  useEffect(() => () => disconnect(), [disconnect]);

  const toggle = useCallback(async () => {
    const sdk = player.current;
    const state = (await sdk?.getCurrentState()) ?? null;
    if (!sdk || !state?.track_window.current_track) return false;
    await sdk.activateElement?.();
    if (state.paused) await sdk.resume();
    else await sdk.pause();
    return true;
  }, []);

  const position = useCallback(async () => {
    const state = (await player.current?.getCurrentState()) ?? null;
    if (!state) return null;
    return { positionMs: Math.round(state.position), isPlaying: !state.paused };
  }, []);

  return { status, message, enable, toggle, position };
}
