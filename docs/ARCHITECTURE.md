# Architecture Overview

## Design Goals

- **Modularity** — vision, AI, input, UI, and configuration are fully
  decoupled, communicating through plain data classes and Qt signals so any
  layer can be tested or replaced independently.
- **Low latency** — the processing pipeline runs on a dedicated background
  thread; the Qt UI thread only ever receives finished telemetry objects,
  so rendering never blocks capture/inference and vice versa.
- **Fail-safe input** — `InputController.release_all()` guarantees no key
  is ever left "stuck" down, even on crashes, pause, or camera loss.
- **Extensibility** — new gestures, actions, games, or input backends can
  be added by extending a single class without touching unrelated modules.

## High-Level Data Flow

```
 Webcam ──▶ CameraManager ──▶ HandTracker (MediaPipe) ──▶ TrackingResult
                                                              │
                              ┌───────────────────────────────┼───────────────────────────────┐
                              ▼                                                                ▼
                    SteeringCalculator                                              GestureRecognizer
                    (angle from L/R wrists)                                         (per-hand static gesture)
                              │                                                                │
                              └───────────────────────────────┬───────────────────────────────┘
                                                                ▼
                                                          KeyMapper
                                                  (action -> key, gesture -> action)
                                                                │
                                                                ▼
                                                       InputController
                                                (BrowserController / DesktopController)
                                                                │
                                                                ▼
                                                        Racing Game receives
                                                         simulated key events

  Every processed frame is packaged into a FrameTelemetry object and
  emitted via a Qt signal to update the Dashboard UI.
```

## Module Responsibilities

### `src/core`
- `constants.py` — enums, landmark indices, color palette, file paths.
- `app.py` — `GestureRacingEngine`: owns the background thread, wires
  vision → AI → input each frame, and emits telemetry/errors/state to the UI.

### `src/vision`
- `camera_manager.py` — webcam discovery, opening, resolution control, and
  safe frame reads with disconnect detection.
- `hand_tracker.py` — wraps MediaPipe Hands; produces `TrackingResult`
  (per-hand landmark arrays + confidence) and tolerates brief hand loss via
  a short grace period rather than immediately treating it as "no hands".

### `src/ai`
- `steering_calculator.py` — computes a wheel angle from the vector
  between left/right wrists, then applies smoothing (EMA filter), a
  configurable dead zone, an optional non-linear assist curve, and
  clamping to a max lock angle.
- `gesture_recognizer.py` — rule-based, geometry-driven static gesture
  classifier with temporal debouncing (majority vote over N frames) to
  prevent single-frame misclassifications from flickering.

### `src/controllers` & `src/input`
- `input_controller.py` — abstract base class reconciling a "desired key
  set" against "currently held keys" each frame (press new, release
  removed), guaranteeing keys are never double-pressed or left stuck.
- `browser_controller.py` — PyAutoGUI-backed, includes a best-effort
  active-window focus check.
- `desktop_controller.py` — PyDirectInput-backed for native Windows games;
  no-ops safely on non-Windows platforms.
- `key_mapper.py` — resolves configured `DrivingAction → key` and
  `GestureType → DrivingAction` mappings; fully data-driven from config.

### `src/configuration`
- `config_manager.py` — thread-safe JSON config load/save with dot-path
  get/set (`"steering.sensitivity"`) and deep-merge for overrides.
- `profile_manager.py` — discovers, applies, saves, and deletes named
  profiles stored under `config/profiles/`.

### `src/calibration`
- `calibration_wizard.py` — UI-agnostic calibration logic for all seven
  stages: camera test, lighting analysis (mean-brightness scoring), hand
  detection rate, distance/hand-span sampling, sensitivity range sampling
  (auto-computes a recommended sensitivity + dead zone), and gesture
  sampling.

### `src/ui`
- `main_window.py` — top-level window; switches between the calibration
  wizard and the main tabbed interface; wires engine signals to widgets.
- `dashboard.py` — live video + telemetry cards (FPS, steering, speed %,
  gesture, active keys, confidence, calibration status, mode, state).
- `settings_panel.py` — camera, steering, profiles, gesture mapping table,
  and general settings (theme, language, audio, debug mode).
- `calibration_ui.py` — QTimer-driven wizard screens that call into
  `CalibrationWizard` at ~30 fps without blocking the Qt event loop.
- `styles.py` — shared QSS stylesheet implementing the dark futuristic
  theme.

### `src/utilities`
- `logger.py` — rotating file handler + console handler, single
  application-wide configuration entry point.
- `fps_counter.py` — rolling FPS measurement and a frame-rate limiter used
  to cap the processing loop and minimize CPU usage.
- `smoothing.py` — EMA / moving-average filters, dead-zone, and clamp
  helpers shared by the steering calculator and calibration wizard.

## Threading Model

- **Main (Qt) thread** — UI rendering, user interaction, signal handling.
- **Engine thread** (`GestureRacingEngine._run_loop`) — camera capture,
  hand tracking inference, steering/gesture computation, and input
  simulation. Communicates with the UI thread exclusively through Qt
  signals (`frame_ready`, `error_occurred`, `state_changed`), which Qt
  marshals safely across threads.

This separation keeps the UI responsive even under camera or inference
slowdowns, and ensures input simulation timing is not affected by UI
repaint cost.

## Error Handling Strategy

| Failure                     | Handling |
|------------------------------|----------|
| Camera disconnected           | `CameraManager.read_frame()` returns `None`; engine counts consecutive failures and raises a user-facing error after a short grace period. |
| No hands detected              | Steering holds its last smoothed value instead of snapping to zero; gestures simply report `NONE`. |
| Low lighting                    | Flagged during calibration via mean-brightness scoring; does not block runtime, only calibration quality. |
| Unsupported resolution           | `CameraManager.set_resolution` requests the resolution but does not assume success; actual resolution is always re-queried. |
| Permission denied                 | Surfaces as a `CameraError` with an actionable message shown in a dialog. |
| Game window inactive                | `BrowserController.is_browser_focused()` performs a best-effort check; input still sends safely if focus can't be determined. |

## Extending the Project

- **Add a gesture**: extend `GestureType`, add a classification rule in
  `GestureRecognizer._classify_raw`, and add a default mapping in
  `default_config.json`.
- **Add a game profile**: drop a new JSON file into `config/profiles/`.
- **Add an input backend**: subclass `InputController` and implement
  `_press` / `_release`.
