"""
Live Traffic Dashboard - ITMS
A Tkinter-based simulation of a smart traffic monitoring system.
Simulates 4 lanes with:
  - Traffic light indicators
  - Vehicle detection overlays (bounding boxes + labels)
  - Density, Ambulance, and Timer status bars
  - Animated traffic light cycling
"""

import tkinter as tk
from tkinter import ttk
import random
import math
import time
import threading
import os
from pathlib import Path
from Logics.traffic_light_logic import IntersectionSignalController

try:
    import cv2
except Exception:
    cv2 = None

try:
    from ultralytics import YOLO
except Exception:
    YOLO = None

try:
    from PIL import Image, ImageTk
except Exception:
    Image = None
    ImageTk = None

# ─── Color Palette ────────────────────────────────────────────────────────────
BG_COLOR        = "#1a1a2e"
PANEL_BG        = "#16213e"
PANEL_BORDER    = "#0f3460"
STATUS_BAR_BG   = "#0d0d1a"
TITLE_COLOR     = "#e0e0e0"
STATUS_TXT      = "#c8c8c8"
DENSITY_HIGHLIGHT = "#e94560"
ROAD_COLOR      = "#2c2c3e"
LANE_LINE       = "#4a4a6a"
SKY_COLOR       = "#1e3a5f"

TL_RED    = "#ff3333"
TL_YELLOW = "#cc8800"
TL_GREEN  = "#00cc44"
TL_OFF_R  = "#440000"
TL_OFF_Y  = "#332200"
TL_OFF_G  = "#003311"

VEHICLE_COLORS = {
    "Car":        "#ff6b35",
    "Motorcycle": "#a855f7",
    "Bus":        "#22d3ee",
    "Truck":      "#f59e0b",
    "Ambulance":  "#ff0000",
}

# ─── Lane Configuration ───────────────────────────────────────────────────────
LANE_CONFIG = [
    {"id": 1, "name": "Lane 1", "density": 0, "has_ambulance": True, "timer": 17,  "pos": (0, 0)},
    {"id": 4, "name": "Lane 4", "density": 0, "has_ambulance": False, "timer": None,"pos": (1, 0)},
    {"id": 2, "name": "Lane 2", "density": 0, "has_ambulance": False, "timer": None,"pos": (0, 1)},
    {"id": 3, "name": "Lane 3", "density": 0,  "has_ambulance": False, "timer": None,"pos": (1, 1)},
]

VEHICLE_TYPES = ["Car", "Motorcycle", "Bus", "Truck"]

REPO_ROOT = Path(__file__).resolve().parent
MODEL_DIR = REPO_ROOT / "Models" / "Vehicle-Detection-and-Tracking-System-using-YOLO-main"


