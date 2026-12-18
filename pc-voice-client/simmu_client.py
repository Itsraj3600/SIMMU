"""Simmu VivoBook endpoint: local wake word, speech, and hologram stage."""
import json, os, sys, subprocess, threading, urllib.request, urllib.error, tkinter as tk
from tkinter import ttk, messagebox, simpledialog
from pathlib import Path
import pc_agent

BASE_URL = "http://100.86.4.2:8787"
APP_DIR = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "KIRXT" / "Simmu"
TOKEN_FILE = APP_DIR / "device.token"
WAKE_SCRIPT = APP_DIR / "wake_listener.py"
LANGUAGE_FILE = APP_DIR / "language_mode.txt"
BG, PANEL, CYAN, TEXT, MUTED = "#050a12", "#0b1522", "#76dcff", "#e7f7ff", "#7894a8"

REASONING_CUES = (
    "why", "explain", "compare", "analyze", "analyse", "troubleshoot", "debug",
    "diagnose", "design", "build", "implement", "plan", "research", "review",
    "summarize", "summarise", "draft", "calculate", "recommend", "strategy",
    "architecture", "code", "program", "configure", "fix", "solve", "teach",
    "step by step", "in detail", "deep dive",
)

def select_chat_mode(message):
    """Fast route for everyday turns; reserve reasoning route for complex work."""
    text = " ".join(str(message).lower().split())
    if len(text) >= 220 or any(cue in text for cue in REASONING_CUES):
        return "reasoning"
    return "fast"

