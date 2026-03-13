'use client';
/**
 * FILE: frontend/src/components/VoiceMode.tsx
 *
 * Split layout from the start of the call:
 *   LEFT  — Aria (orb, status, transcript, hang up)
 *   RIGHT — Whiteboard (always visible; placeholder until Aria sends a diagram)
 * Aria is instructed to explain concepts using the whiteboard; diagrams appear
 * step-by-step as she speaks.
 */

import { useEffect, useRef, useCallback, useState } from 'react';
import { PhoneOff, X } from 'lucide-react';
import clsx from 'clsx';
import {
  useVoiceCall,
  CallState,
  WhiteboardScript,
  WhiteboardElement,
} from '@/hooks/useVoiceCall';

interface Props {
  sessionId: string;
  studentId: string;
  studentName: string;
  onClose: () => void;
  onSessionSync?: (meta: {
    intent: string;
    topic: string;
    emotion: string;
    quiz_question: string;
  }) => void;
}

// ── State display config ──────────────────────────────────────────────────────

const STATE_LABEL: Record<CallState, string> = {
  idle:       'Starting...',
  connecting: 'Connecting...',
  ready:      'Listening',
  listening:  "I'm listening...",
  thinking:   'Let me think...',
  speaking:   'Speaking',
  error:      'Connection error',
};

const STATE_COLOR: Record<CallState, string> = {
  idle:       'text-slate-400',
  connecting: 'text-slate-400',
  ready:      'text-emerald-400',
  listening:  'text-blue-400',
  thinking:   'text-amber-400',
  speaking:   'text-violet-400',
  error:      'text-red-400',
};

const ORB_GRADIENT: Record<CallState, string> = {
  idle:       'from-slate-700 to-slate-800',
  connecting: 'from-slate-600 to-slate-700',
  ready:      'from-emerald-500 to-teal-600',
  listening:  'from-blue-500 to-cyan-500',
  thinking:   'from-amber-500 to-orange-500',
  speaking:   'from-violet-500 to-indigo-600',
  error:      'from-red-600 to-red-800',
};

const ORB_GLOW: Record<CallState, string> = {
  idle:       '',
  connecting: '',
  ready:      'shadow-[0_0_40px_rgba(16,185,129,0.3)]',
  listening:  'shadow-[0_0_50px_rgba(59,130,246,0.4)]',
  thinking:   'shadow-[0_0_40px_rgba(245,158,11,0.3)]',
  speaking:   'shadow-[0_0_60px_rgba(139,92,246,0.5)]',
  error:      'shadow-[0_0_30px_rgba(239,68,68,0.3)]',
};

const ORB_ICON: Record<CallState, string> = {
  idle:       '✦',
  connecting: '⟳',
  ready:      '✦',
  listening:  '👂',
  thinking:   '💭',
  speaking:   '🔊',
  error:      '⚠️',
};

// ── SVG element renderer ──────────────────────────────────────────────────────

