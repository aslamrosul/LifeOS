/**
 * Bluey Canvas & Companion Engine
 * Inspired by Riley Brown's Bluey / Googly Eyes
 */

class BlueyCompanion {
  constructor() {
    this.canvas = document.getElementById("bluey-canvas");
    this.ctx = this.canvas.getContext("2d");
    this.container = document.getElementById("screen-container");
    this.statusPill = document.getElementById("status-pill");
    this.statusText = document.getElementById("status-text");
    this.speechBubble = document.getElementById("speech-bubble");
    this.bubbleText = document.getElementById("bubble-text");

    // State karakter
    this.mode = "following"; // 'following', 'listening', 'thinking', 'speaking', 'happy'
    this.eyeExpression = "open"; // Default: mata TERBUKA MELEK dan melirik kursor!
    this.isBlinking = false;
    this.blinkProgress = 0;
    this.nextBlinkTime = Date.now() + 3000;
    this.sensitivity = parseFloat(localStorage.getItem("bluey_sensitivity") || "2.2"); // 2.2x respon lincah & dramatis

    // Partikel Bokeh Studio 3D (Debu kosmik melayang di latar belakang)
    this.particles = Array.from({ length: 30 }, () => ({
      x: Math.random(),
      y: Math.random(),
      r: Math.random() * 2.2 + 0.8,
      speed: Math.random() * 0.00035 + 0.00015,
      alpha: Math.random() * 0.45 + 0.15,
      phase: Math.random() * Math.PI * 2
    }));

    // Koordinat kursor monitor (ternormalisasi 0..1000)
    this.mouseTarget = { x: 500, y: 500 };
    this.currentGaze = { x: 500, y: 500 };

    // Push-to-Talk state
    this.isHolding = false;
    this.holdTimer = null;
    this.speechRecognition = null;
    this.recognizedTranscript = "";

    // Web Audio Synthesizer
    this.audioCtx = null;

    // Inisialisasi
    this.initCanvas();
    this.initAudio();
    this.initEvents();
    this.initSpeechRecognition();
    this.initWebSocket();

    // Start render loop dengan persistent bound function (bebas GC jitter)
    this._renderBound = this.render.bind(this);
    requestAnimationFrame(this._renderBound);
  }

  initCanvas() {
    this.resize = () => {
      const dpr = window.devicePixelRatio || 1;
      const rect = this.canvas.getBoundingClientRect();
      this.width = rect.width || window.innerWidth;
      this.height = rect.height || (window.innerHeight - 100);
      this.canvas.width = Math.round(this.width * dpr);
      this.canvas.height = Math.round(this.height * dpr);
      this.ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    };
    window.addEventListener("resize", this.resize);
    window.addEventListener("orientationchange", this.resize);
    this.resize();
    setTimeout(this.resize, 100);
  }

  initAudio() {
    // Bangkitkan AudioContext saat interaksi pertama
    const unlockAudio = () => {
      if (!this.audioCtx) {
        const AudioContext = window.AudioContext || window.webkitAudioContext;
        if (AudioContext) {
          this.audioCtx = new AudioContext();
        }
      }
      if (this.audioCtx) {
        if (this.audioCtx.state === "suspended") {
          this.audioCtx.resume();
        }
        try {
          const buffer = this.audioCtx.createBuffer(1, 1, 22050);
          const source = this.audioCtx.createBufferSource();
          source.buffer = buffer;
          source.connect(this.audioCtx.destination);
          source.start(0);
        } catch (_) {}
      }
    };
    window.addEventListener("pointerdown", unlockAudio, { once: true });
    window.addEventListener("click", unlockAudio, { once: true });
  }

  playChirp(type = "chirp") {
    if (!this.audioCtx) {
      const AudioContext = window.AudioContext || window.webkitAudioContext;
      if (AudioContext) this.audioCtx = new AudioContext();
    }
    if (!this.audioCtx) return;

    const ctx = this.audioCtx;
    const now = ctx.currentTime;
    const osc = ctx.createOscillator();
    const gain = ctx.createGain();

    osc.connect(gain);
    gain.connect(ctx.destination);

    if (type === "chirp") {
      // Cute high-pitch cartoon chirp
      osc.type = "sine";
      osc.frequency.setValueAtTime(880, now);
      osc.frequency.exponentialRampToValueAtTime(1760, now + 0.12);
      gain.gain.setValueAtTime(0.25, now);
      gain.gain.exponentialRampToValueAtTime(0.01, now + 0.15);
      osc.start(now);
      osc.stop(now + 0.15);
    } else if (type === "bubble") {
      // Bubbly double pop
      osc.type = "sine";
      osc.frequency.setValueAtTime(520, now);
      osc.frequency.exponentialRampToValueAtTime(980, now + 0.08);
      gain.gain.setValueAtTime(0.3, now);
      gain.gain.exponentialRampToValueAtTime(0.01, now + 0.12);
      osc.start(now);
      osc.stop(now + 0.12);
    } else if (type === "listen") {
      // Gentle notification tone
      osc.type = "triangle";
      osc.frequency.setValueAtTime(440, now);
      osc.frequency.exponentialRampToValueAtTime(880, now + 0.18);
      gain.gain.setValueAtTime(0.2, now);
      gain.gain.exponentialRampToValueAtTime(0.01, now + 0.2);
      osc.start(now);
      osc.stop(now + 0.2);
    }
  }

  setMode(mode, customText = null) {
    this.mode = mode;
    this.container.className = `mode-${mode}`;

    const textMap = {
      following: "Mengikuti Mouse",
      listening: "Mendengarkan...",
      thinking: "Sedang Berpikir...",
      speaking: "Menjawab",
      happy: "Senang"
    };
    this.statusText.textContent = customText || textMap[mode] || "Siap";
  }

