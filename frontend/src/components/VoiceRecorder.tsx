// FILE: frontend/src/components/VoiceRecorder.tsx
'use client';
import { useEffect, useRef, useState, useCallback } from 'react';
import { Mic, MicOff, Volume2 } from 'lucide-react';
import clsx from 'clsx';
import { useVoice } from '@/hooks/useVoice';

interface Props {
  sessionId: string;
  studentId: string;
  onResponse: (data: {
    text: string;
    intent: string;
    topic: string;
    emotion: string;
    quiz_question: string;
  }) => void;
  onTranscriptFinal?: (text: string) => void;
  disabled?: boolean;
}

export default function VoiceRecorder({
  sessionId,
  studentId,
  onResponse,
  onTranscriptFinal,
  disabled,
}: Props) {
  const [error, setError] = useState<string>('');

  const {
    isConnected,
    isRecording,
    isSpeaking,
    partialTranscript,
    sttMode,
    connect,
    startRecording,
    stopRecording,
    interrupt,
  } = useVoice({
    sessionId,
    studentId,
    onTranscriptFinal,
    onResponse,
    onError: (err) => {
      setError(err);
      setTimeout(() => setError(''), 6000);
    },
  });

  // FIX: Only connect once both IDs are ready, with a small delay to let
  // React StrictMode's double-render settle first. This eliminates the
  // "WebSocket closed before connection established" warning on page load.
  const connectAttempted = useRef(false);
  useEffect(() => {
    if (sessionId && studentId && !connectAttempted.current) {
      connectAttempted.current = true;
      const t = setTimeout(() => connect(), 300);
      return () => clearTimeout(t);
    }
  }, [sessionId, studentId]);

  const handleMicPress = useCallback(async () => {
    if (disabled) return;
    setError('');

    if (isRecording) {
      stopRecording();
    } else {
      if (!isConnected) {
        await connect();
        setTimeout(async () => { await startRecording(); }, 800);
      } else {
        await startRecording();
      }
    }
  }, [disabled, isRecording, isConnected, connect, startRecording, stopRecording]);

  return (
    <div className="flex items-center gap-3">

      {/* Connection status badge */}
      <div className="flex flex-col items-end gap-0.5">
        <div className={clsx(
          'flex items-center gap-1.5 text-[10px] font-black uppercase tracking-widest px-3 py-1 rounded-full transition-all duration-300 shadow-sm',
          isConnected
            ? 'bg-green-100 dark:bg-green-900/30 text-green-700 dark:text-green-400'
            : 'bg-slate-100 dark:bg-slate-800 text-slate-400'
        )}>
          <div className={clsx(
            'w-1.5 h-1.5 rounded-full',
            isConnected ? 'bg-green-500 animate-pulse' : 'bg-slate-300'
          )} />
          {isConnected
            ? `Voice ${sttMode === 'deepgram' ? '(Live)' : '(Standard)'}`
            : 'Connecting...'}
        </div>

        {isRecording && (
          <span className="text-[9px] font-bold text-blue-500 dark:text-blue-400 animate-pulse">
            Listening...
          </span>
        )}
      </div>

      {/* Mic button */}
      <div className="relative group">
        {isRecording && (
          <>
            <div className="absolute inset-0 rounded-full bg-red-400 animate-ping opacity-20 scale-150 pointer-events-none" />
            <div className="absolute inset-0 rounded-full bg-red-500 animate-pulse opacity-10 scale-125 pointer-events-none" />
          </>
        )}

        {isSpeaking && (
          <div className="absolute -top-1 -right-1 w-5 h-5 bg-blue-500 rounded-full border-2 border-white dark:border-slate-900 flex items-center justify-center animate-bounce shadow-lg z-20 pointer-events-none">
            <Volume2 size={10} className="text-white" />
          </div>
        )}

        <button
          onClick={handleMicPress}
          disabled={disabled}
          title={
            !isConnected ? 'Connecting to voice server...' :
              isRecording ? 'Click to stop recording' :
                'Click to speak'
          }
          className={clsx(
            'w-14 h-14 rounded-full flex items-center justify-center transition-all duration-300 shadow-2xl relative z-10 select-none',
            isRecording
              ? 'bg-red-500 hover:bg-red-600 scale-105'
              : 'bg-blue-600 hover:bg-blue-700 hover:scale-105 active:scale-95',
            disabled && 'opacity-40 cursor-not-allowed',
            !isConnected && !disabled && 'opacity-60 cursor-wait'
          )}
        >
          {isRecording
            ? <MicOff size={24} className="text-white" />
            : <Mic size={24} className="text-white" />
          }
        </button>
      </div>

      {/* Partial transcript bubble */}
      {partialTranscript && (
        <div className="bg-white/90 dark:bg-slate-800/90 backdrop-blur-md px-4 py-2 rounded-2xl border border-blue-100 dark:border-blue-900/50 shadow-xl max-w-[12rem]">
          <p className="text-xs text-slate-600 dark:text-slate-300 italic font-medium leading-tight">
            "{partialTranscript}..."
          </p>
        </div>
      )}

      {/* Interrupt button */}
      {isSpeaking && (
        <button
          onClick={interrupt}
          className="px-3 py-2 bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-400 rounded-xl hover:bg-red-50 dark:hover:bg-red-900/20 hover:text-red-600 dark:hover:text-red-400 transition-all border border-transparent hover:border-red-100 dark:hover:border-red-900/50 shadow-sm font-bold text-[10px] uppercase tracking-wider"
        >
          Interrupt
        </button>
      )}

      {/* Error toast */}
      {error && (
        <div className="fixed bottom-24 right-4 bg-red-500 text-white text-xs font-semibold px-4 py-3 rounded-2xl shadow-2xl z-50 max-w-xs leading-snug">
          ⚠️ {error}
        </div>
      )}
    </div>
  );
}