class SimmuApp:
    def __init__(self, root):
        self.root = root
        root.title("Simmu")
        root.geometry("1120x780")
        root.minsize(800, 640)
        root.configure(bg=BG)
        root.attributes("-topmost", False)
        self.active = False
        self.busy = False
        self.conversation_id = None
        self.phase = 0
        self.listener = None
        self.listener_thread = None
        self.speaking = False
        self.tray_icon = None
        self.listener_stderr_file = None
        self.hotkey_thread = None
        self.hotkey_thread_id = 0
        self.status = tk.StringVar(value="STARTING LOCAL WAKE LISTENERâ€¦")
        self.input = tk.StringVar()
        self.language_mode = tk.StringVar(value="Auto")
        try:
            saved_mode = LANGUAGE_FILE.read_text(encoding="utf-8").strip()
            if saved_mode in {"Auto", "Punjabi", "Hindi", "English"}: self.language_mode.set(saved_mode)
        except OSError: pass
        style = ttk.Style()
        style.theme_use("clam")
        style.configure("TButton", font=("Segoe UI", 10), padding=9)
        style.configure("TEntry", font=("Segoe UI", 12), padding=9)

        shell = tk.Frame(root, bg=BG, padx=28, pady=18)
        shell.pack(fill="both", expand=True)
        header = tk.Frame(shell, bg=BG); header.pack(fill="x")
        tk.Label(header, text="S I M M U", bg=BG, fg=CYAN, font=("Segoe UI Light", 24)).pack(side="left")
        tk.Label(header, text="CTRL+SHIFT+SPACE  ·  KEYBOARD WAKE", bg=BG, fg=MUTED, font=("Segoe UI", 9)).pack(side="right", padx=(8,4), pady=12)

        body = tk.Frame(shell, bg=BG); body.pack(fill="both", expand=True, pady=(12, 10))
        self.stage = tk.Canvas(body, bg="#07111d", highlightthickness=1, highlightbackground="#18354a")
        self.stage.pack(side="left", fill="both", expand=True, padx=(0, 14))
        self.stage.bind("<Configure>", lambda e: self.draw_stage())
        side = tk.Frame(body, bg=PANEL, width=330, padx=14, pady=14)
        side.pack(side="right", fill="y"); side.pack_propagate(False)
        tk.Label(side, text="CONVERSATION", bg=PANEL, fg=CYAN, font=("Segoe UI Semibold", 10)).pack(anchor="w")
        self.chat = tk.Text(side, bg="#08111c", fg=TEXT, insertbackground="white", relief="flat", wrap="word",
                            font=("Nirmala UI", 10), padx=10, pady=10, state="disabled")
        self.chat.pack(fill="both", expand=True, pady=(10, 10))
        self.entry = ttk.Entry(side, textvariable=self.input); self.entry.pack(fill="x")
        self.entry.bind("<Return>", lambda e: self.send())
        ttk.Button(side, text="Send message", command=self.send).pack(fill="x", pady=(8, 0))

        footer = tk.Frame(shell, bg=BG); footer.pack(fill="x")
        tk.Label(footer, textvariable=self.status, bg=BG, fg=CYAN, font=("Segoe UI Semibold", 9)).pack(side="left", pady=8)
        self.session_btn = ttk.Button(footer, text="Start session", command=self.toggle); self.session_btn.pack(side="right")
        ttk.Button(footer, text="Test connection", command=self.test).pack(side="right", padx=8)
        ttk.Button(footer, text="Pair device", command=self.pair_device).pack(side="right", padx=8)
        self.wake_btn = ttk.Button(footer, text="Disable wake", command=self.toggle_wake); self.wake_btn.pack(side="right", padx=8)
        ttk.Button(footer, text="Privacy", command=self.privacy).pack(side="right", padx=8)

        self.line("Simmu", "Haanji Kirat, dasso. Say â€œHey Simmuâ€ to wake me.")
        root.protocol("WM_DELETE_WINDOW", self.hide_to_tray)
        self.start_tray()
        self.start_hotkey()
        self.start_wake_listener()
        self.animate()

    def draw_stage(self):
        c = self.stage; c.delete("all")
        w, h = max(c.winfo_width(), 300), max(c.winfo_height(), 300)
        cx, cy = w*.5, h*.46
        c.create_text(cx, 34, text="HOLOGRAPHIC PRESENCE", fill="#7894a8", font=("Segoe UI", 9, "bold"))
        if not self.active:
            c.create_oval(cx-78,cy-78,cx+78,cy+78,outline="#17364a",width=2)
            c.create_oval(cx-60,cy-60,cx+60,cy+60,outline="#24546d",width=1)
            c.create_text(cx,cy-4,text="S",fill="#9deaff",font=("Segoe UI Light",68))
            c.create_text(cx,cy+112,text="STANDBY",fill="#7894a8",font=("Segoe UI",10,"bold"))
            c.create_text(cx,h-34,text="LOCAL WAKE WORD Â· AUDIO STAYS ON THIS PC",fill="#587386",font=("Segoe UI",9))
            return
        import math
        pulse=8*(1+math.sin(self.phase/5))
        for radius,color in [(130+pulse,"#16445a"),(108+pulse/2,"#236783"),(88,"#347f9d")]:
            c.create_oval(cx-radius,cy-radius,cx+radius,cy+radius,outline=color,width=2)
        c.create_oval(cx-48,cy-86,cx+48,cy+10,fill="#17384b",outline=CYAN,width=2)
        c.create_polygon(cx-92,cy+118,cx-62,cy+8,cx+62,cy+8,cx+92,cy+118,fill="#102b3d",outline="#4daac8",width=2)
        c.create_text(cx,cy+48,text="SIMMU",fill=TEXT,font=("Segoe UI Semibold",15))
        c.create_text(cx,h-34,text="LISTENING" if not self.busy else "THINKING",fill=CYAN,font=("Segoe UI",9,"bold"))

    def animate(self):
        if self.active:
            self.phase += 1
            self.draw_stage()
        self.root.after(70,self.animate)

    def line(self,who,msg):
        self.chat.configure(state="normal"); self.chat.insert("end",f"{who}: {msg}\n\n")
        self.chat.see("end"); self.chat.configure(state="disabled")

    def req(self,path,token=None,payload=None):
        headers={"Accept":"application/json"}; data=None
        if payload is not None:
            data=json.dumps(payload).encode(); headers["Content-Type"]="application/json"
        if token: headers["Authorization"]="Bearer "+token
        request=urllib.request.Request(BASE_URL+path,data=data,headers=headers,method="POST" if data else "GET")
        with urllib.request.urlopen(request,timeout=55) as response:
            return json.loads(response.read().decode())

    def get_token(self):
        try: return TOKEN_FILE.read_text(encoding="utf-8").strip()
        except OSError: return ""

    def pair_device(self):
        token=simpledialog.askstring("Pair this VivoBook","Paste the VivoBook-only token. Do not use the admin token:",show="â€¢",parent=self.root)
        if not token: return
        token=token.strip()
        try:
            APP_DIR.mkdir(parents=True,exist_ok=True)
            TOKEN_FILE.write_text(token,encoding="utf-8")
            try: os.chmod(TOKEN_FILE,0o600)
            except OSError: pass
            messagebox.showinfo("Token saved","Token saved locally. Authentication will be confirmed when you send your next message.",parent=self.root)
        except Exception as exc:
            messagebox.showerror("Pairing failed",f"Could not save token: {type(exc).__name__}",parent=self.root)

    def test(self):
        def run():
            try:
                result=self.req("/health")
                msg=f"Server: {result.get('status')} Â· Providers: {', '.join(result.get('providers_configured',[]))}"
                self.root.after(0,lambda:messagebox.showinfo("Simmu connection",msg))
            except Exception as exc:
                self.root.after(0,lambda:messagebox.showerror("Connection failed",f"Check Tailscale. {type(exc).__name__}"))
        threading.Thread(target=run,daemon=True).start()

    def start_tray(self):
        try:
            import pystray
            from PIL import Image, ImageDraw
            image = Image.new("RGBA", (64, 64), (5, 10, 18, 255))
            draw = ImageDraw.Draw(image)
            draw.ellipse((4, 4, 60, 60), fill=(18, 43, 59, 255), outline=(118, 220, 255, 255), width=3)
            draw.text((22, 13), "S", fill=(231, 247, 255, 255))
            menu = pystray.Menu(
                pystray.MenuItem("Show Simmu", lambda icon, item: self.root.after(0, self.bring_to_front)),
                pystray.MenuItem("Start / End voice session", lambda icon, item: self.root.after(0, self.toggle)),
                pystray.MenuItem("Pause / Resume wake", lambda icon, item: self.root.after(0, self.toggle_wake)),
                pystray.MenuItem("Exit Simmu", lambda icon, item: self.root.after(0, self.close)),
            )
            self.tray_icon = pystray.Icon("Simmu", image, "Simmu", menu)
            self.tray_icon.run_detached()
            with open(APP_DIR / "tray.log", "a", encoding="utf-8") as log:
                log.write("TRAY_READY\n")
        except Exception as exc:
            self.tray_icon = None
            try:
                with open(APP_DIR / "tray.log", "a", encoding="utf-8") as log:
                    log.write("TRAY_ERROR:" + type(exc).__name__ + "\n")
            except OSError:
                pass
            self.status.set("SYSTEM TRAY UNAVAILABLE · " + type(exc).__name__)

    def hide_to_tray(self):
        if self.tray_icon is not None:
            self.root.withdraw()
            try:
                with open(APP_DIR / "tray.log", "a", encoding="utf-8") as log:
                    log.write("HIDDEN_TO_TRAY\n")
            except OSError:
                pass
            self.status.set("RUNNING IN SYSTEM TRAY · LOCAL WAKE ACTIVE")
        else:
            self.root.iconify()

    def start_hotkey(self):
        if os.name != "nt":
            return
        self.hotkey_thread = threading.Thread(target=self._hotkey_loop, daemon=True, name="simmu-hotkey")
        self.hotkey_thread.start()

    def _hotkey_loop(self):
        try:
            import ctypes
            from ctypes import wintypes
            user32 = ctypes.WinDLL("user32", use_last_error=True)
            kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
            kernel32.GetCurrentThreadId.restype = wintypes.DWORD
            self.hotkey_thread_id = kernel32.GetCurrentThreadId()
            user32.RegisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT]
            user32.RegisterHotKey.restype = wintypes.BOOL
            user32.GetMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT]
            user32.GetMessageW.restype = ctypes.c_int
            user32.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]
            hotkey_id = 0x5349
            if not user32.RegisterHotKey(None, hotkey_id, 0x0002 | 0x0004, 0x20):
                error = ctypes.get_last_error()
                try:
                    self.root.after(0, lambda e=error: self.status.set(f"GLOBAL HOTKEY UNAVAILABLE ({e})"))
                except tk.TclError:
                    pass
                return
            try:
                with open(APP_DIR / "tray.log", "a", encoding="utf-8") as log:
                    log.write("HOTKEY_READY:CTRL+SHIFT+SPACE\n")
            except OSError:
                pass
            message = wintypes.MSG()
            while True:
                result = user32.GetMessageW(ctypes.byref(message), None, 0, 0)
                if result <= 0:
                    break
                if message.message == 0x0312 and message.wParam == hotkey_id:
                    try:
                        self.root.after(0, self.activate_from_hotkey)
                    except tk.TclError:
                        break
            user32.UnregisterHotKey(None, hotkey_id)
        except Exception as exc:
            try:
                self.root.after(0, lambda e=type(exc).__name__: self.status.set("GLOBAL HOTKEY ERROR · " + e))
            except tk.TclError:
                pass

    def stop_hotkey(self):
        if not self.hotkey_thread_id:
            return
        try:
            import ctypes
            from ctypes import wintypes
            user32 = ctypes.WinDLL("user32", use_last_error=True)
            user32.PostThreadMessageW.argtypes = [wintypes.DWORD, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
            user32.PostThreadMessageW(self.hotkey_thread_id, 0x0012, 0, 0)
        except Exception:
            pass

    def activate_from_hotkey(self):
        if not self.active:
            self.active = True
            self.session_btn.configure(text="End session")
            self.status.set("KEYBOARD ACTIVATION · STARTING VOICE")
            self.start_wake_listener(active=True, restart=True)
        self.bring_to_front()
        self.entry.focus_set()
        self.draw_stage()

    def stop_wake_listener(self):
        proc = self.listener
        self.listener = None
        if proc and proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                proc.kill()
                try:
                    proc.wait(timeout=2)
                except Exception:
                    pass
        if self.listener_thread and self.listener_thread.is_alive():
            self.listener_thread.join(timeout=1)
        self.listener_thread = None
        if proc and proc.stdout:
            try:
                proc.stdout.close()
            except Exception:
                pass
        if self.listener_stderr_file:
            try:
                self.listener_stderr_file.close()
            except Exception:
                pass
            self.listener_stderr_file = None

    def start_wake_listener(self, active=False, restart=False):
        if self.listener and self.listener.poll() is None:
            if not restart:
                return
            self.stop_wake_listener()
        if not WAKE_SCRIPT.exists():
            self.status.set("WAKE LISTENER SCRIPT MISSING")
            return
        try:
            self.listener_stderr_file = open(APP_DIR / "wake_listener_errors.log", "a", encoding="utf-8")
            args = [sys.executable, str(WAKE_SCRIPT)]
            if active:
                args.append("--active")
            self.listener = subprocess.Popen(
                args, cwd=str(APP_DIR), stdout=subprocess.PIPE, stderr=self.listener_stderr_file,
                text=True, encoding="utf-8", errors="replace", bufsize=1,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)
            )
            self.status.set("ACTIVE SESSION · LOCAL MIC" if active else "STANDBY · LOCAL WAKE WORD ACTIVE · MIC LOCAL")
            self.listener_thread = threading.Thread(target=self.watch_wake, args=(self.listener,), daemon=True)
            self.listener_thread.start()
        except Exception as exc:
            if self.listener_stderr_file:
                try:
                    self.listener_stderr_file.close()
                except Exception:
                    pass
                self.listener_stderr_file = None
            self.status.set("WAKE LISTENER ERROR · " + type(exc).__name__)

    def watch_wake(self, process):
        try:
            for line in process.stdout:
                value = line.strip()
                try:
                    with open(APP_DIR / "speech_debug.log", "a", encoding="utf-8") as log:
                        log.write(value + "\n")
                except OSError:
                    pass
                if value == "WAKE":
                    self.root.after(0, self.on_wake)
                elif value == "SIMMU_ACTIVE_READY":
                    self.root.after(0, lambda: self.status.set("ACTIVE SESSION · LISTENING"))
                elif value == "MIC_READY:WASAPI":
                    state = "ACTIVE SESSION · LISTENING" if self.active else "STANDBY · LOCAL WAKE WORD ACTIVE"
                    self.root.after(0, lambda s=state: self.status.set(s))
                elif value.startswith("SIMMU_VAD_UNAVAILABLE"):
                    self.root.after(0, lambda: self.status.set("MICROPHONE ENGINE FAILED"))
                elif value.startswith("SPEECH:"):
                    phrase = value[7:].strip()
                    if phrase:
                        self.root.after(0, lambda p=phrase: self.on_speech(p))
        except Exception:
            pass

    def bring_to_front(self):
        # Keep the assistant above other windows throughout an active voice session.
        try:
            self.root.deiconify()
            self.root.attributes("-topmost", True)
            self.root.lift()
            self.root.focus_force()
            self.root.after(250, lambda: self.root.lift())
        except tk.TclError:
            pass

    def on_wake(self):
        if not self.active:
            self.active=True
            self.root.attributes("-topmost", True)
            self.bring_to_front()
            self.session_btn.configure(text="End session")
            self.status.set("WAKE WORD DETECTED Â· LISTENING")
            self.draw_stage()
            self.speak("Haanji Kirat, dasso.")
        elif not self.busy:
            self.bring_to_front()
            self.status.set("SIMMU IS ALREADY LISTENING")

    def on_speech(self, phrase):
        if not self.active or self.busy or self.speaking:
            return
        import re
        command=" ".join(re.sub(r"[^a-z ]", "", phrase.lower()).split())
        end_phrases={"bye", "by", "buy", "goodbye", "bye bye", "bye simmu", "by simmu", "goodbye simmu", "end session", "and session", "in session", "end the session", "and the session", "stop session", "stop the session", "stop listening", "thats all", "i am done", "im done", "we are done", "were done", "alvida", "phir milenge", "chalo bye", "rab rakha", "session khatam", "session khatam karo", "band karo", "bas", "theek hai bye", "à¤šà¤²à¥‹ à¤«à¤¿à¤° à¤®à¤¿à¤²à¤¤à¥‡ à¤¹à¥ˆà¤‚", "à¤…à¤²à¤µà¤¿à¤¦à¤¾", "à¤…à¤¬ à¤¬à¤‚à¤¦ à¤•à¤°à¥‹", "à¤¸à¥‡à¤¶à¤¨ à¤–à¤¤à¥à¤®", "à¤¸à¥‡à¤¶à¤¨ à¤–à¤¤à¥à¤® à¤•à¤°à¥‹", "à¤¬à¤¸", "à¨¬à¨¾à¨‡", "à¨šà¨²à©‹ à¨«à¨¿à¨° à¨®à¨¿à¨²à¨¦à©‡ à¨¹à¨¾à¨‚", "à¨°à©±à¨¬ à¨°à¨¾à¨–à¨¾", "à¨¸à©ˆà¨¸à¨¼à¨¨ à¨–à¨¤à¨®", "à¨¬à©±à¨¸"}
        words=command.split()
        end_match = command in end_phrases or ("session" in words and len(words) <= 5 and words[0] in {"end", "and", "in", "the", "stop"}) or (len(words) <= 5 and words and words[-1] in {"bye", "goodbye"})
        if end_match:
            self.end_session()
            return
        self.input.set(phrase)
        self.send()

    def end_session(self):
        if not self.active:
            return
        self.active = False
        self.busy = False
        self.session_btn.configure(text="Start session")
        self.status.set("ENDING SESSION · RETURNING TO STANDBY")
        self.root.attributes("-topmost", False)
        self.line("Simmu", "Okay. Talk to you later. I'm going back to standby.")
        self.speak("Okay. Talk to you later.")
        self.stop_wake_listener()
        self.draw_stage()
        self.root.after(2500, lambda: self.start_wake_listener(active=False))

    def toggle_wake(self):
        if self.listener and self.listener.poll() is None:
            self.stop_wake_listener()
            self.wake_btn.configure(text="Enable wake")
            self.status.set("MICROPHONE OFF")
        else:
            self.wake_btn.configure(text="Disable wake")
            self.start_wake_listener(active=self.active, restart=True)

    def speak(self,text):
        def run():
            self.speaking=True
            script="Add-Type -AssemblyName System.Speech; $s=New-Object System.Speech.Synthesis.SpeechSynthesizer; $s.Rate=0; $s.Speak($args[0]); $s.Dispose()"
            try:
                subprocess.run(["powershell.exe","-NoProfile","-WindowStyle","Hidden","-Command",script,text],
                    stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=90,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
            except Exception: pass
            self.speaking=False
        threading.Thread(target=run,daemon=True).start()

    def toggle(self):
        if self.active:
            self.end_session()
        else:
            self.activate_from_hotkey()
    def send(self):
        message=self.input.get().strip()
        if not message or self.busy: return
        if not self.active:
            messagebox.showinfo("Start a session","Say â€œHey Simmuâ€ or start a session first."); return
        # Explicit allowlisted PC inspection stays local; it is never sent to the cloud model.
        if pc_agent.is_supported_command(message):
            self.input.set(""); self.line("You",message); self.busy=True
            self.status.set("CHECKING THIS PC · READ ONLY")
            def local_run():
                try:
                    result=pc_agent.handle_command(message) or "That PC command is not available."
                    self.root.after(0,lambda:self.line("Simmu · LOCAL PC",result))
                    self.speak("I have displayed the read-only PC information.")
                except Exception as exc:
                    self.root.after(0,lambda:self.line("Simmu",f"Local PC check failed: {type(exc).__name__}"))
                finally:
                    self.root.after(0,self.done)
            threading.Thread(target=local_run,daemon=True).start()
            return
        # Exact-match low-risk app/folder launches stay on this PC and never use a shell.
        if pc_agent.is_supported_action(message):
            self.input.set("")
            self.line("You", message)
            self.busy = True
            self.status.set("OPENING LOCAL APP · ALLOWLISTED")
            def action_run():
                try:
                    result = pc_agent.execute_safe_action(message) or "That local action is not available."
                    self.root.after(0, lambda r=result: self.line("Simmu · LOCAL ACTION", r))
                    self.speak(result)
                except Exception as exc:
                    self.root.after(0, lambda e=type(exc).__name__: self.line("Simmu", "Local action failed: " + e))
                finally:
                    self.root.after(0, self.done)
            threading.Thread(target=action_run, daemon=True).start()
            return
        token=self.get_token()
        if not token:
            messagebox.showwarning("Pair device","This VivoBook needs its device-only token."); return
        self.input.set(""); self.line("You",message); self.busy=True; self.status.set("THINKING Â· SENDING TO SIMMU")
        def run():
            try:
                payload={"message":message,"mode":select_chat_mode(message)}
                if self.conversation_id: payload["conversation_id"]=self.conversation_id
                result=self.req("/v1/chat",token,payload)
                self.conversation_id=result.get("conversation_id")
                answer=result.get("response","(No response)")
                self.root.after(0,lambda:self.line("Simmu",answer))
                self.speak(answer)
            except urllib.error.HTTPError as exc:
                answer="Device authentication failed; re-pair this endpoint." if exc.code==401 else f"Server error ({exc.code})."
                self.root.after(0,lambda:self.line("Simmu",answer))
            except Exception as exc:
                self.root.after(0,lambda:self.line("Simmu",f"Could not reach server: {type(exc).__name__}"))
            finally: self.root.after(0,self.done)
        threading.Thread(target=run,daemon=True).start()

    def done(self):
        self.busy=False
        self.status.set("ACTIVE SESSION Â· VOICE READY" if self.active else "STANDBY Â· LOCAL WAKE WORD")
        if self.active:
            self.root.attributes("-topmost", True)
            self.root.lift()
        else:
            self.root.attributes("-topmost", False)
        self.draw_stage()

    def privacy(self):
        messagebox.showinfo("Microphone privacy",
            "Wake-word detection runs locally on this VivoBook using offline Vosk. Standby audio stays on this PC. After wake, local speech processing identifies Punjabi, Hindi or English. Recognized text is sent to the authenticated Simmu homelab API; audio is not streamed. Ctrl+Shift+Space brings Simmu forward and starts an active voice session. Exact-match allowlisted actions can open approved apps and folders locally; arbitrary shell commands, file edits and deletes are not enabled. When you ask for weather or air quality, Simmu sends the requested place or coordinates to Open-Meteo. Route requests send origin/destination place names to geocoding and routing providers; live traffic uses TomTom only if its API key is configured. No microphone audio is sent to these providers. Disable wake to release the microphone. Voice replies use the Windows installed speech voice.",parent=self.root)

    def close(self):
        self.stop_hotkey()
        self.stop_wake_listener()
        self.active = False
        if self.tray_icon is not None:
            try:
                self.tray_icon.stop()
            except Exception:
                pass
            self.tray_icon = None
        self.root.destroy()

if __name__=="__main__":
    APP_DIR.mkdir(parents=True,exist_ok=True)
    root = tk.Tk()
    app = SimmuApp(root)
    if "--minimized" in sys.argv:
        root.after(1500, app.hide_to_tray)
    root.mainloop()


