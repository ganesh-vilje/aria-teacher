'use client';
import { Message } from '@/types';
import { Bot, User, Brain } from 'lucide-react';
import clsx from 'clsx';

interface Props { message: Message; }

const EMOTION_EMOJI: Record<string, string> = {
  confused: '🤔',
  frustrated: '😤',
  excited: '🤩',
  bored: '😐',
  neutral: '',
};

export default function MessageBubble({ message }: Props) {
  const isAI = message.role === 'assistant';
  const emotion = message.emotion ? EMOTION_EMOJI[message.emotion] : '';

  return (
    <div className={clsx('flex gap-3 mb-6 animate-in fade-in slide-in-from-bottom-2 duration-300', isAI ? 'justify-start' : 'justify-end')}>
      {isAI && (
        <div className="flex-shrink-0 w-10 h-10 rounded-2xl bg-blue-600 dark:bg-blue-500 flex items-center justify-center shadow-lg shadow-blue-200 dark:shadow-none transition-transform hover:scale-110 active:scale-95">
          <Bot size={20} className="text-white" />
        </div>
      )}

      <div className={clsx('max-w-[80%] flex flex-col gap-1.5', isAI ? 'items-start' : 'items-end')}>
        {isAI && (
          <div className="flex items-center gap-2 ml-1">
            <span className="text-[10px] font-black uppercase tracking-widest text-slate-400 dark:text-slate-500">Aria {emotion}</span>
          </div>
        )}

        <div className={clsx(
          'px-5 py-4 rounded-[1.5rem] text-[15px] leading-relaxed shadow-sm transition-all',
          isAI
            ? 'bg-white dark:bg-slate-800 text-slate-800 dark:text-slate-200 border border-slate-100 dark:border-slate-700 rounded-tl-none font-medium'
            : 'bg-blue-600 dark:bg-blue-700 text-white rounded-tr-none font-bold',
          message.isLoading && 'animate-pulse'
        )}>
          {message.isLoading ? (
            <div className="flex gap-1.5 items-center py-1">
              <span className="w-2 h-2 bg-blue-400 dark:bg-blue-300 rounded-full animate-bounce" style={{ animationDelay: '0ms' }} />
              <span className="w-2 h-2 bg-blue-400 dark:bg-blue-300 rounded-full animate-bounce" style={{ animationDelay: '150ms' }} />
              <span className="w-2 h-2 bg-blue-400 dark:bg-blue-300 rounded-full animate-bounce" style={{ animationDelay: '300ms' }} />
            </div>
          ) : (
            <FormattedContent content={message.content} />
          )}
        </div>

        {message.quizQuestion && !message.isLoading && (
          <div className="mt-2 px-5 py-4 bg-amber-50 dark:bg-amber-950/20 border-2 border-amber-100 dark:border-amber-900/50 rounded-[1.25rem] text-[14px] text-amber-900 dark:text-amber-300 flex gap-4 items-start max-w-full shadow-sm animate-in zoom-in-95 duration-300">
            <div className="w-8 h-8 bg-amber-200 dark:bg-amber-900/40 rounded-full flex items-center justify-center flex-shrink-0">
              <Brain size={16} className="text-amber-700 dark:text-amber-400" />
            </div>
            <div className="flex-1">
              <p className="text-[10px] font-black text-amber-600 dark:text-amber-500 uppercase tracking-widest mb-1">Knowledge Check</p>
              <p className="font-bold leading-snug">{message.quizQuestion}</p>
            </div>
          </div>
        )}

        <span className="text-[10px] font-bold text-slate-300 dark:text-slate-600 uppercase tracking-tighter px-2">
          {message.timestamp.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}
        </span>
      </div>

      {!isAI && (
        <div className="flex-shrink-0 w-10 h-10 rounded-2xl bg-slate-200 dark:bg-slate-800 flex items-center justify-center shadow transition-transform hover:scale-110 active:scale-95">
          <User size={20} className="text-slate-600 dark:text-slate-400" />
        </div>
      )}
    </div>
  );
}

function FormattedContent({ content }: { content: string }) {
  const lines = content.split('\n');
  return (
    <div className="space-y-2">
      {lines.map((line, i) => {
        if (line.startsWith('🔹') || line.startsWith('✅') || line.startsWith('🌟') || line.startsWith('🧪')) {
          return <p key={i} className="font-black text-blue-600 dark:text-blue-400">{line}</p>;
        }
        if (line.startsWith('---')) {
          return <hr key={i} className="border-slate-100 dark:border-slate-700 my-3" />;
        }
        if (line.startsWith('**') && line.endsWith('**')) {
          return <p key={i} className="font-black mb-1">{line.replace(/\*\*/g, '')}</p>;
        }
        return line ? <p key={i} className="mb-0.5">{line}</p> : <div key={i} className="h-2" />;
      })}
    </div>
  );
}
