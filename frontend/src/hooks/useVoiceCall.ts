'use client';
/**
 * FILE: frontend/src/hooks/useVoiceCall.ts
 */

import { useRef, useState, useCallback, useEffect } from 'react';

// Backend voice WebSocket — must target FastAPI (port 8000), not Next.js (3000)
function getVoiceWsUrl(): string {
  const url = process.env.NEXT_PUBLIC_WS_URL || 'ws://localhost:8000';
  if (typeof window !== 'undefined' && url.includes('localhost:3000')) {
    return 'ws://localhost:8000';
  }
  return url;
}

// Interrupt detection — must be clear sustained speech, not background noise
const INTERRUPT_RMS_THRESHOLD = 0.07;
const INTERRUPT_FRAMES_NEEDED = 12;  // ~750ms of sustained speech
const POST_INTERRUPT_MUTE_MS = 600;  // grace window before Deepgram re-enables
// After Aria stops speaking, ignore mic for this long so we don't pick up other people / ambient noise
const POST_TTS_MUTE_MS = 2200;

export type CallState =
  | 'idle'
  | 'connecting'
  | 'ready'
  | 'listening'
  | 'thinking'
  | 'speaking'
  | 'error';

export interface WhiteboardElement {
  kind: 'shape' | 'arrow' | 'text' | 'equation' | 'step_label' | 'highlight_box' | 'divider' | 'image';
  shape?: 'rect' | 'ellipse' | 'circle' | 'triangle';
  x?: number;
  y?: number;
  w?: number;
  h?: number;
  /** For kind "image": URL of the image to show (e.g. from web search). */
  url?: string;
  fill?: string;
  stroke?: string;
  stroke_width?: number;
  label?: string;
  label_color?: string;
  label_size?: number;
  x1?: number;
  y1?: number;
  x2?: number;
  y2?: number;
  color?: string;
  text?: string;
  size?: 'title' | 'heading' | 'body' | 'small';
  bold?: boolean;
  align?: 'left' | 'center' | 'right';
  number?: number;
  border?: string;
}

export interface WhiteboardStep {
  sentence_index: number;
  elements: WhiteboardElement[];
}

export interface WhiteboardScript {
  topic: string;
  type: 'diagram' | 'process' | 'equation' | 'definition' | 'mixed';
  steps: WhiteboardStep[];
  /** If set, the first N sentences are intro (voice only); whiteboard steps advance for sentence_index >= N */
  intro_sentence_count?: number;
}

interface UseVoiceCallOptions {
  sessionId: string;
  studentId: string;
  onTranscriptPartial?: (text: string) => void;
  onTranscriptFinal?: (text: string) => void;
  onResponse?: (data: {
    text: string;
    intent: string;
    topic: string;
    emotion: string;
    quiz_question: string;
  }) => void;
  onWhiteboard?: (script: WhiteboardScript) => void;
  onTtsSentence?: (sentenceIndex: number) => void;
  /** Called after each sentence's audio has been sent — use to advance whiteboard step (line by line) */
  onTtsSentenceEnd?: (sentenceIndex: number) => void;
  onTtsDone?: () => void;
  onError?: (msg: string) => void;
}