  showSpeech(text, duration = 6000) {
    this.bubbleText.textContent = text;
    this.speechBubble.classList.remove("hidden");
    this.setMode("speaking");
    this.playChirp("chirp");

    if (this.speechTimeout) clearTimeout(this.speechTimeout);
    this.speechTimeout = setTimeout(() => {
      this.speechBubble.classList.add("hidden");
      this.setMode("following");
    }, duration);
  }

  initSpeechRecognition() {
    const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (SpeechRecognition) {
      this.speechRecognition = new SpeechRecognition();
      this.speechRecognition.lang = "id-ID"; // Default Bahasa Indonesia (atau en-US jika berbicara inggris)
      this.speechRecognition.continuous = false;
      this.speechRecognition.interimResults = true;

      this.speechRecognition.onresult = (event) => {
        let transcript = "";
        for (let i = event.resultIndex; i < event.results.length; ++i) {
          transcript += event.results[i][0].transcript;
        }
        this.recognizedTranscript = transcript;
        this.statusText.textContent = `"${transcript}"`;
      };

      this.speechRecognition.onerror = (err) => {
        console.warn("Speech recognition error:", err);
        if (err.error === "not-allowed" || err.error === "service-not-allowed") {
          const isLocalhost = location.hostname === "localhost" || location.hostname === "127.0.0.1";
          if (!isLocalhost) {
            this.showSpeech("Mikrofon diblokir Chrome pada alamat IP. Buka via http://localhost:8135 di laptop atau gunakan tombol Vision 🔍!", 7000);
          } else {
            this.showSpeech("Izin mikrofon belum aktif. Klik ikon perizinan di address bar Chrome lalu pilih 'Izinkan Mikrofon'.", 6000);
          }
        }
      };
    }
  }

