// Records from the microphone, for the panels that need it.

export async function isBlocked() {
  if (!navigator.mediaDevices) return true;
  const allowed = await navigator.permissions?.query({ name: "microphone" }).catch(() => null);
  return allowed?.state === "denied";
}

export function createRecorder() {
  let recorder;
  let asked = 0; // so that a microphone that answers too late isn't used

  return {
    get active() { return Boolean(recorder); },
    stop() { if (recorder?.state === "recording") recorder.stop(); },
    forget() { asked += 1; }, // stop waiting for the microphone
    // Resolves with the recording, or null when it isn't wanted any more. began() is called when it starts, and
    // tick(seconds, loudness) while it goes on. Throws when the microphone can't be used.
    async record({ longest, began, tick }) {
      const mine = ++asked;
      let stream;
      try {
        stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: false, noiseSuppression: false, autoGainControl: true } });
      } catch (error) {
        if (mine !== asked) return null;
        throw error;
      }
      if (mine !== asked) {
        stream.getTracks().forEach((track) => track.stop());
        return null;
      }
      const parts = [];
      const sound = new AudioContext();
      const analyser = sound.createAnalyser();
      sound.createMediaStreamSource(stream).connect(analyser);
      const wave = new Float32Array(analyser.fftSize);
      const start = Date.now();
      recorder = new MediaRecorder(stream, { audioBitsPerSecond: 256000 });
      const current = recorder;
      current.ondataavailable = ({ data }) => parts.push(data);
      const count = () => {
        analyser.getFloatTimeDomainData(wave);
        const seconds = Math.floor((Date.now() - start) / 1000);
        tick(seconds, Math.min(1, Math.sqrt(wave.reduce((sum, v) => sum + v * v, 0) / wave.length) * 8));
        if (seconds >= longest && current.state === "recording") current.stop();
      };
      const timer = setInterval(count, 100);
      return new Promise((resolve) => {
        current.onstop = () => {
          clearInterval(timer);
          stream.getTracks().forEach((track) => track.stop());
          sound.close();
          recorder = null;
          resolve(new Blob(parts, { type: current.mimeType }));
        };
        current.start();
        began();
        count();
      });
    },
  };
}
