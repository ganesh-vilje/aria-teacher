'use client';
import { useRef, useState, useCallback, useEffect } from 'react';

const WS_URL = process.env.NEXT_PUBLIC_WS_URL || 'ws://localhost:8000';

interface VoiceOptions {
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
  onTtsDone?: () => void;
  onError?: (err: string) => void;
}

export function useVoice(options: VoiceOptions) {
  const [isConnected, setIsConnected] = useState(false);
  const [isRecording, setIsRecording] = useState(false);
  const [isSpeaking, setIsSpeaking] = useState(false);
  const [partialTranscript, setPartialTranscript] = useState('');
  const [sttMode, setSttMode] = useState<'deepgram' | 'whisper' | null>(null);

  const wsRef = useRef<WebSocket | null>(null);

  // ─────────────────────────────────────────────────────────────────────────
  // ROOT FIX #1: Keep a ref to options so WebSocket message handlers ALWAYS
  // call the LATEST callbacks (addMessage, addVoiceResponse, etc.).
  // Without this, closures capture the initial (empty) versions of those
  // functions and transcript/response events silently do nothing.
  // ─────────────────────────────────────────────────────────────────────────
  const optionsRef = useRef(options);
  useEffect(() => {
    optionsRef.current = options;
  }); // no deps array — update on every render so ref is always fresh

  // Recording refs
  const audioContextRef = useRef<AudioContext | null>(null);
  const workletNodeRef = useRef<AudioWorkletNode | ScriptProcessorNode | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const sourceNodeRef = useRef<MediaStreamAudioSourceNode | null>(null);

  // TTS playback refs
  const ttsAudioContextRef = useRef<AudioContext | null>(null);
  const audioQueueRef = useRef<ArrayBuffer[]>([]);
  const isPlayingRef = useRef(false);
  const currentSourceRef = useRef<AudioBufferSourceNode | null>(null);

  // ── TTS Playback ──────────────────────────────────────────────────────────

  const playNextChunk = useCallback(async () => {
    if (audioQueueRef.current.length === 0) {
      isPlayingRef.current = false;
      setIsSpeaking(false);
      return;
    }

    isPlayingRef.current = true;
    setIsSpeaking(true);

    const rawBuffer = audioQueueRef.current.shift()!;
    const bufferCopy = rawBuffer.slice(0); // clone — decodeAudioData detaches the original

    if (!ttsAudioContextRef.current || ttsAudioContextRef.current.state === 'closed') {
      ttsAudioContextRef.current = new AudioContext();
    }
    if (ttsAudioContextRef.current.state === 'suspended') {
      await ttsAudioContextRef.current.resume();
    }

    try {
      const audioBuffer = await ttsAudioContextRef.current.decodeAudioData(bufferCopy);
      const source = ttsAudioContextRef.current.createBufferSource();
      currentSourceRef.current = source;
      source.buffer = audioBuffer;
      source.connect(ttsAudioContextRef.current.destination);
      source.onended = () => playNextChunk();
      source.start(0);
    } catch {
      playNextChunk(); // skip corrupt chunk, try next
    }
  }, []);

  const stopTtsPlayback = useCallback(() => {
    audioQueueRef.current = [];
    isPlayingRef.current = false;
    if (currentSourceRef.current) {
      try {
        currentSourceRef.current.stop();
        currentSourceRef.current.onended = null;
      } catch { }
      currentSourceRef.current = null;
    }
    setIsSpeaking(false);
  }, []);

  // ── WebSocket ─────────────────────────────────────────────────────────────

  const connect = useCallback(async () => {
    if (!options.sessionId || !options.studentId) return;
    if (wsRef.current?.readyState === WebSocket.OPEN) return;
    if (wsRef.current?.readyState === WebSocket.CONNECTING) return;

    vlog('Connecting to', `${WS_URL}/voice/stream`);
    const ws = new WebSocket(`${WS_URL}/voice/stream`);
    wsRef.current = ws;

    ws.onopen = () => {
      vlog('WS open — sending config');
      ws.send(JSON.stringify({
        type: 'config',
        session_id: options.sessionId,
        student_id: options.studentId,
      }));
    };

    ws.onmessage = async (event) => {
      // ── Binary = TTS audio ──────────────────────────────────────────────
      if (event.data instanceof Blob) {
        const buf = await event.data.arrayBuffer();
        audioQueueRef.current.push(buf.slice(0));
        if (!isPlayingRef.current) playNextChunk();
        return;
      }

      // ── Text = JSON control message ─────────────────────────────────────
      let data: any;
      try { data = JSON.parse(event.data); } catch { return; }

      vlog('←', data.type, data.text?.slice?.(0, 60) ?? '');

      switch (data.type) {
        case 'ready':
          setIsConnected(true);
          setSttMode(data.stt || 'whisper');
          vlog('Voice ready, STT mode:', data.stt);
          break;

        case 'transcript_partial':
          setPartialTranscript(data.text || '');
          // ROOT FIX #1 in action: use optionsRef, not options
          optionsRef.current.onTranscriptPartial?.(data.text);
          break;

        case 'transcript_final':
          vlog('Transcript final:', data.text);
          setPartialTranscript('');
          optionsRef.current.onTranscriptFinal?.(data.text);
          break;

        case 'response':
          vlog('AI response received');
          optionsRef.current.onResponse?.(data);
          break;

        case 'tts_done':
          if (audioQueueRef.current.length === 0 && !isPlayingRef.current) {
            setIsSpeaking(false);
          }
          optionsRef.current.onTtsDone?.();
          break;

        case 'interrupted':
          stopTtsPlayback();
          break;

        case 'error':
          vlog('Server error:', data.message);
          optionsRef.current.onError?.(data.message || 'Server error');
          break;

        case 'pong':
          break;
      }
    };

    ws.onerror = () => {
      optionsRef.current.onError?.('WebSocket failed. Is the backend running on port 8000?');
      setIsConnected(false);
    };

    ws.onclose = (e) => {
      vlog('WS closed, code:', e.code);
      setIsConnected(false);
      setIsRecording(false);
    };
  }, [options.sessionId, options.studentId, playNextChunk, stopTtsPlayback]);

  // ── Recording ─────────────────────────────────────────────────────────────
  // ROOT FIX #2: Replace deprecated ScriptProcessorNode with AudioWorklet.
  // ScriptProcessor causes the deprecation warning and can silently drop
  // audio frames under load, meaning Deepgram never receives valid PCM.
  // AudioWorklet runs in a dedicated thread — no frame drops.
  // ─────────────────────────────────────────────────────────────────────────

  const startRecording = useCallback(async () => {
    if (!isConnected) {
      optionsRef.current.onError?.('Not connected yet. Please wait a moment.');
      return;
    }
    if (isSpeaking) {
      stopTtsPlayback();
      wsRef.current?.send(JSON.stringify({ type: 'interrupt' }));
    }

    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: {
          channelCount: 1,
          sampleRate: 16000,
          echoCancellation: true,
          noiseSuppression: true,
          autoGainControl: true,
        },
      });
      streamRef.current = stream;

      const audioContext = new AudioContext({ sampleRate: 16000 });
      if (audioContext.state === 'suspended') await audioContext.resume();
      audioContextRef.current = audioContext;

      const sourceNode = audioContext.createMediaStreamSource(stream);
      sourceNodeRef.current = sourceNode;

      // Try AudioWorklet first, fall back to ScriptProcessor if it fails
      // (AudioWorklet requires HTTPS or localhost — ScriptProcessor works on plain HTTP)
      try {
        await audioContext.audioWorklet.addModule('/audio-processor.js');
        const workletNode = new AudioWorkletNode(audioContext, 'pcm-processor');
        workletNodeRef.current = workletNode as any;

        workletNode.port.onmessage = (e: MessageEvent<ArrayBuffer>) => {
          if (wsRef.current?.readyState === WebSocket.OPEN) {
            wsRef.current.send(e.data.slice(0));
          }
        };

        sourceNode.connect(workletNode);
        workletNode.connect(audioContext.destination);
        vlog('Recording started — AudioWorklet @ 16kHz');

      } catch (workletErr) {
        vlog('AudioWorklet unavailable, falling back to ScriptProcessor:', workletErr);

        // @ts-ignore — ScriptProcessorNode is deprecated but works as fallback
        const scriptNode = audioContext.createScriptProcessor(4096, 1, 1);
        workletNodeRef.current = scriptNode as any;

        scriptNode.onaudioprocess = (ev: AudioProcessingEvent) => {
          if (wsRef.current?.readyState !== WebSocket.OPEN) return;
          const float32 = ev.inputBuffer.getChannelData(0);
          const int16 = new Int16Array(float32.length);
          for (let i = 0; i < float32.length; i++) {
            const c = Math.max(-1, Math.min(1, float32[i]));
            int16[i] = c < 0 ? c * 0x8000 : c * 0x7fff;
          }
          wsRef.current.send(int16.buffer.slice(0));
        };

        sourceNode.connect(scriptNode);
        scriptNode.connect(audioContext.destination);
        vlog('Recording started — ScriptProcessor fallback @ 16kHz');
      }

      setIsRecording(true);

    } catch (err: any) {
      const msg =
        err.name === 'NotAllowedError' ? 'Microphone access denied. Allow it in browser settings.' :
          err.name === 'NotFoundError' ? 'No microphone found. Please connect one.' :
            `Microphone error: ${err.message}`;
      optionsRef.current.onError?.(msg);
    }
  }, [isConnected, isSpeaking, stopTtsPlayback]);

  const stopRecording = useCallback(() => {
    if (workletNodeRef.current) {
      try {
        // Close AudioWorklet port if it's a real worklet node
        const node = workletNodeRef.current as any;
        node?.port?.close?.();
        node?.disconnect?.();
      } catch { }
      workletNodeRef.current = null;
    }
    if (sourceNodeRef.current) {
      sourceNodeRef.current.disconnect();
      sourceNodeRef.current = null;
    }
    if (audioContextRef.current) {
      audioContextRef.current.close().catch(() => { });
      audioContextRef.current = null;
    }
    if (streamRef.current) {
      streamRef.current.getTracks().forEach(t => t.stop());
      streamRef.current = null;
    }

    setIsRecording(false);
    vlog('Recording stopped');

    // Signal end of audio — required for Whisper batch mode
    if (wsRef.current?.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify({ type: 'audio_end' }));
    }
  }, []);

  const interrupt = useCallback(() => {
    stopTtsPlayback();
    wsRef.current?.send(JSON.stringify({ type: 'interrupt' }));
  }, [stopTtsPlayback]);

  const disconnect = useCallback(() => {
    stopRecording();
    stopTtsPlayback();
    wsRef.current?.close();
    wsRef.current = null;
    setIsConnected(false);
  }, [stopRecording, stopTtsPlayback]);

  // Cleanup on unmount
  useEffect(() => () => { disconnect(); }, []);

  // Keep-alive ping every 20s (prevents proxy/nginx from closing idle WS)
  useEffect(() => {
    if (!isConnected) return;
    const id = setInterval(() => {
      if (wsRef.current?.readyState === WebSocket.OPEN) {
        wsRef.current.send(JSON.stringify({ type: 'ping' }));
      }
    }, 20_000);
    return () => clearInterval(id);
  }, [isConnected]);

  return {
    isConnected,
    isRecording,
    isSpeaking,
    partialTranscript,
    sttMode,
    connect,
    startRecording,
    stopRecording,
    interrupt,
    disconnect,
  };
}

function vlog(...args: any[]) {
  if (process.env.NODE_ENV === 'development') {
    console.log('[useVoice]', ...args);
  }
}