function renderElement(el: WhiteboardElement, key: number, delayMs: number) {
  const fadeIn: React.CSSProperties = {
    opacity: 0,
    animation: 'wbFadeIn 0.45s ease forwards',
    animationDelay: `${delayMs}ms`,
  };

  const p = (v: number | undefined, fallback = 0) => `${v ?? fallback}%`;

  // Normalize: backend sometimes sends kind "ellipse"/"rect"/"circle" instead of kind "shape" + shape
  const kind = (el as unknown as Record<string, string>).kind as string;
  const normalizedEl: WhiteboardElement =
    kind === 'ellipse' || kind === 'rect' || kind === 'circle'
      ? { ...el, kind: 'shape', shape: (kind as 'rect' | 'ellipse' | 'circle') }
      : el;

  switch (normalizedEl.kind) {
    case 'shape': {
      const x = normalizedEl.x ?? 10, y = normalizedEl.y ?? 10, w = normalizedEl.w ?? 20, h = normalizedEl.h ?? 15;
      const cx = x + w / 2, cy = y + h / 2;
      const fill = normalizedEl.fill ?? '#dbeafe';
      const stroke = normalizedEl.stroke ?? '#2563eb';
      const sw = normalizedEl.stroke_width ?? 2;
      const lc = normalizedEl.label_color ?? '#1e3a6b';
      const ls = Math.min((normalizedEl.label_size ?? 10), 10); // smaller, unbold labels

      // Draw labels BELOW the shape so they never sit on top of shapes or each other
      const labelYOffset = 5;

      if (normalizedEl.shape === 'ellipse' || normalizedEl.shape === 'circle') {
        const rx = normalizedEl.shape === 'circle' ? Math.min(w, h) / 2 : w / 2;
        const ry = normalizedEl.shape === 'circle' ? rx : h / 2;
        const labelY = cy + ry + labelYOffset;
        return (
          <g key={key} style={fadeIn}>
            <ellipse cx={p(cx)} cy={p(cy)} rx={p(rx)} ry={p(ry)}
              fill={fill} stroke={stroke} strokeWidth={sw} />
            {normalizedEl.label && (
              <text x={p(cx)} y={p(labelY)} textAnchor="middle" dominantBaseline="hanging"
                fill={lc} fontSize={ls} fontWeight="400" fontFamily="Arial, sans-serif">
                {normalizedEl.label}
              </text>
            )}
          </g>
        );
      }
      // default: rect — label below bottom edge
      const labelY = y + h + labelYOffset;
      return (
        <g key={key} style={fadeIn}>
          <rect x={p(x)} y={p(y)} width={p(w)} height={p(h)} rx="3" ry="3"
            fill={fill} stroke={stroke} strokeWidth={sw} />
          {normalizedEl.label && (
            <text x={p(cx)} y={p(labelY)} textAnchor="middle" dominantBaseline="hanging"
              fill={lc} fontSize={ls} fontWeight="400" fontFamily="Arial, sans-serif">
              {normalizedEl.label}
            </text>
          )}
        </g>
      );
    }

    case 'arrow': {
      const x1 = el.x1 ?? 20, y1 = el.y1 ?? 50, x2 = el.x2 ?? 80, y2 = el.y2 ?? 50;
      const color = el.color ?? '#374151';
      const sw = el.stroke_width ?? 2;
      const mx = (x1 + x2) / 2, my = (y1 + y2) / 2 - 2;
      const markerId = `arr-${key}`;
      return (
        <g key={key} style={fadeIn}>
          <defs>
            <marker id={markerId} markerWidth="8" markerHeight="6" refX="8" refY="3" orient="auto">
              <polygon points="0 0, 8 3, 0 6" fill={color} />
            </marker>
          </defs>
          <line x1={p(x1)} y1={p(y1)} x2={p(x2)} y2={p(y2)}
            stroke={color} strokeWidth={sw} markerEnd={`url(#${markerId})`} />
          {el.label && (
            <text x={p(mx)} y={p(my)} textAnchor="middle"
              fill={color} fontSize={11} fontFamily="Arial, sans-serif" fontStyle="italic">
              {el.label}
            </text>
          )}
        </g>
      );
    }

    case 'image': {
      const url = (el as WhiteboardElement & { url?: string }).url;
      if (!url) return null;
      const x = el.x ?? 15, y = el.y ?? 10, w = el.w ?? 70, h = el.h ?? 55;
      return (
        <g key={key} style={fadeIn}>
          <image
            href={url}
            x={p(x)}
            y={p(y)}
            width={p(w)}
            height={p(h)}
            preserveAspectRatio="xMidYMid meet"
          />
        </g>
      );
    }

    case 'text': {
      const sizeMap: Record<string, number> = { title: 16, heading: 13, body: 11, small: 9, tiny: 8 };
      const fs = sizeMap[el.size ?? 'body'] ?? 11;
      const anchor = el.align === 'left' ? 'start' : el.align === 'right' ? 'end' : 'middle';
      return (
        <text key={key} style={fadeIn}
          x={p(el.x, 50)} y={p(el.y, 10)}
          textAnchor={anchor}
          fill={el.color ?? '#111827'}
          fontSize={fs}
          fontWeight={el.bold ? '700' : '400'}
          fontFamily="Arial, sans-serif">
          {el.text}
        </text>
      );
    }

    case 'equation': {
      const ex = el.x ?? 50, ey = el.y ?? 75;
      const textLen = el.text?.length ?? 10;
      const boxW = Math.max(textLen * 1.2, 20);
      return (
        <g key={key} style={fadeIn}>
          <rect x={`${ex - boxW / 2}%`} y={`${ey - 5}%`}
            width={`${boxW}%`} height="8%"
            rx="4" fill="#f0fdf4" stroke="#16a34a" strokeWidth={1.5} />
          <text x={p(ex)} y={p(ey + 1)}
            textAnchor="middle" dominantBaseline="middle"
            fill="#15803d" fontSize={15}
            fontWeight="700" fontFamily="'Courier New', monospace">
            {el.text}
          </text>
          {el.label && (
            <text x={p(ex)} y={`${ey + 7}%`}
              textAnchor="middle" fill="#6b7280" fontSize={10}
              fontFamily="Arial, sans-serif">
              {el.label}
            </text>
          )}
        </g>
      );
    }

    case 'step_label': {
      const x = el.x ?? 2, y = el.y ?? 20;
      const col = el.color ?? '#1d4ed8';
      const clipId = `step-label-clip-${key}`;
      // Keep step labels in left column only: clip so text never overlaps diagram (right of 20%)
      return (
        <g key={key} style={fadeIn} clipPath={`url(#${clipId})`}>
          <defs>
            <clipPath id={clipId}>
              <rect x="0" y="0" width="20" height="100" />
            </clipPath>
          </defs>
          <circle cx={`${Math.min(x + 2, 8)}%`} cy={p(y)} r="2%" fill={col} />
          <text x={`${Math.min(x + 2, 8)}%`} y={p(y)}
            textAnchor="middle" dominantBaseline="middle"
            fill="#ffffff" fontSize={11} fontWeight="700" fontFamily="Arial, sans-serif">
            {el.number}
          </text>
          <text x={`${Math.min(x + 6, 14)}%`} y={p(y)}
            dominantBaseline="middle"
            fill={col} fontSize={11} fontWeight="600" fontFamily="Arial, sans-serif">
            {el.text}
          </text>
        </g>
      );
    }

    case 'highlight_box': {
      return (
        <rect key={key} style={fadeIn}
          x={p(el.x, 5)} y={p(el.y, 5)}
          width={p(el.w, 90)} height={p(el.h, 15)}
          rx="5" fill={el.fill ?? '#fef3c7'}
          stroke={el.border ?? '#d97706'} strokeWidth={1.5} />
      );
    }

    case 'divider': {
      return (
        <line key={key} style={fadeIn}
          x1="3%" y1={p(el.y, 50)} x2="97%" y2={p(el.y, 50)}
          stroke={el.color ?? '#d1d5db'} strokeWidth={1.5} />
      );
    }

    default:
      return null;
  }
}

