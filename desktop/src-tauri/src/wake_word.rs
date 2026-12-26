use serde::Serialize;
use std::io::{BufRead, BufReader};
use std::process::{Child, Command, Stdio};
use std::sync::{Arc, Mutex};
use tauri::{AppHandle, Emitter, Manager};

#[cfg(target_os = "windows")]
use std::os::windows::process::CommandExt;

#[cfg(target_os = "windows")]
const CREATE_NO_WINDOW: u32 = 0x08000000;

const WAKE_WORD_PY_SCRIPT: &str = r#"
import os, sys, time
from pathlib import Path

try:
    import numpy as np
    import sherpa_onnx
    import sounddevice as sd
except Exception as e:
    print(f"STATUS:missing_deps:{e}", flush=True)
    sys.exit(0)

model_candidates = [
    Path(r"D:\Projects\Android-Studio\Simmu-Android\app\src\main\assets\sherpa-onnx-kws-zipformer-gigaspeech-3.3M-2024-01-01"),
    Path.home() / ".gemini" / "antigravity" / "scratch" / "Simmu-PC" / "kws_model",
]
kw_candidates = [
    Path.home() / ".gemini" / "antigravity" / "scratch" / "Simmu-PC" / "simmu_pc_keywords.txt",
    Path(r"D:\Projects\Android-Studio\Simmu-Android\app\src\main\assets\simmu_keywords.txt"),
]

model_dir = next((p for p in model_candidates if p.exists()), None)
kw_file = next((p for p in kw_candidates if p.exists()), None)

if not model_dir or not kw_file:
    print(f"STATUS:model_not_found:model={model_dir},kw={kw_file}", flush=True)
    sys.exit(0)

try:
    spotter = sherpa_onnx.KeywordSpotter(
        tokens=str(model_dir / "tokens.txt"),
        encoder=str(model_dir / "encoder-epoch-12-avg-2-chunk-16-left-64.int8.onnx"),
        decoder=str(model_dir / "decoder-epoch-12-avg-2-chunk-16-left-64.int8.onnx"),
        joiner=str(model_dir / "joiner-epoch-12-avg-2-chunk-16-left-64.int8.onnx"),
        num_threads=2,
        max_active_paths=8,
        keywords_file=str(kw_file),
        keywords_score=3.2,
        keywords_threshold=0.05,
        num_trailing_blanks=1,
        provider="cpu",
    )
except Exception as e:
    print(f"STATUS:init_error:{e}", flush=True)
    sys.exit(0)

SAMPLE_RATE = 16000
stream = spotter.create_stream()
last_wake = 0.0
print("STATUS:listening", flush=True)

def audio_cb(indata, frames, time_info, status):
    global last_wake
    mono = indata[:, 0].astype(np.float32, copy=False)
    boosted = np.clip(mono * 3.5, -1.0, 1.0)
    stream.accept_waveform(SAMPLE_RATE, boosted)
    while spotter.is_ready(stream):
        spotter.decode_stream(stream)
        res = spotter.get_result(stream)
        if res:
            spotter.reset_stream(stream)
            now = time.time()
            if now - last_wake > 3.0:
                last_wake = now
                print(f"WAKE:{res}", flush=True)

while True:
    try:
        with sd.InputStream(
            channels=1,
            samplerate=SAMPLE_RATE,
            blocksize=int(SAMPLE_RATE * 0.1),
            dtype="float32",
            callback=audio_cb,
        ):
            while True:
                time.sleep(0.25)
    except Exception as e:
        print(f"STATUS:mic_retry:{e}", flush=True)
        time.sleep(2.0)
"#;

#[derive(Debug, Clone, Serialize)]
pub struct WakeWordStatus {
    pub enabled: bool,
    pub running: bool,
    pub status_text: String,
    pub last_phrase: Option<String>,
}

#[derive(Clone)]
pub struct WakeWordManager {
    inner: Arc<Mutex<WakeWordInner>>,
}

struct WakeWordInner {
    enabled: bool,
    running: bool,
    status_text: String,
    last_phrase: Option<String>,
    child: Option<Child>,
}