export function useVoiceCall(options: UseVoiceCallOptions) {
  const [callState, setCallState] = useState<CallState>('idle');
  const [partialTranscript, setPartialTranscript] = useState('');
  const [studentVoiceText, setStudentVoiceText] = useState('');
  const [sttMode, setSttMode] = useState<'deepgram' | 'whisper'>('deepgram');

  // Keep options ref in sync without causing re-renders
  const optionsRef = useRef(options);
  useEffect(() => { optionsRef.current = options; });

  // WebSocket + mic refs
  const wsRef = useRef<WebSocket | null>(null);
  const audioCtxRef = useRef<AudioContext | null>(null);
  const workletRef = useRef<AudioWorkletNode | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const sourceRef = useRef<MediaStreamAudioSourceNode | null>(null);

  // Gapless TTS engine — schedules decoded buffers on Web Audio timeline
  const ttsCtxRef = useRef<AudioContext | null>(null);
  const ttsNextStartRef = useRef<number>(0);
  const ttsSourcesRef = useRef<AudioBufferSourceNode[]>([]);
  const ttsPlayingRef = useRef(false);
  const ttsInterruptedRef = useRef(false);

  // Interrupt + Deepgram muting state
  const loudFramesRef = useRef(0);
  const callActiveRef = useRef(false);
  const deepgramMutedRef = useRef(false);
  const postInterruptTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const thinkingTimeoutRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const connectionIdRef = useRef(0);
  // After TTS playback ends, don't send mic to backend or unmute until this time (avoids other people's voice)
  const postTtsMuteUntilRef = useRef(0);

  const clearThinkingTimeout = useCallback(() => {
    if (thinkingTimeoutRef.current) {
      clearTimeout(thinkingTimeoutRef.current);
      thinkingTimeoutRef.current = null;
    }
  }, []);

  // ── TTS gapless engine ──────────────────────────────────────────────────────

  const getTtsCtx = useCallback(async (): Promise<AudioContext> => {
    if (!ttsCtxRef.current || ttsCtxRef.current.state === 'closed') {
      ttsCtxRef.current = new AudioContext();
    }
    if (ttsCtxRef.current.state === 'suspended') {
      await ttsCtxRef.current.resume();
    }
    return ttsCtxRef.current;
  }, []);

  const stopTtsLocal = useCallback(() => {
    ttsInterruptedRef.current = true;
    ttsPlayingRef.current = false;
    for (const src of ttsSourcesRef.current) {
      try { src.onended = null; src.stop(); } catch { /* ignore */ }
    }
    ttsSourcesRef.current = [];
    ttsNextStartRef.current = 0;
  }, []);

  const enqueueTtsChunk = useCallback(async (mp3Buffer: ArrayBuffer) => {
    if (ttsInterruptedRef.current) return;
    if (!mp3Buffer || mp3Buffer.byteLength < 100) return; // skip empty/tiny chunks that can't decode
    try {
      const ctx = await getTtsCtx();
      if (ttsInterruptedRef.current) return;

      const decoded = await ctx.decodeAudioData(mp3Buffer.slice(0));
      if (ttsInterruptedRef.current) return;

      const now = ctx.currentTime;
      // Schedule right after previous chunk — no gap
      const startAt = Math.max(now + 0.05, ttsNextStartRef.current);
      ttsNextStartRef.current = startAt + decoded.duration;

      const src = ctx.createBufferSource();
      src.buffer = decoded;
      src.connect(ctx.destination);
      ttsSourcesRef.current.push(src);

      src.onended = () => {
        ttsSourcesRef.current = ttsSourcesRef.current.filter(s => s !== src);
        if (ttsSourcesRef.current.length === 0 && !ttsInterruptedRef.current) {
          ttsPlayingRef.current = false;
          if (callActiveRef.current) {
            setCallState('ready');
            // Don't accept or send mic for POST_TTS_MUTE_MS so we don't pick up other people / ambient
            postTtsMuteUntilRef.current = Date.now() + POST_TTS_MUTE_MS;
          }
        }
      };

      src.start(startAt);
      ttsPlayingRef.current = true;
      setCallState('speaking');
      // Mute Deepgram while Aria is speaking — prevents phantom transcripts
      deepgramMutedRef.current = true;

    } catch (err) {
      // Corrupt MP3 chunk — skip silently, rest will still play
      console.warn('TTS decode error (chunk skipped):', err);
    }
  }, [getTtsCtx]);

  // ── WebSocket ───────────────────────────────────────────────────────────────

  const closeWebSocket = useCallback((ws: WebSocket | null) => {
    if (!ws) return;
    if (ws.readyState === WebSocket.CONNECTING) {
      // Calling close() on a CONNECTING socket causes the browser to log
      // "WebSocket is closed before the connection is established".
      // Instead, let it open and immediately close to avoid the error.
      ws.onopen = () => { try { ws.close(); } catch { /* ignore */ } };
      ws.onmessage = null;
    } else if (ws.readyState === WebSocket.OPEN) {
      try { ws.close(); } catch { /* ignore */ }
    }
    // CLOSING (2) or CLOSED (3) — nothing to do
  }, []);

  const sendWs = useCallback((data: object) => {
    if (wsRef.current?.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify(data));
    }
  }, []);

  const connectWs = useCallback((): Promise<void> => {
    return new Promise((resolve, reject) => {
      if (wsRef.current?.readyState === WebSocket.OPEN) { resolve(); return; }
      closeWebSocket(wsRef.current);
      wsRef.current = null;

      const myId = ++connectionIdRef.current;
      let settled = false;
      const settle = (fn: () => void) => { if (!settled) { settled = true; fn(); } };
      const isCurrentConnection = () => myId === connectionIdRef.current;

      const timeout = setTimeout(() => {
        if (!isCurrentConnection()) return;
        settle(() => reject(new Error(
          'Backend not responding. Make sure it is running:\n  cd backend && uvicorn main:app --reload'
        )));
      }, 20_000);

      const wsUrl = `${getVoiceWsUrl()}/voice/stream`;
      const ws = new WebSocket(wsUrl);
      wsRef.current = ws;

      ws.onopen = () => {
        if (!isCurrentConnection()) return;
        ws.send(JSON.stringify({
          type: 'config',
          session_id: optionsRef.current.sessionId,
          student_id: optionsRef.current.studentId,
        }));
      };

      ws.onmessage = async (event) => {
        if (!isCurrentConnection()) return;
        // Binary = MP3 audio chunk from TTS
        if (event.data instanceof Blob) {
          const buf = await event.data.arrayBuffer();
          if (!ttsInterruptedRef.current) {
            await enqueueTtsChunk(buf);
          }
          return;
        }

        let data: any;
        try { data = JSON.parse(event.data); } catch { return; }

        switch (data.type) {
          case 'ready':
            if (!isCurrentConnection()) return;
            clearTimeout(timeout);
            setSttMode(data.stt || 'deepgram');
            setCallState('ready');
            settle(resolve);
            break;

          case 'transcript_partial':
            if (deepgramMutedRef.current) break;
            setPartialTranscript(data.text || '');
            setCallState('listening');
            optionsRef.current.onTranscriptPartial?.(data.text);
            break;

          case 'transcript_final':
            if (deepgramMutedRef.current) break;
            postTtsMuteUntilRef.current = 0; // user spoke; clear any stale post-TTS window
            setPartialTranscript('');
            if (data.text && !data.ignored) setStudentVoiceText(data.text);
            setCallState('thinking');
            optionsRef.current.onTranscriptFinal?.(data.text);
            clearThinkingTimeout();
            thinkingTimeoutRef.current = setTimeout(() => {
              thinkingTimeoutRef.current = null;
              setCallState((s) => (s === 'thinking' ? 'error' : s));
              optionsRef.current.onError?.('Response is taking too long. Check that the backend is running (port 8000) and try again.');
            }, 28000);
            break;

          case 'tts_sentence':
            clearThinkingTimeout();
            setCallState('speaking');
            optionsRef.current.onTtsSentence?.(data.sentence_index ?? 0);
            break;

          case 'whiteboard':
            // Full whiteboard script is ready — hand to VoiceMode
            if (data.script) {
              optionsRef.current.onWhiteboard?.(data.script as WhiteboardScript);
            }
            break;

          case 'response':
            clearThinkingTimeout();
            optionsRef.current.onResponse?.(data);
            break;

          case 'tts_sentence_end':
            optionsRef.current.onTtsSentenceEnd?.(data.sentence_index ?? 0);
            break;

          case 'tts_done':
            optionsRef.current.onTtsDone?.();
            break;

          case 'interrupted':
            ttsInterruptedRef.current = false;
            loudFramesRef.current = 0;
            postTtsMuteUntilRef.current = 0; // so we can hear the user right after they interrupted
            if (postInterruptTimerRef.current) clearTimeout(postInterruptTimerRef.current);
            postInterruptTimerRef.current = setTimeout(() => {
              deepgramMutedRef.current = false;
            }, POST_INTERRUPT_MUTE_MS);
            break;

          case 'error':
            clearThinkingTimeout();
            optionsRef.current.onError?.(data.message || 'Server error');
            break;

          case 'pong':
            break;
        }
      };

      ws.onerror = () => {
        clearTimeout(timeout);
        if (isCurrentConnection() && !settled) {
          settle(() => reject(new Error('BACKEND_UNREACHABLE')));
        }
      };

      ws.onclose = () => {
        clearTimeout(timeout);
        if (!isCurrentConnection()) return;
        if (!settled) {
          settle(() => reject(new Error(
            'Connection closed. Start the backend: cd backend && uvicorn main:app --reload --port 8000'
          )));
        } else if (callActiveRef.current) {
          setCallState('error');
          optionsRef.current.onError?.('Connection lost. Please end the call and try again.');
        }
      };
    });
  }, [enqueueTtsChunk, closeWebSocket]);

  // ── Mic + AudioWorklet ──────────────────────────────────────────────────────

  const startMic = useCallback(async () => {
    const stream = await navigator.mediaDevices.getUserMedia({
      audio: {
        channelCount: 1,
        echoCancellation: true,
        noiseSuppression: true,
        autoGainControl: true,
      },
    });
    streamRef.current = stream;

    const ctx = new AudioContext();
    if (ctx.state === 'suspended') await ctx.resume();
    audioCtxRef.current = ctx;

    const source = ctx.createMediaStreamSource(stream);
    sourceRef.current = source;

    try {
      await ctx.audioWorklet.addModule('/audio-processor.js');
    } catch {
      throw new Error('AudioWorklet failed to load. Make sure audio-processor.js is in frontend/public/');
    }

    const worklet = new AudioWorkletNode(ctx, 'pcm-processor');
    workletRef.current = worklet;

    worklet.port.onmessage = (e: MessageEvent) => {
      const msg = e.data;
      if (msg.type !== 'pcm') return;

      const now = Date.now();
      const inPostTtsMute = now < postTtsMuteUntilRef.current;

      // Don't send mic to backend during post-TTS window — avoids transcribing other people / ambient
      if (!inPostTtsMute && wsRef.current?.readyState === WebSocket.OPEN) {
        wsRef.current.send(msg.buffer.slice(0));
      }

      // Interrupt detection — only when Aria is speaking
      if (ttsPlayingRef.current) {
        const int16 = new Int16Array(msg.buffer.slice(0));
        let sumSq = 0;
        for (let i = 0; i < int16.length; i++) {
          const norm = int16[i] / 32768;
          sumSq += norm * norm;
        }
        const rms = Math.sqrt(sumSq / int16.length);

        if (rms > INTERRUPT_RMS_THRESHOLD) {
          loudFramesRef.current++;
          if (loudFramesRef.current >= INTERRUPT_FRAMES_NEEDED) {
            // Clear speech detected — interrupt Aria
            loudFramesRef.current = 0;
            stopTtsLocal();
            sendWs({ type: 'interrupt' });
            setCallState('listening');
            deepgramMutedRef.current = false;
          }
        } else {
          // Decay counter on silence — prevents short noise spikes accumulating
          loudFramesRef.current = Math.max(0, loudFramesRef.current - 2);
        }
      } else {
        loudFramesRef.current = 0;
        // Unmute only after post-TTS window so we don't show "listening" from other people's voice
        if (!inPostTtsMute) deepgramMutedRef.current = false;
      }
    };

    // Connect mic → worklet (NOT to destination — would cause feedback)
    source.connect(worklet);
  }, [stopTtsLocal, sendWs]);

  const stopMic = useCallback(() => {
    try { workletRef.current?.port?.close(); } catch { /* ignore */ }
    workletRef.current?.disconnect();
    workletRef.current = null;
    sourceRef.current?.disconnect();
    sourceRef.current = null;
    audioCtxRef.current?.close().catch(() => { /* ignore */ });
    audioCtxRef.current = null;
    streamRef.current?.getTracks().forEach(t => t.stop());
    streamRef.current = null;
  }, []);

  // ── Public API ──────────────────────────────────────────────────────────────

  const startCall = useCallback(async () => {
    if (callActiveRef.current) return;
    try {
      setCallState('connecting');
      callActiveRef.current = true;
      ttsInterruptedRef.current = false;
      deepgramMutedRef.current = false;
      await connectWs();
      await startMic();
      setCallState('ready');
    } catch (err: any) {
      callActiveRef.current = false;
      setCallState('error');
      let msg = 'Could not start voice call.';
      if (err.message === 'BACKEND_UNREACHABLE') {
        msg = 'Cannot reach the backend. Make sure it is running on port 8000.';
      } else if (err.name === 'NotAllowedError') {
        msg = 'Microphone blocked. Click the lock icon in your browser address bar and allow microphone access.';
      } else if (err.name === 'NotFoundError') {
        msg = 'No microphone found. Please connect one and try again.';
      } else if (err.message) {
        msg = err.message;
      }
      optionsRef.current.onError?.(msg);
    }
  }, [connectWs, startMic]);

  const endCall = useCallback(() => {
    callActiveRef.current = false;
    clearThinkingTimeout();
    stopMic();
    stopTtsLocal();
    if (postInterruptTimerRef.current) clearTimeout(postInterruptTimerRef.current);
    ttsCtxRef.current?.close().catch(() => { /* ignore */ });
    ttsCtxRef.current = null;
    connectionIdRef.current += 1;
    closeWebSocket(wsRef.current);
    wsRef.current = null;
    setCallState('idle');
    setPartialTranscript('');
    setStudentVoiceText('');
    loudFramesRef.current = 0;
    deepgramMutedRef.current = false;
  }, [clearThinkingTimeout, stopMic, stopTtsLocal, closeWebSocket]);

  // Keep-alive ping every 20s
  useEffect(() => {
    if (callState === 'idle' || callState === 'connecting' || callState === 'error') return;
    const id = setInterval(() => sendWs({ type: 'ping' }), 20_000);
    return () => clearInterval(id);
  }, [callState, sendWs]);

  // Cleanup on unmount
  useEffect(() => () => { endCall(); }, []);

  return { callState, partialTranscript, studentVoiceText, sttMode, startCall, endCall };
}