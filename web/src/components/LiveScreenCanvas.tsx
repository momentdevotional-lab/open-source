import { memo, useEffect, useRef, useState } from "react";
import { Activity, Monitor, Wifi, WifiOff } from "lucide-react";

interface Ripple {
  x: number;
  y: number;
  button: string;
  timestamp: number;
}

interface CursorTelemetry {
  x: number;
  y: number;
  screen_width: number;
  screen_height: number;
  app_name: string;
  window_title: string;
  action_step: string;
  ripples: Ripple[];
}

interface StreamEvent {
  type: "frame" | "telemetry";
  seq: number;
  ts?: number;
  fps_target?: number;
  quality?: number;
  width?: number;
  height?: number;
  image?: string;
  headless?: boolean;
  cursor: CursorTelemetry;
}

/**
 * Zero-lag HTML5 canvas viewer for the Linux desktop agent.
 * Connects over WebSocket (`/api/screen/ws`) with automatic Server-Sent Events (`/api/screen/stream`)
 * fallback. Renders real-time cursor coordinates, click ripples, active window title, and action step.
 */
export const LiveScreenCanvas = memo(function LiveScreenCanvas({
  className = "",
}: {
  className?: string;
}) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const imgRef = useRef<HTMLImageElement | null>(null);
  const [transport, setTransport] = useState<"ws" | "sse" | "offline">("offline");
  const [fps, setFps] = useState(0);
  const [telemetry, setTelemetry] = useState<CursorTelemetry>({
    x: 0,
    y: 0,
    screen_width: 1280,
    screen_height: 720,
    app_name: "",
    window_title: "Waiting for Linux display…",
    action_step: "Idle",
    ripples: [],
  });
  const [headless, setHeadless] = useState(false);

  useEffect(() => {
    let closed = false;
    let frameCount = 0;
    let fpsTimer = window.setInterval(() => {
      setFps(frameCount);
      frameCount = 0;
    }, 1000);

    const drawFrame = (ev: StreamEvent) => {
      frameCount += 1;
      setHeadless(Boolean(ev.headless));
      setTelemetry(ev.cursor);

      const canvas = canvasRef.current;
      if (!canvas) return;
      const ctx = canvas.getContext("2d");
      if (!ctx) return;

      const drawOverlay = (w: number, h: number) => {
        const sw = Math.max(1, ev.cursor.screen_width || w);
        const sh = Math.max(1, ev.cursor.screen_height || h);
        const cx = (ev.cursor.x / sw) * w;
        const cy = (ev.cursor.y / sh) * h;

        // Click ripples
        const now = Date.now() / 1000;
        for (const r of ev.cursor.ripples || []) {
          const age = Math.max(0, now - r.timestamp);
          if (age > 1.2) continue;
          const rx = (r.x / sw) * w;
          const ry = (r.y / sh) * h;
          const radius = 8 + age * 36;
          const alpha = Math.max(0, 1 - age / 1.2);
          ctx.beginPath();
          ctx.arc(rx, ry, radius, 0, Math.PI * 2);
          ctx.strokeStyle = `rgba(59, 130, 246, ${alpha.toFixed(2)})`;
          ctx.lineWidth = 2.5;
          ctx.stroke();
        }

        // Electric cobalt cursor reticle
        ctx.beginPath();
        ctx.arc(cx, cy, 7, 0, Math.PI * 2);
        ctx.fillStyle = "rgba(37, 99, 235, 0.25)";
        ctx.fill();
        ctx.lineWidth = 2;
        ctx.strokeStyle = "#3B82F6";
        ctx.stroke();
        ctx.beginPath();
        ctx.arc(cx, cy, 2.5, 0, Math.PI * 2);
        ctx.fillStyle = "#FFFFFF";
        ctx.fill();
      };

      if (ev.image) {
        const img = imgRef.current ?? new Image();
        imgRef.current = img;
        img.onload = () => {
          if (closed) return;
          canvas.width = img.naturalWidth || 1280;
          canvas.height = img.naturalHeight || 720;
          ctx.drawImage(img, 0, 0, canvas.width, canvas.height);
          drawOverlay(canvas.width, canvas.height);
        };
        img.src = `data:image/jpeg;base64,${ev.image}`;
      } else if (imgRef.current?.complete && imgRef.current.naturalWidth > 0) {
        ctx.drawImage(imgRef.current, 0, 0, canvas.width, canvas.height);
        drawOverlay(canvas.width, canvas.height);
      } else {
        // Headless fallback canvas with live cursor telemetry
        canvas.width = 960;
        canvas.height = 540;
        ctx.fillStyle = "#0B1120";
        ctx.fillRect(0, 0, canvas.width, canvas.height);
        ctx.strokeStyle = "rgba(37, 99, 235, 0.14)";
        ctx.lineWidth = 1;
        for (let gx = 0; gx < canvas.width; gx += 48) {
          ctx.beginPath();
          ctx.moveTo(gx, 0);
          ctx.lineTo(gx, canvas.height);
          ctx.stroke();
        }
        for (let gy = 0; gy < canvas.height; gy += 48) {
          ctx.beginPath();
          ctx.moveTo(0, gy);
          ctx.lineTo(canvas.width, gy);
          ctx.stroke();
        }
        drawOverlay(canvas.width, canvas.height);
      }
    };

    const startSSE = () => {
      if (closed) return;
      const es = new EventSource("/api/screen/stream");
      es.onopen = () => setTransport("sse");
      es.onmessage = (msg) => {
        try {
          drawFrame(JSON.parse(msg.data) as StreamEvent);
        } catch {
          // ignore malformed event
        }
      };
      es.onerror = () => {
        setTransport("offline");
        es.close();
      };
      return () => es.close();
    };

    const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
    const wsUrl = `${proto}//${window.location.host}/api/screen/ws`;
    let cleanupSse: (() => void) | undefined;
    let ws: WebSocket | null = null;
    try {
      ws = new WebSocket(wsUrl);
      ws.onopen = () => setTransport("ws");
      ws.onmessage = (msg) => {
        try {
          drawFrame(JSON.parse(msg.data) as StreamEvent);
        } catch {
          // ignore malformed frame
        }
      };
      ws.onerror = () => {
        ws?.close();
        if (!closed) cleanupSse = startSSE();
      };
      ws.onclose = () => {
        if (!closed && !cleanupSse) setTransport("offline");
      };
    } catch {
      cleanupSse = startSSE();
    }

    return () => {
      closed = true;
      window.clearInterval(fpsTimer);
      ws?.close();
      cleanupSse?.();
    };
  }, []);

  return (
    <div
      className={`overflow-hidden rounded-2xl border border-border bg-[#0B1120] text-slate-100 shadow-lg ${className}`}
    >
      <div className="flex items-center justify-between border-b border-slate-800 bg-[#111827] px-3.5 py-2 text-xs">
        <div className="flex min-w-0 items-center gap-2">
          <Monitor size={14} className="shrink-0 text-[#3B82F6]" />
          <span className="truncate font-medium text-slate-200">
            {telemetry.window_title || telemetry.app_name || "Linux Agent Live View"}
          </span>
        </div>
        <div className="flex shrink-0 items-center gap-2.5 text-[11px] text-slate-400">
          <span className="inline-flex items-center gap-1 rounded-full bg-blue-600/20 px-2 py-0.5 font-medium text-blue-300">
            <Activity size={11} /> {fps} FPS
          </span>
          <span className="inline-flex items-center gap-1">
            {transport === "offline" ? (
              <WifiOff size={12} className="text-slate-500" />
            ) : (
              <Wifi size={12} className="text-[#3B82F6]" />
            )}
            {transport.toUpperCase()}
          </span>
        </div>
      </div>

      <div className="relative aspect-video w-full bg-[#0B1120]">
        <canvas ref={canvasRef} className="h-full w-full object-contain" />
        <div className="pointer-events-none absolute bottom-2 left-2 right-2 flex items-center justify-between gap-2 text-[11px]">
          <span className="truncate rounded-lg bg-slate-900/85 px-2.5 py-1 text-slate-200 backdrop-blur">
            Step: <span className="font-medium text-blue-400">{telemetry.action_step}</span>
          </span>
          <span className="rounded-lg bg-slate-900/85 px-2.5 py-1 font-mono text-slate-300 backdrop-blur">
            ({Math.round(telemetry.x)}, {Math.round(telemetry.y)})
            {headless ? " · headless" : ""}
          </span>
        </div>
      </div>
    </div>
  );
});