  initEvents() {
    // Klik Tombol-Tombol Cepat (Pill Buttons)
    document.querySelectorAll(".pill-btn").forEach((btn) => {
      btn.addEventListener("click", (e) => {
        e.stopPropagation();
        const cmd = btn.getAttribute("data-cmd");
        if (cmd) {
          this.triggerAction(cmd);
        }
      });
    });

    // Form Ketik Perintah Langsung
    const cmdForm = document.getElementById("cmd-form");
    const cmdInput = document.getElementById("cmd-input");
    if (cmdForm && cmdInput) {
      cmdForm.addEventListener("submit", (e) => {
        e.preventDefault();
        e.stopPropagation();
        const val = cmdInput.value.trim();
        if (val) {
          cmdInput.value = "";
          this.triggerAction(val);
        }
      });
    }

    // Klik mic-hint untuk ketik pertanyaan langsung (fallback jika mic terblokir)
    const micHint = document.getElementById("mic-hint");
    if (micHint) {
      micHint.style.cursor = "pointer";
      micHint.title = "Ketuk untuk mengetik pertanyaan / Vision";
      micHint.addEventListener("click", (e) => {
        e.stopPropagation();
        const q = prompt("Tanya sesuatu ke Bluey (contoh: 'buka youtube', 'What\\'s this?'):", "buka youtube");
        if (q && q.trim()) {
          this.triggerAction(q.trim());
        }
      });
    }

    // Push-to-Talk (Hold Screen dengan threshold 220ms)
    let holdTimer = null;
    let holdTriggered = false;

    const onHoldStart = (e) => {
      if (e.target.closest(".icon-btn")) return;
      holdTriggered = false;
      holdTimer = setTimeout(() => {
        holdTriggered = true;
        this.isHolding = true;
        this.recognizedTranscript = "";
        this.setMode("listening");
        this.playChirp("listen");

        if (this.speechRecognition) {
          try {
            this.speechRecognition.start();
          } catch (_) {}
        }
      }, 220); // Tahan minimal 220ms untuk mulai push-to-talk
    };

    const onHoldEnd = () => {
      if (holdTimer) {
        clearTimeout(holdTimer);
        holdTimer = null;
      }
      if (!holdTriggered || !this.isHolding) return;
      this.isHolding = false;
      this.setMode("thinking");

      if (this.speechRecognition) {
        try {
          this.speechRecognition.stop();
        } catch (_) {}
      }

      const query = this.recognizedTranscript.trim();
      if (query.length > 0) {
        this.triggerAction(query);
      } else {
        setTimeout(() => this.setMode("following"), 800);
      }
    };

    this.container.addEventListener("pointerdown", onHoldStart);
    window.addEventListener("pointerup", onHoldEnd);
    window.addEventListener("pointercancel", onHoldEnd);

    // Double tap toggle expression
    let lastTap = 0;
    this.container.addEventListener("click", (e) => {
      if (e.target.closest(".icon-btn")) return;
      const now = Date.now();
      if (now - lastTap < 350) {
        // Toggle smiling closed eyes vs open tracking eyes
        this.eyeExpression = this.eyeExpression === "happy" ? "open" : "happy";
        this.playChirp("bubble");
      }
      lastTap = now;
    });

    // Status Pill: Ketuk untuk ganti tingkat kelincahan tatapan (Sensitivity)
    if (this.statusPill) {
      this.statusPill.style.cursor = "pointer";
      this.statusPill.addEventListener("click", (e) => {
        e.stopPropagation();
        const levels = [
          { val: 1.4, label: "Sensitivitas: Normal (1.4x)" },
          { val: 2.2, label: "Sensitivitas: Lincah (2.2x)" },
          { val: 3.0, label: "Sensitivitas: Ekstrem (3.0x)" }
        ];
        const currentIdx = levels.findIndex(l => Math.abs(l.val - this.sensitivity) < 0.2);
        const next = levels[(currentIdx + 1) % levels.length];
        this.sensitivity = next.val;
        localStorage.setItem("bluey_sensitivity", next.val.toString());
        this.playChirp("bubble");
        this.statusText.textContent = next.label;
        setTimeout(() => this.setMode(this.mode), 1800);
      });
    }

    // Buttons
    const btnEye = document.getElementById("btn-eye");
    if (btnEye) {
      btnEye.addEventListener("click", (e) => {
        e.stopPropagation();
        this.eyeExpression = this.eyeExpression === "open" ? "happy" : "open";
        this.playChirp("bubble");
        this.statusText.textContent = this.eyeExpression === "open" ? "Mata: Melek (Googly)" : "Mata: Senyum";
        setTimeout(() => this.setMode(this.mode), 1500);
      });
    }

    document.getElementById("btn-sound").addEventListener("click", (e) => {
      e.stopPropagation();
      this.playChirp("chirp");
    });

    document.getElementById("btn-vision").addEventListener("click", (e) => {
      e.stopPropagation();
      this.sendAsk("What's this? Tolong lihat apa yang ada di dekat kursor mouse.");
    });

    const promptSetApiKey = () => {
      const key = prompt("Masukkan GEMINI_API_KEY Anda (dapatkan gratis di aistudio.google.com/apikey):");
      if (key && key.trim()) {
        fetch("/api/set_key", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ key: key.trim() })
        })
        .then(r => r.json())
        .then(res => {
          if (res.status === "ok") {
            this.playChirp("listen");
            this.showSpeech("Asyik! GEMINI_API_KEY berhasil terpasang. Sekarang klik ikon kaca pembesar untuk melihat apa yang ada di dekat mouse!");
          } else {
            alert(res.error || "Gagal menyimpan key.");
          }
        })
        .catch(err => {
          alert("Gagal koneksi ke server: " + err);
        });
      }
    };

    const btnKey = document.getElementById("btn-key");
    if (btnKey) {
      btnKey.addEventListener("click", (e) => {
        e.stopPropagation();
        promptSetApiKey();
      });
    }

    if (this.speechBubble) {
      this.speechBubble.style.cursor = "pointer";
      this.speechBubble.addEventListener("click", () => {
        if (this.bubbleText && this.bubbleText.textContent.includes("GEMINI_API_KEY")) {
          promptSetApiKey();
        }
      });
    }

    document.getElementById("btn-fullscreen").addEventListener("click", (e) => {
      e.stopPropagation();
      if (!document.fullscreenElement) {
        document.documentElement.requestFullscreen().catch(() => {});
      } else {
        document.exitFullscreen().catch(() => {});
      }
    });
  }

  initWebSocket() {
    const protocol = location.protocol === "https:" ? "wss:" : "ws:";
    const wsUrl = `${protocol}//${location.host}/ws`;

    const connect = () => {
      this.ws = new WebSocket(wsUrl);

      this.ws.onopen = () => {
        this.statusPill.style.borderColor = "rgba(72, 187, 120, 0.6)";
        this.setMode("following", "Terhubung ke Laptop");
        setTimeout(() => this.setMode("following"), 2000);
      };

      this.ws.onmessage = (event) => {
        try {
          const data = JSON.parse(event.data);
          if (data.type === "mouse") {
            // Update target posisi kursor (0..1000)
            this.mouseTarget.x = data.x;
            this.mouseTarget.y = data.y;
          } else if (data.type === "speech") {
            this.showSpeech(data.text);
          } else if (data.type === "state") {
            this.setMode(data.mode, data.text);
          } else if (data.type === "chirp") {
            this.playChirp(data.sound || "chirp");
          } else if (data.type === "open_url" && data.url) {
            try {
              window.open(data.url, "_blank");
            } catch (_) {}
          }
        } catch (e) {
          console.error("WS parse error:", e);
        }
      };

      this.ws.onclose = () => {
        this.statusPill.style.borderColor = "rgba(229, 62, 62, 0.6)";
        this.statusText.textContent = "Menghubungkan Ulang...";
        setTimeout(connect, 2000);
      };
    };

    connect();
  }

  sendAsk(query) {
    this.setMode("thinking");
    if (this.ws && this.ws.readyState === WebSocket.OPEN) {
      this.ws.send(JSON.stringify({ type: "ask", query: query }));
    } else {
      // Fallback HTTP POST
      fetch("/api/ask", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ query: query })
      })
      .then(r => r.json())
      .then(res => {
        if (res.reply) this.showSpeech(res.reply);
      })
      .catch(() => {
        this.showSpeech("Koneksi ke laptop belum aktif. Cek server di terminal.");
      });
    }
  }

  render() {
    const ctx = this.ctx;
    const w = this.width;
    const h = this.height;
    const now = Date.now();

    // 1. Smooth gaze interpolation: 0.26 respon lincah & dramatis mengikuti mouse
    this.currentGaze.x += (this.mouseTarget.x - this.currentGaze.x) * 0.26;
    this.currentGaze.y += (this.mouseTarget.y - this.currentGaze.y) * 0.26;

    // 2. Blink timer
    if (now > this.nextBlinkTime) {
      this.isBlinking = true;
      this.blinkProgress += 0.20;
      if (this.blinkProgress >= 1) {
        this.isBlinking = false;
        this.blinkProgress = 0;
        this.nextBlinkTime = now + 2400 + Math.random() * 3200;
      }
    }

    // 3. Clear canvas
    ctx.clearRect(0, 0, w, h);

    // 4. Background Studio 3D Bokeh Particles
    if (this.particles) {
      ctx.save();
      for (let p of this.particles) {
        p.y -= p.speed * 16;
        if (p.y < 0) {
          p.y = 1;
          p.x = Math.random();
        }
        const px = p.x * w;
        const py = p.y * h;
        const pulse = Math.sin(now * 0.002 + p.phase) * 0.3 + 0.7;
        const pAlpha = p.alpha * pulse;

        const pGrad = ctx.createRadialGradient(px, py, 0, px, py, p.r * 2.2);
        pGrad.addColorStop(0, `rgba(147, 197, 253, ${pAlpha})`);
        pGrad.addColorStop(0.5, `rgba(96, 165, 250, ${pAlpha * 0.4})`);
        pGrad.addColorStop(1, "rgba(59, 130, 246, 0)");

        ctx.fillStyle = pGrad;
        ctx.beginPath();
        ctx.arc(px, py, p.r * 2.2, 0, Math.PI * 2);
        ctx.fill();
      }
      ctx.restore();
    }

    // 5. Geometri Karakter Bluey & Dynamic Gaze
    const centerX = w / 2;
    const centerY = h * 0.58;
    const baseRadius = Math.min(w * 0.44, h * 0.55);

    // Procedural Breathing (nafas halus membuat karakter benar-benar hidup)
    const breath = Math.sin(now * 0.0025) * (baseRadius * 0.012);
    const radius = baseRadius + breath;

    // Sensitivitas & kurva eksponensial (gamma 0.70)
    const sens = this.sensitivity || 2.2;
    let rawLookX = Math.max(-1.0, Math.min(1.0, ((this.currentGaze.x - 500) / 500) * sens));
    let rawLookY = Math.max(-1.0, Math.min(1.0, ((this.currentGaze.y - 500) / 500) * sens));
    const lookX = Math.sign(rawLookX) * Math.pow(Math.abs(rawLookX), 0.70);
    const lookY = Math.sign(rawLookY) * Math.pow(Math.abs(rawLookY), 0.70);

    // 3D Parallax Tilt & Lean
    const leanX = lookX * (radius * 0.08);
    const leanY = lookY * (radius * 0.06);
    const bodyCenterX = centerX + leanX;
    const bodyCenterY = centerY + leanY;

    // 6. Bayangan Meja 3D (Desk Ambient Occlusion Shadow)
    ctx.save();
    const groundShadowY = centerY + radius * 0.94;
    const groundGrad = ctx.createRadialGradient(
      centerX + leanX * 0.3, groundShadowY, radius * 0.15,
      centerX + leanX * 0.3, groundShadowY, radius * 0.88
    );
    groundGrad.addColorStop(0, "rgba(3, 7, 18, 0.75)");
    groundGrad.addColorStop(0.5, "rgba(3, 7, 18, 0.35)");
    groundGrad.addColorStop(1, "rgba(3, 7, 18, 0)");
    ctx.fillStyle = groundGrad;
    ctx.beginPath();
    ctx.ellipse(centerX + leanX * 0.3, groundShadowY, radius * 0.88, radius * 0.18, 0, 0, Math.PI * 2);
    ctx.fill();
    ctx.restore();

    // 7. Badan Blueberry: Volumetric 3D Spherical Rendering
    const lightX = bodyCenterX - radius * 0.28 + lookX * (radius * 0.14);
    const lightY = bodyCenterY - radius * 0.32 + lookY * (radius * 0.12);

    const bodyGrad = ctx.createRadialGradient(
      lightX, lightY, radius * 0.08,
      bodyCenterX, bodyCenterY, radius
    );
    bodyGrad.addColorStop(0, "#93c5fd");    // Puncak highlight keylight
    bodyGrad.addColorStop(0.18, "#60a5fa"); // Biru elektrik lembut
    bodyGrad.addColorStop(0.46, "#3b82f6"); // Royal blueberry jenuh
    bodyGrad.addColorStop(0.74, "#1d4ed8"); // Deep navy blue
    bodyGrad.addColorStop(0.92, "#172554"); // Midnight indigo shadow
    bodyGrad.addColorStop(1.0, "#0b1329");  // Edge ambient occlusion

    ctx.beginPath();
    ctx.arc(bodyCenterX, bodyCenterY, radius, 0, Math.PI * 2);
    ctx.fillStyle = bodyGrad;
    ctx.fill();

    // 8. Pantulan Cahaya Bawah (Cyan Desk Bounce Light)
    ctx.save();
    const bounceGrad = ctx.createRadialGradient(
      bodyCenterX + radius * 0.35, bodyCenterY + radius * 0.55, radius * 0.1,
      bodyCenterX, bodyCenterY, radius
    );
    bounceGrad.addColorStop(0, "rgba(56, 189, 248, 0.28)");
    bounceGrad.addColorStop(1, "rgba(56, 189, 248, 0)");
    ctx.fillStyle = bounceGrad;
    ctx.beginPath();
    ctx.arc(bodyCenterX, bodyCenterY, radius, 0, Math.PI * 2);
    ctx.fill();
    ctx.restore();

    // 9. Fresnel 3D Rim Light (Halo tepi bercahaya sinematik)
    ctx.save();
    const rimGrad = ctx.createRadialGradient(
      bodyCenterX, bodyCenterY, radius * 0.88,
      bodyCenterX, bodyCenterY, radius * 1.03
    );
    rimGrad.addColorStop(0, "rgba(56, 189, 248, 0)");
    rimGrad.addColorStop(0.72, "rgba(96, 165, 250, 0.42)");
    rimGrad.addColorStop(1, "rgba(56, 189, 248, 0)");
    ctx.fillStyle = rimGrad;
    ctx.beginPath();
    ctx.arc(bodyCenterX, bodyCenterY, radius * 1.03, 0, Math.PI * 2);
    ctx.fill();
    ctx.restore();

    // 10. Kilau Kubah 3D (Glossy Dome Sheen Highlight)
    ctx.save();
    ctx.translate(lightX, lightY);
    ctx.rotate(-Math.PI / 5);
    const glossGrad = ctx.createRadialGradient(0, 0, 0, 0, 0, radius * 0.30);
    glossGrad.addColorStop(0, "rgba(255, 255, 255, 0.42)");
    glossGrad.addColorStop(0.45, "rgba(147, 197, 253, 0.18)");
    glossGrad.addColorStop(1, "rgba(255, 255, 255, 0)");
    ctx.fillStyle = glossGrad;
    ctx.beginPath();
    ctx.ellipse(0, 0, radius * 0.30, radius * 0.15, 0, 0, Math.PI * 2);
    ctx.fill();
    ctx.restore();

    // 11. Mahkota / Calyx Bintang Blueberry 3D di Dahi Atas
    const crownX = bodyCenterX - lookX * (radius * 0.06);
    const crownY = bodyCenterY - radius + 18 - lookY * (radius * 0.04);
    this.drawBlueberryCrown(crownX, crownY, radius * 0.19);

    // 12. Pipi Merona 3D Radiance (Volumetric Glowing Blush)
    const blushOffsetY = radius * 0.28;
    const blushOffsetX = radius * 0.48;
    const blushRadius = radius * 0.17;
    const faceShiftX = lookX * (radius * 0.14);
    const faceShiftY = lookY * (radius * 0.10);

    this.drawBlush(bodyCenterX - blushOffsetX + faceShiftX, bodyCenterY + blushOffsetY + faceShiftY, blushRadius, -Math.PI / 18);
    this.drawBlush(bodyCenterX + blushOffsetX + faceShiftX, bodyCenterY + blushOffsetY + faceShiftY, blushRadius, Math.PI / 18);

    // 13. Mata Ultra-HD 3D Googly Eyes (Porcelain 3D Sclera + Obsidian Pupil + Studio Speculars)
    const eyeOffsetY = radius * 0.12;
    const eyeSpacing = radius * 0.33;
    const eyeRadius = radius * 0.178; // Mata besar googly yang sangat menonjol

    // Posisi socket ikut bergeser secara 3D (parallax tatapan)
    const eyeShiftX = lookX * (radius * 0.16);
    const eyeShiftY = lookY * (radius * 0.12);

    const leftEyeCenter = { x: bodyCenterX - eyeSpacing + eyeShiftX, y: bodyCenterY - eyeOffsetY + eyeShiftY };
    const rightEyeCenter = { x: bodyCenterX + eyeSpacing + eyeShiftX, y: bodyCenterY - eyeOffsetY + eyeShiftY };

    if (this.eyeExpression === "happy" && !this.isBlinking) {
      this.drawSmilingEye(leftEyeCenter.x, leftEyeCenter.y, eyeRadius, lookX, lookY);
      this.drawSmilingEye(rightEyeCenter.x, rightEyeCenter.y, eyeRadius, lookX, lookY);
    } else {
      this.drawOpenEye(leftEyeCenter.x, leftEyeCenter.y, eyeRadius, lookX, lookY);
      this.drawOpenEye(rightEyeCenter.x, rightEyeCenter.y, eyeRadius, lookX, lookY);
    }

    // 14. Mulut 3D dengan Senyum Manis
    this.drawMouth(bodyCenterX + faceShiftX * 1.1, bodyCenterY + radius * 0.35 + faceShiftY * 1.1, radius * 0.08);

    // 15. Kursor Biru Virtual Bluey & Partikel Menyala di Canvas
    this.drawVirtualBlueCursor(ctx, now);

    requestAnimationFrame(this._renderBound);
  }

  drawBlueberryCrown(x, y, size) {
    const ctx = this.ctx;
    ctx.save();
    ctx.translate(x, y);

    // Bayangan calyx ke dahi badan
    ctx.fillStyle = "rgba(11, 19, 41, 0.45)";
    ctx.beginPath();
    ctx.arc(0, 5, size * 1.05, 0, Math.PI * 2);
    ctx.fill();

    // 5 Kelopak bintang blueberry dengan shading 3D
    const points = 5;
    ctx.beginPath();
    for (let i = 0; i < points * 2; i++) {
      const angle = (i * Math.PI) / points - Math.PI / 2;
      const r = i % 2 === 0 ? size : size * 0.46;
      const px = Math.cos(angle) * r;
      const py = Math.sin(angle) * r;
      if (i === 0) ctx.moveTo(px, py);
      else ctx.lineTo(px, py);
    }
    ctx.closePath();

    const calyxGrad = ctx.createLinearGradient(0, -size, 0, size);
    calyxGrad.addColorStop(0, "#2563eb");
    calyxGrad.addColorStop(0.5, "#1e3a8a");
    calyxGrad.addColorStop(1, "#0f172a");
    ctx.fillStyle = calyxGrad;
    ctx.fill();
    ctx.lineWidth = 2;
    ctx.strokeStyle = "rgba(147, 197, 253, 0.3)";
    ctx.stroke();

    // Lekukan tengah buah blueberry (dimple 3D)
    const dimpleGrad = ctx.createRadialGradient(0, 0, 0, 0, 0, size * 0.28);
    dimpleGrad.addColorStop(0, "#020617");
    dimpleGrad.addColorStop(1, "#172554");
    ctx.fillStyle = dimpleGrad;
    ctx.beginPath();
    ctx.arc(0, 0, size * 0.28, 0, Math.PI * 2);
    ctx.fill();

    ctx.restore();
  }

  drawBlush(x, y, r, angle = 0) {
    const ctx = this.ctx;
    ctx.save();
    ctx.translate(x, y);
    ctx.rotate(angle);

    const rx = r * 1.15;
    const ry = r * 0.78;
    const grad = ctx.createRadialGradient(0, 0, 0, 0, 0, rx);
    grad.addColorStop(0, "rgba(244, 63, 94, 0.70)");   // Rose red core
    grad.addColorStop(0.42, "rgba(251, 113, 133, 0.45)"); // Soft radiant glow
    grad.addColorStop(0.80, "rgba(244, 114, 182, 0.15)");
    grad.addColorStop(1.0, "rgba(244, 114, 182, 0)");

    ctx.fillStyle = grad;
    ctx.beginPath();
    ctx.ellipse(0, 0, rx, ry, 0, 0, Math.PI * 2);
    ctx.fill();
    ctx.restore();
  }

  drawSmilingEye(x, y, r, lookX, lookY) {
    const ctx = this.ctx;
    ctx.save();

    // Bayangan kelopak
    ctx.lineWidth = 14;
    ctx.lineCap = "round";
    ctx.strokeStyle = "rgba(11, 19, 41, 0.4)";
    const scaleY = this.isBlinking ? (1 - Math.sin(this.blinkProgress * Math.PI)) : 1;
    const arcHeight = (r * 0.95) * scaleY;

    ctx.beginPath();
    ctx.moveTo(x - r, y + arcHeight * 0.3 + 3);
    ctx.quadraticCurveTo(x, y - arcHeight + 3, x + r, y + arcHeight * 0.3 + 3);
    ctx.stroke();

    // Kurva mata melengkung tebal tersenyum
    ctx.strokeStyle = "#0f172a";
    ctx.beginPath();
    ctx.moveTo(x - r, y + arcHeight * 0.3);
    ctx.quadraticCurveTo(x, y - arcHeight, x + r, y + arcHeight * 0.3);
    ctx.stroke();

    ctx.restore();
  }

  drawOpenEye(x, y, r, lookX, lookY) {
    const ctx = this.ctx;
    ctx.save();

    // 1. Alis mata 3D anime yang miring dinamis
    const browTiltY = lookY * (r * 0.28);
    const browTiltX = lookX * (r * 0.16);
    const browY = y - r * 1.25 + browTiltY;

    // Bayangan alis
    ctx.lineWidth = 5;
    ctx.lineCap = "round";
    ctx.strokeStyle = "rgba(11, 19, 41, 0.4)";
    ctx.beginPath();
    ctx.moveTo(x - r * 0.65, browY - browTiltX + 3);
    ctx.quadraticCurveTo(x, browY - r * 0.22 + browTiltY + 3, x + r * 0.65, browY + browTiltX + 3);
    ctx.stroke();

    // Garis alis utama
    ctx.strokeStyle = "#1e3a8a";
    ctx.beginPath();
    ctx.moveTo(x - r * 0.65, browY - browTiltX);
    ctx.quadraticCurveTo(x, browY - r * 0.22 + browTiltY, x + r * 0.65, browY + browTiltX);
    ctx.stroke();

    // Efek Kedip saat blink
    if (this.isBlinking) {
      ctx.lineWidth = 8;
      ctx.lineCap = "round";
      ctx.strokeStyle = "#0f172a";
      ctx.beginPath();
      ctx.moveTo(x - r, y);
      ctx.lineTo(x + r, y);
      ctx.stroke();
      ctx.restore();
      return;
    }

    // 2. Ambient Occlusion Socket Shadow (rongga mata 3D ke badan)
    ctx.beginPath();
    ctx.arc(x + 1, y + 4, r * 1.06, 0, Math.PI * 2);
    ctx.fillStyle = "rgba(11, 19, 41, 0.52)";
    ctx.fill();

    // 3. Sclera 3D Porcelain Spherical Gradient
    const scleraGrad = ctx.createRadialGradient(
      x - r * 0.32, y - r * 0.32, r * 0.08,
      x, y, r
    );
    scleraGrad.addColorStop(0, "#ffffff");   // Pure white specular light
    scleraGrad.addColorStop(0.65, "#f8fafc"); // Porcelain soft white
    scleraGrad.addColorStop(0.88, "#e2e8f0"); // Ambient occlusion falloff
    scleraGrad.addColorStop(1.0, "#cbd5e1");  // Rim shadow

    ctx.beginPath();
    ctx.arc(x, y, r, 0, Math.PI * 2);
    ctx.fillStyle = scleraGrad;
    ctx.fill();

    // Kontur garis mata tipis elegan
    ctx.lineWidth = 3.5;
    ctx.strokeStyle = "#1e293b";
    ctx.stroke();

    // 4. Lapisan Kaca Kornea (Corneal Dome Glare)
    ctx.save();
    ctx.beginPath();
    ctx.arc(x, y, r, 0, Math.PI * 2);
    ctx.clip();

    const corneaGrad = ctx.createLinearGradient(x, y - r, x, y + r * 0.2);
    corneaGrad.addColorStop(0, "rgba(255, 255, 255, 0.25)");
    corneaGrad.addColorStop(0.5, "rgba(255, 255, 255, 0.05)");
    corneaGrad.addColorStop(1, "rgba(255, 255, 255, 0)");
    ctx.fillStyle = corneaGrad;
    ctx.beginPath();
    ctx.arc(x, y - r * 0.3, r * 0.9, 0, Math.PI * 2);
    ctx.fill();
    ctx.restore();

    // 5. Pupil Hitam Obsidian 3D dengan Jarak Gerak Maksimal
    const pupilR = r * 0.48;
    const maxOffset = r * 0.62; // Menjangkau hampir sampai tepi bola mata!
    const pupilX = x + lookX * maxOffset;
    const pupilY = y + lookY * maxOffset;

    const pupilGrad = ctx.createRadialGradient(
      pupilX - pupilR * 0.2, pupilY - pupilR * 0.2, pupilR * 0.1,
      pupilX, pupilY, pupilR
    );
    pupilGrad.addColorStop(0, "#020617"); // Pitch black
    pupilGrad.addColorStop(0.82, "#0f172a");
    pupilGrad.addColorStop(1.0, "#1e293b");

    ctx.beginPath();
    ctx.arc(pupilX, pupilY, pupilR, 0, Math.PI * 2);
    ctx.fillStyle = pupilGrad;
    ctx.fill();

    // 6. Pantulan Cahaya Studio Utama (Crisp Studio Softbox Highlight)
    ctx.save();
    const hlX = pupilX - pupilR * 0.32;
    const hlY = pupilY - pupilR * 0.32;
    ctx.translate(hlX, hlY);
    ctx.rotate(-Math.PI / 6);
    ctx.fillStyle = "#ffffff";
    ctx.beginPath();
    ctx.ellipse(0, 0, pupilR * 0.36, pupilR * 0.24, 0, 0, Math.PI * 2);
    ctx.fill();
    ctx.restore();

    // 7. Pantulan Cahaya Sekunder (Soft Fill Light)
    ctx.beginPath();
    ctx.arc(pupilX + pupilR * 0.30, pupilY + pupilR * 0.30, pupilR * 0.17, 0, Math.PI * 2);
    ctx.fillStyle = "rgba(255, 255, 255, 0.85)";
    ctx.fill();

    // 8. Glint Refraksi Lensa Bawah (Micro Glint)
    ctx.beginPath();
    ctx.arc(pupilX - pupilR * 0.15, pupilY + pupilR * 0.36, pupilR * 0.08, 0, Math.PI * 2);
    ctx.fillStyle = "rgba(147, 197, 253, 0.75)";
    ctx.fill();

    ctx.restore();
  }

  drawMouth(x, y, size) {
    const ctx = this.ctx;
    ctx.save();

    // Bayangan mulut
    ctx.lineWidth = 7.5;
    ctx.lineCap = "round";
    ctx.strokeStyle = "rgba(11, 19, 41, 0.4)";
    ctx.beginPath();
    ctx.moveTo(x - size, y - size * 0.2 + 2.5);
    ctx.quadraticCurveTo(x, y + size * 0.65 + 2.5, x + size, y - size * 0.2 + 2.5);
    ctx.stroke();

    // Garis senyum utama
    ctx.strokeStyle = "#0f172a";
    ctx.beginPath();
    ctx.moveTo(x - size, y - size * 0.2);
    ctx.quadraticCurveTo(x, y + size * 0.65, x + size, y - size * 0.2);
    ctx.stroke();

    // Titik lesung pipi (dimple dots) di ujung senyum
    ctx.fillStyle = "#1e3a8a";
    ctx.beginPath();
    ctx.arc(x - size, y - size * 0.2, 2.5, 0, Math.PI * 2);
    ctx.arc(x + size, y - size * 0.2, 2.5, 0, Math.PI * 2);
    ctx.fill();

    ctx.restore();
  }

  triggerAction(cmd) {
    this.playChirp("listen");
    this.showSpeech(cmd, 3500);

    let targetUrl = null;
    const lower = cmd.toLowerCase();
    if (lower.includes("youtube") || lower.includes("yt") || lower.includes("yutube") || lower.includes("yptube")) {
      if (lower.includes("lofi") || lower.includes("musik") || lower.includes("lagu") || lower.includes("putar") || lower.includes("play")) {
        const cleaned = lower.replace(/buka|putar|play|stel|setel|nonton|search|cari|di|pada|in|youtube|yutube|yptube|yt/g, "").trim();
        targetUrl = `https://www.youtube.com/results?search_query=${encodeURIComponent(cleaned || "lofi hip hop")}`;
      } else {
        targetUrl = "https://www.youtube.com";
      }
    } else if (lower.includes("google")) {
      const cleaned = lower.replace(/buka|cari|googling|search|di|pada|in|google/g, "").trim();
      targetUrl = cleaned ? `https://www.google.com/search?q=${encodeURIComponent(cleaned)}` : "https://www.google.com";
    }

    // 1. Munculkan Kursor Biru Virtual di Canvas dengan partikel bercahaya
    this.spawnVirtualBlueCursor(targetUrl);

    // 2. Langsung buka target URL di browser jika ada (aman dalam user gesture click / pointerup)
    if (targetUrl) {
      try {
        window.open(targetUrl, "_blank");
      } catch (_) {}
    }

    // 3. Kirim ke Server Backend untuk kursor fisik Windows & kontrol sistem
    this.sendAsk(cmd);
  }

  spawnVirtualBlueCursor(targetUrl = null) {
    const w = this.width;
    const h = this.height;
    this.virtualCursor = {
      active: true,
      startX: w / 2,
      startY: h - 10,
      x: w / 2,
      y: h - 10,
      targetX: w / 2 + (Math.random() - 0.5) * 80,
      targetY: h * 0.22,
      duration: 1000,
      startTime: Date.now(),
      targetUrl: targetUrl,
      clicked: false,
      clickTime: 0,
      particles: [],
      rings: []
    };
  }

  drawVirtualBlueCursor(ctx, now) {
    if (!this.virtualCursor || !this.virtualCursor.active) return;
    const vc = this.virtualCursor;
    const elapsed = now - vc.startTime;
    let t = Math.min(1, elapsed / vc.duration);
    
    // Easing cubic out: 1 - (1 - t)^3
    const ease = 1 - Math.pow(1 - t, 3);
    vc.x = vc.startX + (vc.targetX - vc.startX) * ease;
    vc.y = vc.startY + (vc.targetY - vc.startY) * ease;

    // Tinggalkan jejak partikel biru
    if (Math.random() < 0.7) {
      vc.particles.push({
        x: vc.x + (Math.random() - 0.5) * 8,
        y: vc.y + (Math.random() - 0.5) * 8,
        vx: (Math.random() - 0.5) * 2,
        vy: Math.random() * 2 + 1,
        r: Math.random() * 4 + 2,
        life: 1.0,
        decay: 0.04 + Math.random() * 0.03,
        color: ["#38bdf8", "#60a5fa", "#93c5fd", "#ffffff"][Math.floor(Math.random() * 4)]
      });
    }

    // Arahkan tatapan mata Bluey ke Kursor Biru miliknya!
    this.mouseTarget.x = (vc.x / this.width) * 1000;
    this.mouseTarget.y = (vc.y / this.height) * 1000;

    // Render Partikel Biru
    vc.particles = vc.particles.filter(p => {
      p.x += p.vx;
      p.y += p.vy;
      p.life -= p.decay;
      if (p.life <= 0) return false;
      ctx.save();
      ctx.globalAlpha = p.life;
      ctx.fillStyle = p.color;
      ctx.beginPath();
      ctx.arc(p.x, p.y, p.r * p.life, 0, Math.PI * 2);
      ctx.fill();
      ctx.restore();
      return true;
    });

    // Render Pulse Shockwave Rings
    vc.rings = vc.rings.filter(r => {
      r.r += 2.5;
      r.life -= 0.04;
      if (r.life <= 0 || r.r >= r.maxR) return false;
      ctx.save();
      ctx.globalAlpha = r.life;
      ctx.strokeStyle = r.color;
      ctx.lineWidth = 2.5 * r.life;
      ctx.beginPath();
      ctx.arc(r.x, r.y, r.r, 0, Math.PI * 2);
      ctx.stroke();
      ctx.restore();
      return true;
    });

    // Jika tiba di tujuan (Klik)
    if (t >= 1.0 && !vc.clicked) {
      vc.clicked = true;
      vc.clickTime = now;
      this.playChirp("bubble");
      // Double shockwave pulse
      vc.rings.push({ x: vc.x, y: vc.y, r: 10, maxR: 70, life: 1.0, color: "#38bdf8" });
      vc.rings.push({ x: vc.x, y: vc.y, r: 5, maxR: 95, life: 1.0, color: "#60a5fa" });
      for (let i = 0; i < 20; i++) {
        const ang = Math.random() * Math.PI * 2;
        const spd = Math.random() * 4 + 2;
        vc.particles.push({
          x: vc.x, y: vc.y,
          vx: Math.cos(ang) * spd,
          vy: Math.sin(ang) * spd,
          r: Math.random() * 5 + 2,
          life: 1.0,
          decay: 0.035,
          color: ["#38bdf8", "#60a5fa", "#ffffff", "#06b6d4"][Math.floor(Math.random() * 4)]
        });
      }

      // Jika ada target URL, buka jendela/tab YouTube
      if (vc.targetUrl) {
        setTimeout(() => {
          try {
            window.open(vc.targetUrl, "_blank");
          } catch (_) {}
        }, 200);
      }
    }

    // Gambar Panah Kursor 3D Biru (Cursor ke-2 Bluey)
    const x = vc.x;
    const y = vc.y;
    ctx.save();

    // Halo Pendaran
    ctx.strokeStyle = "rgba(56, 189, 248, 0.45)";
    ctx.lineWidth = 2;
    ctx.beginPath();
    ctx.arc(x, y, 22, 0, Math.PI * 2);
    ctx.stroke();

    // Bayangan Kursor
    ctx.fillStyle = "rgba(2, 6, 23, 0.6)";
    ctx.beginPath();
    ctx.moveTo(x + 3, y + 3);
    ctx.lineTo(x + 3, y + 28);
    ctx.lineTo(x + 10, y + 22);
    ctx.lineTo(x + 16, y + 34);
    ctx.lineTo(x + 21, y + 32);
    ctx.lineTo(x + 15, y + 20);
    ctx.lineTo(x + 23, y + 20);
    ctx.closePath();
    ctx.fill();

    // Badan Panah Kursor Biru Neon
    ctx.fillStyle = "#2563eb";
    ctx.strokeStyle = "#38bdf8";
    ctx.lineWidth = 2.5;
    ctx.beginPath();
    ctx.moveTo(x, y);
    ctx.lineTo(x, y + 25);
    ctx.lineTo(x + 7, y + 19);
    ctx.lineTo(x + 13, y + 31);
    ctx.lineTo(x + 18, y + 29);
    ctx.lineTo(x + 12, y + 17);
    ctx.lineTo(x + 20, y + 17);
    ctx.closePath();
    ctx.fill();
    ctx.stroke();

    // Titik Inti Putih di Ujung Kursor
    ctx.fillStyle = "#ffffff";
    ctx.beginPath();
    ctx.arc(x, y, 3, 0, Math.PI * 2);
    ctx.fill();

    // Badge Tag "Bluey 🐾"
    ctx.fillStyle = "rgba(15, 23, 42, 0.9)";
    ctx.strokeStyle = "#38bdf8";
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.roundRect(x + 22, y + 10, 68, 20, 6);
    ctx.fill();
    ctx.stroke();

    ctx.fillStyle = "#93c5fd";
    ctx.font = "bold 10px Segoe UI, sans-serif";
    ctx.fillText("Bluey 🐾", x + 30, y + 24);

    ctx.restore();

    // Selesai setelah bertahan 3 detik pasca-klik
    if (vc.clicked && now - vc.clickTime > 2800) {
      vc.active = false;
    }
  }
}

// Inisialisasi saat DOM siap atau langsung jika sudah loaded
function initBlueyCompanion() {
  if (!window.bluey) {
    window.bluey = new BlueyCompanion();
  }
}

if (document.readyState === "loading") {
  window.addEventListener("DOMContentLoaded", initBlueyCompanion);
} else {
  initBlueyCompanion();
}