// ── Whiteboard panel ──────────────────────────────────────────────────────────

interface WhiteboardPanelProps {
  script: WhiteboardScript;
  currentStep: number;
  onClose: () => void;
}

// Stable render order: background first, then image/diagram, then text on top (no overlap)
const ELEMENT_ORDER: Record<string, number> = {
  arrow: 0,
  highlight_box: 1,
  divider: 2,
  image: 2,
  shape: 3,
  ellipse: 3,
  rect: 3,
  circle: 3,
  equation: 4,
  step_label: 5,
  text: 6,
};

function WhiteboardPanel({ script, currentStep, onClose }: WhiteboardPanelProps) {
  // Accumulate all elements from steps 0 through currentStep
  const visible: Array<{ el: WhiteboardElement; stepIdx: number; elIdx: number }> = [];
  for (let s = 0; s <= currentStep && s < script.steps.length; s++) {
    const step = script.steps[s];
    if (!step) continue;
    let elements = step.elements ?? [];
    // If step 0 has no elements (key points missing), show a fallback so user always sees something
    if (s === 0 && elements.length === 0) {
      elements = [{
        kind: 'text',
        x: 50,
        y: 15,
        text: 'Key points',
        size: 'title',
        color: '#111827',
        bold: true,
        align: 'center',
      } as WhiteboardElement];
    }
    elements.forEach((el, ei) => visible.push({ el, stepIdx: s, elIdx: ei }));
  }
  // Background first (arrows, boxes, dividers), then shapes/equations, then text/step_label on top
  visible.sort((a, b) => (ELEMENT_ORDER[a.el.kind] ?? 4) - (ELEMENT_ORDER[b.el.kind] ?? 4));

  return (
    <div className="relative w-full h-full flex flex-col">

      {/* Header */}
      <div className="flex items-center justify-between px-5 py-3 border-b border-white/10 flex-shrink-0">
        <div className="flex items-center gap-3">
          <div className="w-2 h-2 rounded-full bg-emerald-400 animate-pulse" />
          <span className="text-white/80 text-sm font-semibold">{script.topic}</span>
          <span className="text-white/25 text-[10px] uppercase tracking-widest">{script.type}</span>
        </div>
        <button onClick={onClose} className="text-white/30 hover:text-white/60 transition-colors p-1">
          <X size={15} />
        </button>
      </div>

      {/* Step progress */}
      <div className="flex items-center gap-1.5 px-5 py-2 flex-shrink-0">
        {script.steps.map((_, i) => (
          <div key={i} className={clsx(
            'h-1.5 rounded-full transition-all duration-500',
            i <= currentStep ? 'bg-blue-400 w-6' : 'bg-white/15 w-3'
          )} />
        ))}
        <span className="ml-2 text-white/25 text-[10px]">
          {Math.min(currentStep + 1, script.steps.length)} / {script.steps.length}
        </span>
      </div>

      {/* SVG canvas */}
      <div className="flex-1 relative overflow-hidden px-3 pb-3">
        <div
          className="absolute inset-3 rounded-xl overflow-hidden"
          style={{
            background: 'linear-gradient(135deg, #fefefe 0%, #f7faff 100%)',
            boxShadow: 'inset 0 0 40px rgba(0,0,0,0.03)',
          }}
        >
          {/* Grid background */}
          <svg className="absolute inset-0 w-full h-full opacity-[0.035]">
            <defs>
              <pattern id="wb-grid" width="40" height="40" patternUnits="userSpaceOnUse">
                <path d="M 40 0 L 0 0 0 40" fill="none" stroke="#94a3b8" strokeWidth="0.5" />
              </pattern>
            </defs>
            <rect width="100%" height="100%" fill="url(#wb-grid)" />
          </svg>

          {/* Keyframe animation */}
          <style>{`
            @keyframes wbFadeIn {
              from { opacity: 0; transform: translateY(5px) scale(0.97); }
              to   { opacity: 1; transform: translateY(0px) scale(1); }
            }
          `}</style>

          {/* Diagram SVG */}
          <svg
            className="absolute inset-0 w-full h-full"
            viewBox="0 0 100 100"
            preserveAspectRatio="none"
          >
            {visible.map(({ el, stepIdx, elIdx }, globalIdx) => {
              // Only new step's elements get stagger delay — already visible ones stay put
              const delay = stepIdx === currentStep ? elIdx * 150 : 0;
              return renderElement(el, globalIdx, delay);
            })}
          </svg>
        </div>
      </div>
    </div>
  );
}


