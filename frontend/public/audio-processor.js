/**
 * FILE: frontend/public/audio-processor.js
 *
 * AudioWorklet processor for Deepgram streaming STT.
 *
 * Deepgram handles all VAD and endpointing natively — we do NOT need
 * manual RMS-based voice detection here. This worklet just:
 *   1. Resamples audio from browser native rate (44100/48000) → 16000 Hz
 *   2. Converts Float32 → Int16 PCM
 *   3. Posts raw PCM to the main thread for forwarding to backend
 *
 * Deepgram will figure out when the student started/stopped speaking.
 */
class PCMProcessor extends AudioWorkletProcessor {
    constructor() {
        super();
        // sampleRate is a global in AudioWorklet scope = actual browser sample rate
        this._inputRate = sampleRate;
        this._outputRate = 16000;
    }

    /**
     * Linear interpolation resample: inputRate → 16000 Hz
     * Good enough for speech (Deepgram is robust to minor resampling artifacts)
     */
    _resample(input) {
        if (this._inputRate === this._outputRate) return input;

        const ratio = this._outputRate / this._inputRate;
        const outputLen = Math.round(input.length * ratio);
        const output = new Float32Array(outputLen);

        for (let i = 0; i < outputLen; i++) {
            const src = i / ratio;
            const lo = Math.floor(src);
            const hi = Math.min(lo + 1, input.length - 1);
            const t = src - lo;
            output[i] = input[lo] * (1 - t) + input[hi] * t;
        }

        return output;
    }

    process(inputs) {
        const channel = inputs[0]?.[0];
        if (!channel || !channel.length) return true;

        // Resample to 16kHz
        const resampled = this._resample(channel);

        // Convert Float32 [-1, 1] → Int16 [-32768, 32767]
        const int16 = new Int16Array(resampled.length);
        for (let i = 0; i < resampled.length; i++) {
            const s = Math.max(-1, Math.min(1, resampled[i]));
            int16[i] = s < 0 ? s * 0x8000 : s * 0x7fff;
        }

        // Zero-copy transfer to main thread
        this.port.postMessage({ type: 'pcm', buffer: int16.buffer }, [int16.buffer]);

        return true;
    }
}

registerProcessor('pcm-processor', PCMProcessor);