impl WakeWordManager {
    pub fn new() -> Self {
        Self {
            inner: Arc::new(Mutex::new(WakeWordInner {
                enabled: false,
                running: false,
                status_text: "Stopped".to_string(),
                last_phrase: None,
                child: None,
            })),
        }
    }

    pub fn status(&self) -> WakeWordStatus {
        let g = self.inner.lock().unwrap();
        WakeWordStatus {
            enabled: g.enabled,
            running: g.running,
            status_text: g.status_text.clone(),
            last_phrase: g.last_phrase.clone(),
        }
    }

    pub fn start(&self, app: AppHandle) -> WakeWordStatus {
        {
            let mut g = self.inner.lock().unwrap();
            if g.running && g.child.is_some() {
                g.enabled = true;
                return WakeWordStatus {
                    enabled: g.enabled,
                    running: g.running,
                    status_text: g.status_text.clone(),
                    last_phrase: g.last_phrase.clone(),
                };
            }
            g.enabled = true;
            g.status_text = "Starting sherpa-onnx wake word...".to_string();
        }

        let mut cmd = Command::new("python");
        cmd.args(["-u", "-c", WAKE_WORD_PY_SCRIPT])
            .stdout(Stdio::piped())
            .stderr(Stdio::null())
            .stdin(Stdio::null());

        #[cfg(target_os = "windows")]
        cmd.creation_flags(CREATE_NO_WINDOW);

        match cmd.spawn() {
            Ok(mut child) => {
                let stdout = child.stdout.take();
                {
                    let mut g = self.inner.lock().unwrap();
                    g.running = true;
                    g.child = Some(child);
                }
                let _ = app.emit("simmu://wake-word-status", self.status());

                if let Some(out) = stdout {
                    let mgr = self.clone();
                    let app_clone = app.clone();
                    std::thread::spawn(move || {
                        let reader = BufReader::new(out);
                        for line in reader.lines().flatten() {
                            if let Some(phrase) = line.strip_prefix("WAKE:") {
                                let phrase_str = phrase.trim().to_string();
                                {
                                    let mut g = mgr.inner.lock().unwrap();
                                    g.last_phrase = Some(phrase_str.clone());
                                    g.status_text = format!("Heard '{}'", phrase_str);
                                }
                                // Pop open the AMOLED window immediately and notify frontend to start listening
                                if let Some(win) = app_clone.get_webview_window("main") {
                                    let _ = win.show();
                                    let _ = win.unminimize();
                                    let _ = win.set_focus();
                                }
                                let _ = app_clone.emit("simmu://wake-word", &phrase_str);
                                let _ = app_clone.emit("simmu://wake-word-status", mgr.status());
                            } else if let Some(st) = line.strip_prefix("STATUS:") {
                                {
                                    let mut g = mgr.inner.lock().unwrap();
                                    g.status_text = match st {
                                        "listening" => "Listening for 'Hi Simmu'".to_string(),
                                        other => other.to_string(),
                                    };
                                }
                                let _ = app_clone.emit("simmu://wake-word-status", mgr.status());
                            }
                        }
                        {
                            let mut g = mgr.inner.lock().unwrap();
                            g.running = false;
                            if g.enabled {
                                g.status_text = "Wake word worker exited".to_string();
                            }
                        }
                        let _ = app_clone.emit("simmu://wake-word-status", mgr.status());
                    });
                }
            }
            Err(e) => {
                let mut g = self.inner.lock().unwrap();
                g.running = false;
                g.enabled = false;
                g.status_text = format!("Failed to launch Python wake word: {e}");
            }
        }

        self.status()
    }

    pub fn stop(&self, app: &AppHandle) -> WakeWordStatus {
        {
            let mut g = self.inner.lock().unwrap();
            g.enabled = false;
            g.running = false;
            g.status_text = "Paused".to_string();
            if let Some(mut child) = g.child.take() {
                let _ = child.kill();
                let _ = child.wait();
            }
        }
        let st = self.status();
        let _ = app.emit("simmu://wake-word-status", &st);
        st
    }

    pub fn toggle(&self, app: AppHandle) -> WakeWordStatus {
        let currently_enabled = self.inner.lock().unwrap().enabled;
        if currently_enabled {
            self.stop(&app)
        } else {
            self.start(app)
        }
    }
}