class VehicleDetectionEngine:
    """Runs YOLO in a background thread and exposes lane-wise snapshots."""

    def __init__(self, lane_order, source=0, conf_thres=0.35):
        self.lane_order = list(lane_order)
        self.source = source
        self.conf_thres = conf_thres
        self._lock = threading.Lock()
        self._running = False
        self._paused = False
        self._thread = None
        self._model = None
        self._status = "Initializing detector..."
        self._snapshot = {
            "lane_counts": {lane_id: 0 for lane_id in self.lane_order},
            "lane_dets": {lane_id: [] for lane_id in self.lane_order},
            "lane_ambulance": {lane_id: False for lane_id in self.lane_order},
            "lane_frames": {lane_id: None for lane_id in self.lane_order},
        }
        self._class_names = {}
        self._vehicle_class_ids = set()
        self._ambulance_class_ids = set()

    def start(self):
        if self._thread and self._thread.is_alive():
            return
        self._running = True
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self):
        self._running = False
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=1.5)

    def status(self):
        with self._lock:
            return self._status

    def set_paused(self, paused):
        with self._lock:
            self._paused = bool(paused)

    def lane_data(self, lane_id):
        with self._lock:
            frame = self._snapshot["lane_frames"].get(lane_id)
            return {
                "count": self._snapshot["lane_counts"].get(lane_id, 0),
                "detections": list(self._snapshot["lane_dets"].get(lane_id, [])),
                "ambulance": self._snapshot["lane_ambulance"].get(lane_id, False),
                "frame": frame.copy() if frame is not None else None,
            }

    def _set_status(self, text):
        with self._lock:
            self._status = text

    def _load_model(self):
        if YOLO is None:
            raise RuntimeError("ultralytics not installed")

        weights_candidates = [
            MODEL_DIR / "yolov8s.pt",
            MODEL_DIR / "best.pt",
            MODEL_DIR / "weights" / "best.pt",
        ]
        weight_path = next((p for p in weights_candidates if p.exists()), None)

        # Fall back to generic model if no local trained weights are present.
        self._model = YOLO(str(weight_path) if weight_path else "yolov8n.pt")

        names = getattr(self._model, "names", {}) or {}
        self._class_names = {int(k): str(v).lower() for k, v in names.items()}

        vehicle_labels = {"car", "motorbike", "motorcycle", "bus", "truck"}
        ambulance_labels = {"ambulance", "emergency vehicle"}
        for cid, cname in self._class_names.items():
            if cname in vehicle_labels:
                self._vehicle_class_ids.add(cid)
            if cname in ambulance_labels:
                self._ambulance_class_ids.add(cid)

        if not self._vehicle_class_ids:
            raise RuntimeError("Vehicle classes not found in model labels")

    def _run(self):
        if cv2 is None:
            self._set_status("OpenCV not installed")
            return

        try:
            self._load_model()
        except Exception as exc:
            self._set_status(f"Detector init failed: {exc}")
            return

        cap = cv2.VideoCapture(self.source)
        if not cap.isOpened():
            self._set_status("Could not open camera/video source")
            return

        self._set_status("Detector online")
        frame_skip = 2
        frame_idx = 0

        try:
            while self._running:
                with self._lock:
                    paused = self._paused
                if paused:
                    time.sleep(0.05)
                    continue

                ok, frame = cap.read()
                if not ok:
                    # Loop file-based sources so dashboard keeps updating.
                    if isinstance(self.source, str) and Path(self.source).exists():
                        cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                        continue
                    self._set_status("Video stream ended/unavailable")
                    break

                frame_idx += 1
                if frame_idx % frame_skip != 0:
                    continue

                h, w = frame.shape[:2]
                results = self._model(frame, verbose=False)[0]

                lane_counts = {lane_id: 0 for lane_id in self.lane_order}
                lane_dets = {lane_id: [] for lane_id in self.lane_order}
                lane_ambulance = {lane_id: False for lane_id in self.lane_order}
                frame_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                lane_frames = {lane_id: frame_rgb for lane_id in self.lane_order}

                lane_w = max(1, w / max(1, len(self.lane_order)))

                if results.boxes is not None:
                    xyxy = results.boxes.xyxy
                    cls = results.boxes.cls
                    conf = results.boxes.conf

                    for box, cls_id_t, conf_t in zip(xyxy, cls, conf):
                        cid = int(cls_id_t.item())
                        conf_v = float(conf_t.item())
                        if conf_v < self.conf_thres:
                            continue
                        if cid not in self._vehicle_class_ids and cid not in self._ambulance_class_ids:
                            continue

                        x1, y1, x2, y2 = [int(v) for v in box.tolist()]
                        cx = (x1 + x2) / 2.0
                        lane_idx = min(len(self.lane_order) - 1, max(0, int(cx // lane_w)))
                        lane_id = self.lane_order[lane_idx]

                        slice_x0 = int(lane_idx * lane_w)
                        local_x1 = max(0, x1 - slice_x0)
                        local_x2 = max(local_x1 + 1, x2 - slice_x0)
                        bbox_w = max(1, int(lane_w))
                        bbox_h = max(1, h)

                        lane_counts[lane_id] += 1
                        lane_dets[lane_id].append({
                            "label": self._class_names.get(cid, "vehicle").title(),
                            "conf": conf_v,
                            "bbox": (local_x1, y1, local_x2, y2),
                            "frame_w": bbox_w,
                            "frame_h": bbox_h,
                        })
                        if cid in self._ambulance_class_ids:
                            lane_ambulance[lane_id] = True

                with self._lock:
                    self._snapshot = {
                        "lane_counts": lane_counts,
                        "lane_dets": lane_dets,
                        "lane_ambulance": lane_ambulance,
                        "lane_frames": lane_frames,
                    }
                    self._status = "Detector online"
        finally:
            cap.release()


# ─── Utility ──────────────────────────────────────────────────────────────────
def random_conf():
    return round(random.uniform(0.28, 0.95), 2)


def draw_rounded_rect(canvas, x1, y1, x2, y2, r=10, **kwargs):
    """Draw a rounded rectangle on a canvas."""
    pts = [
        x1+r, y1,   x2-r, y1,
        x2,   y1,   x2,   y1+r,
        x2,   y2-r, x2,   y2,
        x2-r, y2,   x1+r, y2,
        x1,   y2,   x1,   y2-r,
        x1,   y1+r, x1,   y1,
        x1+r, y1,
    ]
    return canvas.create_polygon(pts, smooth=True, **kwargs)


# ─── Vehicle (simulated moving object) ────────────────────────────────────────
class SimVehicle:
    def __init__(self, canvas_w, canvas_h, lane_id):
        self.vtype = random.choice(VEHICLE_TYPES)
        self.conf  = random_conf()
        self.w     = random.randint(55, 90)
        self.h     = random.randint(35, 60)
        self.x     = random.randint(10, canvas_w - self.w - 10)
        self.y     = random.randint(10, canvas_h - self.h - 10)
        # slow drift
        self.dx    = random.uniform(-0.4, 0.4)
        self.dy    = random.uniform(-0.3, 0.3)
        self.canvas_w = canvas_w
        self.canvas_h = canvas_h

    def move(self):
        self.x += self.dx
        self.y += self.dy
        if self.x < 5 or self.x > self.canvas_w - self.w - 5:
            self.dx *= -1
        if self.y < 5 or self.y > self.canvas_h - self.h - 5:
            self.dy *= -1
        # Occasionally update confidence
        if random.random() < 0.02:
            self.conf = random_conf()


# ─── Traffic Light Widget ──────────────────────────────────────────────────────
class TrafficLight(tk.Canvas):
    STATES = ["red", "yellow", "green"]

    def __init__(self, parent, **kwargs):
        super().__init__(parent, width=48, height=140,
                         bg=PANEL_BG, highlightthickness=0, **kwargs)
        self._state = "red"
        self._draw_housing()
        self._lights = {}
        self._draw_lights()

    def _draw_housing(self):
        draw_rounded_rect(self, 4, 4, 44, 136, r=8,
                          fill="#111122", outline=PANEL_BORDER, width=2)

    def _draw_lights(self):
        positions = {"red": 26, "yellow": 70, "green": 114}
        for name, cy in positions.items():
            # glow ring (always drawn)
            self._lights[f"{name}_glow"] = self.create_oval(
                10, cy-18, 38, cy+18, fill="", outline="", width=0)
            self._lights[name] = self.create_oval(
                13, cy-15, 35, cy+15, fill=TL_OFF_R if name == "red"
                else TL_OFF_Y if name == "yellow" else TL_OFF_G,
                outline="#000000", width=1)
        self._update_display()

    def _update_display(self):
        cfg = {
            "red":    (TL_RED,    TL_OFF_Y, TL_OFF_G),
            "yellow": (TL_OFF_R,  TL_YELLOW, TL_OFF_G),
            "green":  (TL_OFF_R,  TL_OFF_Y,  TL_GREEN),
        }
        colors = cfg[self._state]
        # Use solid (no-alpha) glow colors compatible with macOS Tkinter
        glows  = {
            "red":    ("#882222", "",        ""),
            "yellow": ("",        "#886600", ""),
            "green":  ("",        "",        "#006622"),
        }
        for i, name in enumerate(["red", "yellow", "green"]):
            self.itemconfig(self._lights[name], fill=colors[i])
            gc = glows[self._state][i]
            if gc:
                self.itemconfig(self._lights[f"{name}_glow"],
                                fill=gc, outline=gc)
            else:
                self.itemconfig(self._lights[f"{name}_glow"],
                                fill="", outline="")

    def set_state(self, state):
        if state in self.STATES:
            self._state = state
            self._update_display()

    def get_state(self):
        return self._state


# ─── Lane Panel ───────────────────────────────────────────────────────────────
class LanePanel(tk.Frame):
    CANVAS_W = 380
    CANVAS_H = 240

    def __init__(self, parent, lane_cfg, detector_engine=None, **kwargs):
        super().__init__(parent, bg=PANEL_BG,
                         highlightbackground=PANEL_BORDER,
                         highlightthickness=2, **kwargs)
        self.cfg      = lane_cfg
        self.detector = detector_engine
        self.lane_id  = lane_cfg["id"]
        self.density  = lane_cfg["density"]
        self.amb      = lane_cfg["has_ambulance"]
        self.timer    = lane_cfg["timer"]
        self._is_green = False
        self._vehicles: list[SimVehicle] = []
        self._detected_overlays = []
        self._latest_frame_rgb = None
        self._frame_photo = None

        self._build_ui()
        self.tl.set_state("red")
        self._timer_var.set("--")
        if self.detector:
            self.detector.set_paused(True)
        self._spawn_vehicles()

    # ── Layout ────────────────────────────────────────────────────────────────
    def _build_ui(self):
        top = tk.Frame(self, bg=PANEL_BG)
        top.pack(fill=tk.BOTH, expand=True)

        # Traffic light on the left
        self.tl = TrafficLight(top)
        self.tl.pack(side=tk.LEFT, padx=(6, 4), pady=6)

        # Camera canvas
        self.canvas = tk.Canvas(top, width=self.CANVAS_W, height=self.CANVAS_H,
                                bg=ROAD_COLOR, highlightthickness=0)
        self.canvas.pack(side=tk.LEFT, padx=(0, 6), pady=6)
        self._draw_road_bg()
        self._video_frame_id = self.canvas.create_image(
            self.CANVAS_W // 2, self.CANVAS_H // 2, anchor="center"
        )

        # Status bar
        status = tk.Frame(self, bg=STATUS_BAR_BG)
        status.pack(fill=tk.X, side=tk.BOTTOM)

        # Lane label overlay (drawn on canvas later)
        self._lane_label_id = None

        # Status bar content
        self._density_var = tk.StringVar(value=str(self.density))
        self._amb_var     = tk.StringVar(value="Yes" if self.amb else "No")
        self._timer_var   = tk.StringVar(
            value=str(self.timer) if self.timer else "--")

        tk.Label(status, text=" Density: ", bg=STATUS_BAR_BG,
                 fg=STATUS_TXT, font=("Consolas", 10)).pack(side=tk.LEFT)
        self._dens_lbl = tk.Label(status, textvariable=self._density_var,
                                  bg=DENSITY_HIGHLIGHT, fg="white",
                                  font=("Consolas", 10, "bold"), padx=4)
        self._dens_lbl.pack(side=tk.LEFT)

        tk.Label(status, text="  |  Ambulance: ", bg=STATUS_BAR_BG,
                 fg=STATUS_TXT, font=("Consolas", 10)).pack(side=tk.LEFT)
        self._amb_lbl = tk.Label(status, textvariable=self._amb_var,
                                 bg=STATUS_BAR_BG, fg=STATUS_TXT,
                                 font=("Consolas", 10, "bold"))
        self._amb_lbl.pack(side=tk.LEFT)

        tk.Label(status, text="  |  Time: ", bg=STATUS_BAR_BG,
                 fg=STATUS_TXT, font=("Consolas", 10)).pack(side=tk.LEFT)
        tk.Label(status, textvariable=self._timer_var,
                 bg=STATUS_BAR_BG, fg=STATUS_TXT,
                 font=("Consolas", 10, "bold")).pack(side=tk.LEFT)

        # Lane name top-right label
        self._draw_lane_label()

        # Recording dot
        self._rec_id = self.canvas.create_oval(8, 8, 18, 18,
                                               fill="#ff3333", outline="")
        self._rec_visible = True

    # ── Road background ───────────────────────────────────────────────────────
    def _draw_road_bg(self):
        c = self.canvas
        W, H = self.CANVAS_W, self.CANVAS_H
        # sky gradient approximation
        c.create_rectangle(0, 0, W, H//3, fill=SKY_COLOR, outline="")
        # road
        c.create_rectangle(0, H//3, W, H, fill=ROAD_COLOR, outline="")
        # lane dividers
        for x in range(60, W, 80):
            for y in range(H//3, H, 30):
                c.create_rectangle(x, y, x+4, y+20,
                                   fill=LANE_LINE, outline="")

    def _draw_lane_label(self):
        self.canvas.create_rectangle(
            self.CANVAS_W-90, 4, self.CANVAS_W-4, 26,
            fill="#000000aa" if False else "#000000", outline="")
        self.canvas.create_text(
            self.CANVAS_W-47, 15,
            text=self.cfg["name"], fill="white",
            font=("Consolas", 11, "bold"))

    # ── Vehicles ──────────────────────────────────────────────────────────────
    def _spawn_vehicles(self):
        count = max(2, min(self.density // 3, 8))
        self._vehicles = [SimVehicle(self.CANVAS_W, self.CANVAS_H,
                                     self.cfg["id"])
                          for _ in range(count)]

    # ── Animate ───────────────────────────────────────────────────────────────
    def tick(self, frame: int, signal_data=None):
        """Called every ~100 ms by the main loop."""
        self._apply_signal_data(signal_data)
        self._pull_detector_data(frame)
        self._render_video_frame()
        self._animate_vehicles()
        self._blink_rec(frame)
        self._update_density_sim(frame)

    def _apply_signal_data(self, signal_data):
        if not signal_data:
            return
        state = signal_data.get("state", "red")
        timer = signal_data.get("timer", "--")
        self._is_green = state == "green"
        self.tl.set_state(state)
        self._timer_var.set(str(timer))
        if self.detector:
            self.detector.set_paused(not self._is_green)

    def _pull_detector_data(self, frame):
        if not self.detector:
            return
        if not self._is_green:
            return
        if frame % 2 != 0:
            return
        data = self.detector.lane_data(self.cfg["id"])
        count = int(data.get("count", 0))
        self._detected_overlays = data.get("detections", [])
        self._latest_frame_rgb = data.get("frame")

        # Translate raw detection count to the dashboard density scale.
        self.density = max(1, min(50, count * 4 if count > 0 else 1))
        self._density_var.set(str(self.density))

        self.amb = bool(data.get("ambulance", False))
        self._amb_var.set("Yes" if self.amb else "No")
        self._amb_lbl.configure(fg="#ff6666" if self.amb else STATUS_TXT)

    def _render_video_frame(self):
        if self._latest_frame_rgb is None or Image is None or ImageTk is None:
            return

        resampling = getattr(Image, "Resampling", Image)
        frame_img = Image.fromarray(self._latest_frame_rgb).resize(
            (self.CANVAS_W, self.CANVAS_H), resampling.BILINEAR
        )
        self._frame_photo = ImageTk.PhotoImage(frame_img)
        self.canvas.itemconfig(self._video_frame_id, image=self._frame_photo)

    def _animate_vehicles(self):
        c = self.canvas
        # Clear old detection overlays (keep background items)
        c.delete("vehicle")
        if self._detected_overlays:
            for det in self._detected_overlays:
                frame_w = max(1, det.get("frame_w", self.CANVAS_W))
                frame_h = max(1, det.get("frame_h", self.CANVAS_H))
                x1, y1, x2, y2 = det.get("bbox", (10, 10, 80, 50))
                sx = self.CANVAS_W / frame_w
                sy = self.CANVAS_H / frame_h
                cx1 = int(x1 * sx)
                cy1 = int(y1 * sy)
                cx2 = int(x2 * sx)
                cy2 = int(y2 * sy)
                label_name = det.get("label", "Vehicle")
                conf = float(det.get("conf", 0.0))
                color = VEHICLE_COLORS.get(label_name, "#ff6b35")

                c.create_rectangle(cx1, cy1, cx2, cy2,
                                   outline=color, width=2, tags="vehicle")
                c.create_text((cx1 + cx2) // 2, max(8, cy1 - 8),
                              text=f"{label_name} {conf:.2f}",
                              fill=color, font=("Consolas", 8, "bold"),
                              tags="vehicle")
            return

        for v in self._vehicles:
            v.move()
            x, y, w, h = int(v.x), int(v.y), v.w, v.h
            color = VEHICLE_COLORS.get(v.vtype, "#ff6b35")
            # bounding box
            c.create_rectangle(x, y, x+w, y+h,
                               outline=color, width=2, tags="vehicle")
            # label
            label = f"{v.vtype} {v.conf:.2f}"
            c.create_text(x + w//2, y - 8, text=label,
                          fill=color, font=("Consolas", 8, "bold"),
                          tags="vehicle")

    def _blink_rec(self, frame):
        if frame % 5 == 0:
            self._rec_visible = not self._rec_visible
            color = "#ff3333" if self._rec_visible else ROAD_COLOR
            self.canvas.itemconfig(self._rec_id, fill=color)

    def _update_density_sim(self, frame):
        if self.detector:
            return
        # Drift density slightly every 20 ticks
        if frame % 20 == 0:
            delta = random.randint(-2, 2)
            self.density = max(1, min(50, self.density + delta))
            self._density_var.set(str(self.density))
            # Re-spawn vehicles proportional to density change
            if frame % 60 == 0:
                self._spawn_vehicles()


# ─── Main Application ──────────────────────────────────────────────────────────
class TrafficDashboard(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Traffic Dashboard - ITMS")
        self.configure(bg=BG_COLOR)
        self.resizable(False, False)

        self._frame = 0
        self._panels: list[LanePanel] = []
        self.detectors: dict[int, VehicleDetectionEngine] = {}
        self.signal_controller = IntersectionSignalController(
            lane_ids=[cfg["id"] for cfg in LANE_CONFIG],
            green_ticks=30,
            yellow_ticks=8,
        )
        lane_sources = self._resolve_lane_detector_sources()
        for cfg in LANE_CONFIG:
            lane_id = cfg["id"]
            self.detectors[lane_id] = VehicleDetectionEngine(
                lane_order=[lane_id],
                source=lane_sources.get(lane_id, 0),
                conf_thres=0.35,
            )

        self._build_ui()
        for detector in self.detectors.values():
            detector.start()
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self._start_loop()

    def _build_ui(self):
        # Title
        title_bar = tk.Frame(self, bg=BG_COLOR)
        title_bar.pack(fill=tk.X, pady=(14, 4))
        tk.Label(title_bar, text="Live Traffic Dashboard",
                 bg=BG_COLOR, fg=TITLE_COLOR,
                 font=("Georgia", 22, "bold")).pack()

        # Sub-title
        tk.Label(self, text="Intelligent Traffic Monitoring System  |  ITMS v2.0",
                 bg=BG_COLOR, fg="#606080",
                 font=("Consolas", 9)).pack(pady=(0, 8))

        # Grid of 4 lane panels
        grid = tk.Frame(self, bg=BG_COLOR)
        grid.pack(padx=16, pady=(0, 16))

        layout = [
            (LANE_CONFIG[0], 0, 0),   # Lane 1
            (LANE_CONFIG[1], 0, 1),   # Lane 4
            (LANE_CONFIG[2], 1, 0),   # Lane 2
            (LANE_CONFIG[3], 1, 1),   # Lane 3
        ]

        for cfg, row, col in layout:
            lane_detector = self.detectors.get(cfg["id"])
            panel = LanePanel(grid, cfg, detector_engine=lane_detector)
            panel.grid(row=row, column=col, padx=6, pady=6, sticky="nsew")
            self._panels.append(panel)

        # Footer
        footer = tk.Frame(self, bg=BG_COLOR)
        footer.pack(fill=tk.X, side=tk.BOTTOM, pady=6)
        self._clock_var = tk.StringVar()
        tk.Label(footer, textvariable=self._clock_var,
                 bg=BG_COLOR, fg="#404060",
                 font=("Consolas", 9)).pack(side=tk.RIGHT, padx=16)
        tk.Label(footer, text="● LIVE  ", bg=BG_COLOR, fg="#ff3333",
                 font=("Consolas", 9, "bold")).pack(side=tk.RIGHT)
        self._detector_status_var = tk.StringVar(value="Detector: starting...")
        tk.Label(footer, textvariable=self._detector_status_var,
               bg=BG_COLOR, fg="#6a6a82",
               font=("Consolas", 9)).pack(side=tk.LEFT, padx=16)

    def _start_loop(self):
        self._tick()

    def _tick(self):
        self._frame += 1
        self.signal_controller.tick()
        lane_states = self.signal_controller.lane_states()
        for panel in self._panels:
            panel.tick(self._frame, lane_states.get(panel.lane_id))
        total = len(self.detectors)
        online = sum(1 for d in self.detectors.values() if d.status() == "Detector online")
        issues = [d.status() for d in self.detectors.values() if d.status() != "Detector online"]
        if issues:
            self._detector_status_var.set(f"Detectors: {online}/{total} online | {issues[0]}")
        else:
            self._detector_status_var.set(f"Detectors: {online}/{total} online")
        # Update clock
        self._clock_var.set(time.strftime("%Y-%m-%d  %H:%M:%S"))
        self.after(100, self._tick)

    def _on_close(self):
        for detector in self.detectors.values():
            detector.stop()
        self.destroy()

    def _resolve_lane_detector_sources(self):
        """Use videos from Data/VideoData per lane, with env override fallback."""
        env_src = os.getenv("ITMS_VIDEO_SOURCE", "").strip()
        if env_src:
            src = int(env_src) if env_src.isdigit() else env_src
            return {cfg["id"]: src for cfg in LANE_CONFIG}

        video_dir = REPO_ROOT / "Data" / "VideoData"
        source_map = {
            1: video_dir / "topLeftVehicles.mp4",
            4: video_dir / "topRightVehicles.mp4",
            2: video_dir / "bottomLeftVehicles.mp4",
            3: video_dir / "bottomRightVehicles.mp4",
        }

        resolved = {}
        for lane_id, path in source_map.items():
            resolved[lane_id] = str(path) if path.exists() else 0
        return resolved


# ─── Entry Point ──────────────────────────────────────────────────────────────
if __name__ == "__main__":
    app = TrafficDashboard()
    app.mainloop()