// ── Main VoiceMode ────────────────────────────────────────────────────────────

export default function VoiceMode({
  sessionId, studentId, studentName, onClose, onSessionSync,
}: Props) {
  const errorRef = useRef<string>('');

  // Whiteboard state
  const [whiteboard, setWhiteboard] = useState<WhiteboardScript | null>(null);
  const [currentStep, setCurrentStep] = useState(-1);
  const whiteboardRef = useRef<WhiteboardScript | null>(null);
  const lastTtsSentenceIndexRef = useRef(-1);

  const handleWhiteboard = useCallback((script: WhiteboardScript) => {
    if (!script?.steps?.length) return;
    whiteboardRef.current = script;
    setWhiteboard(script);
    // Start at -1 so we draw step-by-step after each sentence (voice then draw, like a human teacher)
    setCurrentStep(-1);
  }, []);

  const handleTtsSentence = useCallback((_sentenceIndex: number) => {
    lastTtsSentenceIndexRef.current = _sentenceIndex;
    // Step advance happens on tts_sentence_end so content appears line-by-line after each sentence's audio
  }, []);

  const handleTtsSentenceEnd = useCallback((sentenceIndex: number) => {
    if (!whiteboardRef.current) return;
    const script = whiteboardRef.current;
    const introCount = script.intro_sentence_count ?? 0;
    // Intro sentences (0 .. introCount-1) are voice-only; diagram steps advance for sentenceIndex >= introCount
    const diagramStepIndex = sentenceIndex - introCount;
    if (diagramStepIndex < 0) return;
    const maxStep = script.steps.length - 1;
    setCurrentStep(Math.min(diagramStepIndex, maxStep));
  }, []);

  const handleTtsDone = useCallback(() => {
    if (!whiteboardRef.current?.steps?.length) return;
    setCurrentStep(whiteboardRef.current.steps.length - 1);
  }, []);

  const clearWhiteboard = useCallback(() => {
    setWhiteboard(null);
    whiteboardRef.current = null;
    setCurrentStep(-1);
    lastTtsSentenceIndexRef.current = -1;
  }, []);

  const { callState, partialTranscript, studentVoiceText, startCall, endCall } = useVoiceCall({
    sessionId,
    studentId,
    onTranscriptPartial: () => {},
    onTranscriptFinal: () => {
      // New question coming — clear previous whiteboard
      clearWhiteboard();
    },
    onResponse: (data) => {
      onSessionSync?.({
        intent: data.intent,
        topic: data.topic,
        emotion: data.emotion,
        quiz_question: data.quiz_question,
      });
    },
    onWhiteboard: handleWhiteboard,
    onTtsSentence: handleTtsSentence,
    onTtsSentenceEnd: handleTtsSentenceEnd,
    onTtsDone: handleTtsDone,
    onError: (msg) => { errorRef.current = msg; },
  });

  useEffect(() => {
    startCall();
    return () => endCall();
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  const handleHangUp = useCallback(() => {
    endCall();
    onClose();
  }, [endCall, onClose]);

  const isActive = callState !== 'idle' && callState !== 'connecting';
  const showPulse = callState === 'speaking' || callState === 'listening';

  return (
    <div
      className="fixed inset-0 z-50 flex overflow-hidden"
      style={{ background: 'linear-gradient(160deg, #06060f 0%, #0d0d1a 50%, #080810 100%)' }}
    >
      {/* Ambient glow — left side for Aria */}
      <div className="absolute inset-0 overflow-hidden pointer-events-none">
        <div className={clsx(
          'absolute left-[21%] top-1/2 -translate-x-1/2 -translate-y-1/2 rounded-full blur-[120px] transition-all duration-1000',
          callState === 'speaking'  ? 'w-[400px] h-[400px] opacity-15 bg-violet-600' :
          callState === 'listening' ? 'w-[320px] h-[320px] opacity-15 bg-blue-500'   :
          callState === 'thinking'  ? 'w-[280px] h-[280px] opacity-12 bg-amber-500'  :
                                      'w-[180px] h-[180px] opacity-5  bg-slate-600'
        )} />
      </div>

      {/* Split: Aria (left) | Whiteboard (right) */}
      <div className="relative z-10 flex w-full h-full min-w-0">
        {/* ─── LEFT: Aria ───────────────────────────────────────────────── */}
        <div className="flex flex-col w-[42%] max-w-[420px] min-w-0 flex-shrink-0 border-r border-white/10">
          <div className="flex items-center justify-between px-5 pt-6 pb-2 flex-shrink-0">
            <div>
              <p className="text-white/25 text-[9px] font-black uppercase tracking-[0.3em]">Voice</p>
              <p className="text-white/60 text-sm font-semibold mt-0.5">{studentName}</p>
            </div>
            {isActive && (
              <div className="flex items-center gap-2">
                <span className="w-2 h-2 rounded-full bg-red-500 animate-pulse" />
                <span className="text-red-400/70 text-[9px] font-black uppercase tracking-widest">Live</span>
              </div>
            )}
          </div>

          <div className="flex flex-col items-center gap-6 flex-1 min-h-0 px-4">
            <div className="relative flex items-center justify-center flex-shrink-0">
              {showPulse && (
                <>
                  <div className={clsx(
                    'absolute rounded-full border animate-ping opacity-15',
                    callState === 'speaking' ? 'border-violet-400 w-40 h-40' : 'border-blue-400 w-32 h-32'
                  )} style={{ animationDuration: '1.5s' }} />
                  <div className={clsx(
                    'absolute rounded-full border animate-ping opacity-8',
                    callState === 'speaking' ? 'border-violet-300 w-56 h-56' : 'border-blue-300 w-48 h-48'
                  )} style={{ animationDuration: '2s', animationDelay: '0.4s' }} />
                </>
              )}
              <div className={clsx(
                'w-28 h-28 rounded-full flex items-center justify-center relative z-10',
                'bg-gradient-to-br transition-all duration-700',
                ORB_GRADIENT[callState], ORB_GLOW[callState],
                callState === 'speaking' ? 'scale-105' : callState === 'idle' ? 'scale-95' : 'scale-100',
              )}>
                <div className="absolute inset-2 rounded-full bg-white/5" />
                <span className="text-4xl select-none relative z-10">{ORB_ICON[callState]}</span>
              </div>
            </div>

            <div className="text-center space-y-1">
              <p className="text-white/90 text-lg font-bold">Aria</p>
              <p className={clsx('text-[10px] font-semibold uppercase tracking-widest', STATE_COLOR[callState])}>
                {STATE_LABEL[callState]}
              </p>
            </div>

            {partialTranscript && (
              <div className="px-4 py-2 rounded-xl bg-white/6 border border-white/8 max-w-full text-center">
                <p className="text-white/50 text-xs italic truncate">"{partialTranscript}"</p>
              </div>
            )}

            {callState === 'thinking' && !partialTranscript && (
              <div className="flex flex-col items-center gap-2">
                <div className="flex gap-1.5">
                  {[0, 1, 2].map(i => (
                    <div key={i} className="w-2 h-2 rounded-full bg-amber-400/60 animate-bounce"
                      style={{ animationDelay: `${i * 0.15}s` }} />
                  ))}
                </div>
                <p className="text-white/30 text-[10px]">Preparing answer… (may take 10–20 sec)</p>
              </div>
            )}

            {callState === 'error' && errorRef.current && (
              <div className="px-4 py-2 rounded-xl bg-red-500/10 border border-red-500/20 max-w-full text-center">
                <p className="text-red-300 text-xs">{errorRef.current}</p>
              </div>
            )}

            {studentVoiceText && (
              <div className="px-4 py-2.5 rounded-xl bg-white/8 border border-white/12 max-w-full text-center flex-shrink-0">
                <p className="text-white/40 text-[9px] uppercase tracking-wider mb-1">You said</p>
                <p className="text-white/85 text-sm leading-snug">"{studentVoiceText}"</p>
              </div>
            )}
          </div>

          <div className="flex flex-col items-center gap-3 px-4 pb-6 flex-shrink-0">
            <p className="text-white/20 text-[10px] text-center">
              {callState === 'speaking' ? 'Talk to interrupt' : callState === 'ready' || callState === 'listening' ? 'Ask anything — I’ll use the whiteboard' : ''}
            </p>
            <button
              onClick={handleHangUp}
              className="w-14 h-14 rounded-full flex items-center justify-center bg-red-600 hover:bg-red-500 active:scale-90 transition-all shadow-xl shadow-red-900/50"
              title="End call"
            >
              <PhoneOff size={24} className="text-white" />
            </button>
            <p className="text-white/18 text-[9px] uppercase tracking-widest">End call</p>
          </div>
        </div>

        {/* ─── RIGHT: Whiteboard (always visible from call start) ───────── */}
        <div className="flex flex-col flex-1 min-w-0 overflow-hidden">
          <div className="flex items-center justify-between px-4 pt-5 pb-2 flex-shrink-0">
            <div className="flex items-center gap-2">
              <span className="text-white/25 text-[9px] font-black uppercase tracking-[0.3em]">Whiteboard</span>
              {isActive && (
                <div className="flex items-center gap-1.5">
                  <span className="w-1.5 h-1.5 rounded-full bg-red-500 animate-pulse" />
                  <span className="text-red-400/60 text-[9px] font-black uppercase tracking-widest">Live</span>
                </div>
              )}
            </div>
          </div>

          <div
            className="flex-1 mx-3 mb-4 rounded-2xl overflow-hidden border border-white/8 min-h-0 flex flex-col"
            style={{ background: 'rgba(255,255,255,0.02)', backdropFilter: 'blur(8px)' }}
          >
            {whiteboard ? (
              <WhiteboardPanel
                script={whiteboard}
                currentStep={currentStep}
                onClose={clearWhiteboard}
              />
            ) : (
              <div className="flex-1 flex flex-col items-center justify-center gap-4 p-8 text-center min-h-0">
                <div className="w-16 h-16 rounded-2xl border border-white/10 flex items-center justify-center bg-white/5">
                  <span className="text-3xl text-white/20">📋</span>
                </div>
                <p className="text-white/50 text-sm font-medium max-w-[240px]">
                  Ask me any science question — I’ll explain it here on the whiteboard as I speak.
                </p>
                <p className="text-white/25 text-xs">
                  e.g. “Explain how the heart works” or “What is photosynthesis?”
                </p>
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}


