'use client';
import { useState, useRef, useEffect, useCallback } from 'react';
import { api } from '@/lib/api';
import { Student, StudentProfile, SessionState, Emotion, Message } from '@/types';
import { useChat } from '@/hooks/useChat';
import MessageBubble from '@/components/MessageBubble';
import VoiceRecorder from '@/components/VoiceRecorder';
import VoiceMode from '../components/VoiceMode';
import Auth from '@/components/StudentSetup';
import StudentProfilePanel from '@/components/StudentProfilePanel';
import SessionReport from '@/components/SessionReport';
import {
  Send, User, BookOpen, Sparkles, RefreshCw,
  ChevronRight, Lightbulb, LogOut, History, Plus, Menu, Trash2, Sun, Moon, PanelLeftClose, PlusCircle, AlertCircle, X, PanelLeftOpen, Mic
} from 'lucide-react';
import clsx from 'clsx';

const SUGGESTED_QUESTIONS = [
  'What is mitochondria?',
  'Explain photosynthesis',
  "What are Newton's laws?",
  'What is the periodic table?',
  'Explain DNA and genetics',
  'What are acids and bases?',
];

const EMOTION_STATUS: Record<Emotion, { label: string; bg: string; text: string }> = {
  neutral: { label: '', bg: '', text: '' },
  confused: { label: '🤔 Sensing confusion — simplifying...', bg: 'bg-yellow-50 dark:bg-yellow-900/20', text: 'text-yellow-700 dark:text-yellow-400' },
  frustrated: { label: '💙 Taking it slower for you', bg: 'bg-blue-50 dark:bg-blue-900/20', text: 'text-blue-700 dark:text-blue-400' },
  excited: { label: '🤩 You\'re on a roll!', bg: 'bg-green-50 dark:bg-green-900/20', text: 'text-green-700 dark:text-green-400' },
  bored: { label: '⚡ Let\'s make this more interesting!', bg: 'bg-purple-50 dark:bg-purple-900/20', text: 'text-purple-700 dark:text-purple-400' },
};

export default function HomePage() {
  const [setupDone, setSetupDone] = useState(false);
  const [session, setSession] = useState<SessionState>({
    sessionId: '', studentId: '', student: null,
    pendingQuizQuestion: '', currentTopic: '', currentEmotion: 'neutral',
  });
  const [isMounted, setIsMounted] = useState(false);
  const [profile, setProfile] = useState<StudentProfile | null>(null);
  const [showProfile, setShowProfile] = useState(false);
  const [inputText, setInputText] = useState('');
  const [showSessionReport, setShowSessionReport] = useState(false);
  const [currentEmotion, setCurrentEmotion] = useState<Emotion>('neutral');
  const [pastSessions, setPastSessions] = useState<any[]>([]);
  const [showHistory, setShowHistory] = useState(true);
  const [darkMode, setDarkMode] = useState(false);
  const [showDeleteModal, setShowDeleteModal] = useState(false);
  const [sessionToDeleteId, setSessionToDeleteId] = useState<string | null>(null);
  const [voiceModeOpen, setVoiceModeOpen] = useState(false);

  const messagesEndRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  // Initialize theme
  useEffect(() => {
    const isDark = localStorage.getItem('aria_theme') === 'dark' ||
      (!localStorage.getItem('aria_theme') && window.matchMedia('(prefers-color-scheme: dark)').matches);
    setDarkMode(isDark);
  }, []);

  useEffect(() => {
    if (darkMode) {
      document.documentElement.classList.add('dark');
      localStorage.setItem('aria_theme', 'dark');
    } else {
      document.documentElement.classList.remove('dark');
      localStorage.setItem('aria_theme', 'light');
    }
  }, [darkMode]);

  const handleQuizQuestion = useCallback((q: string) => {
    setSession(prev => ({ ...prev, pendingQuizQuestion: q }));
  }, []);

  const {
    messages, isLoading, sendMessage, addMessage, addVoiceResponse,
    clearMessages, setPendingQuiz, setMessages
  } = useChat(session, handleQuizQuestion);

  // Persistence logic - safe to run on client
  useEffect(() => {
    setIsMounted(true);
    const savedStudent = localStorage.getItem('aria_student');
    const savedSessionId = localStorage.getItem('aria_session_id');
    if (savedStudent) {
      try {
        const student = JSON.parse(savedStudent);
        setSession(prev => ({
          ...prev,
          studentId: student.id,
          student,
          sessionId: savedSessionId || ''
        }));
        setSetupDone(true);
        fetchHistory();
        refreshProfile();
      } catch (e) {
        localStorage.removeItem('aria_student');
      }
    }
  }, []);

  useEffect(() => {
    if (session.studentId) {
      localStorage.setItem('aria_student', JSON.stringify(session.student));
      if (session.sessionId) {
        localStorage.setItem('aria_session_id', session.sessionId);
      }
      fetchHistory();
    }
  }, [session.studentId, session.sessionId]);

  const fetchHistory = async () => {
    if (!session.studentId) return;
    try {
      const history = await api.getStudentSessions(session.studentId);
      setPastSessions(history);
    } catch { }
  };

  const handleLogout = () => {
    localStorage.removeItem('aria_student');
    localStorage.removeItem('aria_session_id');
    setSetupDone(false);
    setSession({
      sessionId: '', studentId: '', student: null,
      pendingQuizQuestion: '', currentTopic: '', currentEmotion: 'neutral',
    });
    setPastSessions([]);
    clearMessages();
  };

  const handleAuthSuccess = async (student: Student, sessionId: string) => {
    const newSession: SessionState = {
      sessionId,
      studentId: student.id,
      student,
      pendingQuizQuestion: '',
      currentTopic: '',
      currentEmotion: 'neutral',
    };
    setSession(newSession);
    setSetupDone(true);
    refreshProfile();
  };

  const handleSwitchSession = async (sessId: string) => {
    if (sessId === session.sessionId) return;
    setIsLoadingMessages(true);
    try {
      const histData = await api.getSessionHistory(sessId);
      setSession(prev => ({ ...prev, sessionId: sessId, pendingQuizQuestion: '', currentTopic: '' }));
      const mapped = histData.messages.map((m, idx) => ({
        id: `hist-${idx}-${Date.now()}`,
        role: m.role as any,
        content: m.content,
        timestamp: new Date(),
      }));
      setMessages(mapped);
    } catch (err) {
      console.error("Failed to load session history", err);
    } finally {
      setIsLoadingMessages(false);
    }
  };

  const [isLoadingMessages, setIsLoadingMessages] = useState(false);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages]);

  const refreshProfile = async () => {
    if (!session.studentId) return;
    try {
      const p = await api.getStudentProfile(session.studentId);
      setProfile(p);
    } catch { }
  };

  const handleSend = async () => {
    const text = inputText.trim();
    if (!text || isLoading) return;
    setInputText('');

    const response = await sendMessage(text);
    if (response) {
      setCurrentEmotion(response.emotion as Emotion);
      setSession(prev => ({
        ...prev,
        currentTopic: response.topic || prev.currentTopic,
        pendingQuizQuestion: response.quiz_question || '',
        currentEmotion: response.emotion as Emotion,
      }));
      if (messages.length % 3 === 0) refreshProfile();
    }
  };

  const handleVoiceResponse = useCallback((data: {
    text: string; intent: string; topic: string; emotion: string; quiz_question: string
  }) => {
    addVoiceResponse(data.text, {
      intent: data.intent as any,
      emotion: data.emotion as Emotion,
      quizQuestion: data.quiz_question,
    });
    setCurrentEmotion(data.emotion as Emotion);
    if (data.quiz_question) {
      setSession(prev => ({ ...prev, pendingQuizQuestion: data.quiz_question }));
    }
  }, [addVoiceResponse]);

  const handleVoiceModeConversation = useCallback((studentText: string, ariaText: string, meta: any) => {
    // Sync voice mode conversation into the chat history
    addMessage({ role: 'student', content: studentText });
    addVoiceResponse(ariaText, {
      intent: meta.intent,
      emotion: meta.emotion as Emotion,
      quizQuestion: meta.quiz_question,
    });
    setCurrentEmotion(meta.emotion as Emotion);
    if (meta.topic) setSession(prev => ({ ...prev, currentTopic: meta.topic }));
    if (meta.quiz_question) setSession(prev => ({ ...prev, pendingQuizQuestion: meta.quiz_question }));
    if (meta.emotion) refreshProfile();
  }, [addMessage, addVoiceResponse]);

  const handleVoiceTranscript = useCallback((text: string) => {
    addMessage({ role: 'student', content: text });
  }, [addMessage]);

  const handleNewSession = async () => {
    if (!session.studentId) return;
    clearMessages();
    setShowSessionReport(false);
    setCurrentEmotion('neutral');
    try {
      const newSess = await api.createSession(session.studentId);
      setSession(prev => ({
        ...prev,
        sessionId: newSess.session_id,
        pendingQuizQuestion: '',
        currentTopic: '',
      }));
      await fetchHistory();
    } catch { }
  };

  const handleEndCurrentSession = async () => {
    if (!session.sessionId || !session.studentId) return;
    try {
      await api.endSession(session.sessionId, session.studentId);
      handleNewSession();
    } catch (err) { }
  };

  const handleDeleteSession = async (e: React.MouseEvent, sessId: string) => {
    e.stopPropagation();
    setSessionToDeleteId(sessId);
    setShowDeleteModal(true);
  };

  const confirmDelete = async () => {
    if (!sessionToDeleteId) return;
    try {
      await api.deleteSession(sessionToDeleteId);
      if (sessionToDeleteId === session.sessionId) {
        await handleNewSession();
      } else {
        await fetchHistory();
      }
    } catch (err) {
      console.error("Failed to delete session", err);
    } finally {
      setShowDeleteModal(false);
      setSessionToDeleteId(null);
    }
  };

  if (!isMounted) {
    return <div className="h-screen bg-slate-50 dark:bg-slate-950 transition-colors duration-300" />;
  }

  if (!setupDone) {
    return <Auth onStudentCreated={handleAuthSuccess} />;
  }

  const emotionStatus = EMOTION_STATUS[currentEmotion];

  return (
    <div className="h-screen flex bg-slate-50 dark:bg-slate-950 transition-colors duration-300 overflow-hidden text-slate-900 dark:text-slate-100 font-sans">
      {/* Sidebar — History */}
      <aside className={clsx(
        'transition-all duration-500 bg-white dark:bg-slate-900 border-r border-slate-200 dark:border-slate-800 flex flex-col shadow-2xl z-20',
        showHistory ? 'w-80' : 'w-0 border-none opacity-0 overflow-hidden'
      )}>
        <div className="p-6 border-b border-slate-100 dark:border-slate-800 flex items-center justify-between bg-white dark:bg-slate-900 sticky top-0 z-10">
          <h2 className="font-bold text-slate-800 dark:text-slate-200 flex items-center gap-3 text-xs uppercase tracking-[0.2em]">
            <History size={16} className="text-blue-600 dark:text-blue-400" />
            Recently Studied
          </h2>
          <button
            onClick={() => setShowHistory(false)}
            className="p-2 hover:bg-slate-100 dark:hover:bg-slate-800 text-slate-400 dark:text-slate-500 rounded-xl transition-all"
            title="Close Sidebar"
          >
            <PanelLeftClose size={20} />
          </button>
        </div>

        <div className="flex-1 overflow-y-auto p-4 space-y-2">
          <div className="pt-2 sticky bottom-0 bg-white dark:bg-slate-900 pb-2">
            <button
              onClick={handleNewSession}
              className="w-full flex items-center justify-center gap-3 p-4 rounded-[1.25rem] bg-blue-600 hover:bg-blue-700 text-white transition-all shadow-lg shadow-blue-200 dark:shadow-none font-bold text-sm group"
            >
              <PlusCircle size={20} className="transition-transform group-hover:rotate-90 duration-300" />
              New Adventure
            </button>
          </div>
          {pastSessions.map((s) => (
            <div key={s.id} className="relative group/item">
              <button
                onClick={() => handleSwitchSession(s.id)}
                className={clsx(
                  'w-full text-left p-4 pr-12 rounded-[1.25rem] transition-all duration-300 border-2',
                  session.sessionId === s.id
                    ? 'bg-blue-50/50 dark:bg-blue-900/20 border-blue-200/50 dark:border-blue-900/50 shadow-sm'
                    : 'hover:bg-slate-50 dark:hover:bg-slate-800/50 border-transparent'
                )}
              >
                <p className={clsx(
                  'text-sm font-bold line-clamp-1 mb-1',
                  session.sessionId === s.id ? 'text-blue-700 dark:text-blue-300' : 'text-slate-700 dark:text-slate-300'
                )}>
                  {s.first_query || 'Exploring Science...'}
                </p>
                <div className="flex items-center gap-2">
                  <div className="w-1.5 h-1.5 rounded-full bg-blue-400 dark:bg-blue-500 opacity-50" />
                  <p className="text-[10px] font-bold text-slate-400 dark:text-slate-500 uppercase tracking-wider">
                    {new Date(s.created_at).toLocaleDateString([], { month: 'short', day: 'numeric' })}
                  </p>
                </div>
              </button>
              <button
                onClick={(e) => handleDeleteSession(e, s.id)}
                className="absolute right-3 top-1/2 -translate-y-1/2 p-2 text-slate-300 dark:text-slate-600 hover:text-red-500 dark:hover:text-red-400 hover:bg-red-50 dark:hover:bg-red-900/20 rounded-xl opacity-0 group-hover/item:opacity-100 transition-all duration-200"
                title="Delete Session"
              >
                <Trash2 size={14} />
              </button>
            </div>
          ))}
          {pastSessions.length === 0 && (
            <div className="py-12 text-center opacity-40 italic flex flex-col items-center gap-3">
              <BookOpen size={32} className="text-slate-300 dark:text-slate-700" />
              <p className="text-xs text-slate-400 dark:text-slate-500 font-medium">No previous adventures yet</p>
            </div>
          )}


        </div>

        <div className="p-4 border-t border-slate-100 dark:border-slate-800 bg-white/50 dark:bg-slate-900/50 backdrop-blur-sm">
          <button
            onClick={handleLogout}
            className="w-full flex items-center justify-center gap-3 text-sm text-slate-500 dark:text-slate-400 hover:text-red-600 dark:hover:text-red-400 hover:bg-red-50 dark:hover:bg-red-900/20 p-3 rounded-[1rem] transition-all duration-300 font-bold"
          >
            <LogOut size={18} />
            Sign Out
          </button>
        </div>
      </aside>

      {/* Main chat area */}
      <main className="flex-1 flex flex-col min-w-0 relative bg-white dark:bg-slate-950 transition-colors duration-300">
        {/* Header */}
        <header className="h-22 py-5 px-8 bg-white/80 dark:bg-slate-900/80 backdrop-blur-xl border-b border-slate-100 dark:border-slate-800 flex items-center justify-between sticky top-0 z-30 transition-all shadow-sm">
          <div className="flex items-center gap-4">
            {!showHistory && (
              <button
                onClick={() => setShowHistory(true)}
                className="p-2.5 hover:bg-slate-100 dark:hover:bg-slate-800 rounded-xl text-blue-600 dark:text-blue-400 transition-all border border-transparent active:scale-95 animate-in slide-in-from-left duration-300"
                title="Open Sidebar"
              >
                <PanelLeftOpen size={22} className="animate-pulse" />
              </button>
            )}

            <div className="flex items-center gap-3">
              <div className="w-10 h-10 bg-gradient-to-tr from-blue-600 to-indigo-600 rounded-[1rem] flex items-center justify-center shadow-lg shadow-blue-200 dark:shadow-none rotate-3 transition-transform hover:rotate-0">
                <Sparkles size={20} className="text-white animate-pulse" />
              </div>
              <div className="hidden sm:block">
                <h1 className="font-black text-slate-900 dark:text-white text-lg tracking-tight leading-none mb-0.5">Aria</h1>
                <div className="flex items-center gap-1.5">
                  <div className="w-1.5 h-1.5 rounded-full bg-green-500 animate-pulse" />
                  <p className="text-[10px] text-slate-400 dark:text-slate-500 uppercase font-black tracking-widest">AI Science Tutor</p>
                </div>
              </div>
            </div>
          </div>

          <div className="flex items-center gap-2 sm:gap-3">
            {/* Theme Toggle */}
            <button
              onClick={() => setDarkMode(!darkMode)}
              className="p-2.5 bg-slate-50 dark:bg-slate-800 text-slate-600 dark:text-slate-300 rounded-xl hover:scale-110 active:scale-90 transition-all border border-slate-100 dark:border-slate-700 shadow-sm"
              title={darkMode ? "Switch to Day Light" : "Switch to Night Mode"}
            >
              {darkMode ? <Sun size={18} className="text-amber-500" /> : <Moon size={18} className="text-blue-600" />}
            </button>

            {session.currentTopic && (
              <span className="hidden md:flex items-center gap-2 text-[10px] font-black uppercase tracking-[0.1em] bg-blue-50 dark:bg-blue-900/30 text-blue-600 dark:text-blue-400 px-4 py-2 rounded-full border border-blue-100 dark:border-blue-800 transition-all hover:bg-blue-100 dark:hover:bg-blue-900/50 cursor-default">
                <BookOpen size={12} /> {session.currentTopic}
              </span>
            )}

            <div className="relative">
              <button
                onClick={() => { setShowProfile(!showProfile); if (!showProfile) refreshProfile(); }}
                className={clsx(
                  "flex items-center gap-2 text-xs font-black px-4 py-2.5 rounded-xl transition-all border-2",
                  showProfile
                    ? "bg-blue-600 text-white border-blue-600 shadow-xl shadow-blue-200 dark:shadow-none"
                    : "text-slate-600 dark:text-slate-400 border-transparent hover:bg-slate-50 dark:hover:bg-slate-800"
                )}
              >
                <User size={16} />
                <span className="hidden sm:inline">Profile</span>
              </button>

              {/* Profile Popover */}
              {showProfile && profile && (
                <>
                  <div className="fixed inset-0 z-30" onClick={() => setShowProfile(false)} />
                  <div className="absolute right-0 mt-3 w-96 max-w-[90vw] bg-white dark:bg-slate-900 rounded-[2rem] shadow-[0_20px_50px_rgba(0,0,0,0.1)] dark:shadow-[0_20px_50px_rgba(0,0,0,0.3)] border border-slate-100 dark:border-slate-800 overflow-hidden z-40 animate-in fade-in zoom-in slide-in-from-top-4 duration-300 origin-top-right">
                    <StudentProfilePanel profile={profile} onClose={() => setShowProfile(false)} />
                  </div>
                </>
              )}
            </div>

            <button
              onClick={handleEndCurrentSession}
              className="hidden lg:flex items-center gap-2 text-xs font-black text-blue-600 dark:text-blue-400 hover:text-blue-700 dark:hover:text-blue-300 px-4 py-2.5 rounded-xl hover:bg-blue-50 dark:hover:bg-blue-900/30 transition-all border-2 border-transparent hover:border-blue-100 dark:hover:border-blue-900/50"
            >
              <RefreshCw size={16} className="group-hover:rotate-180 duration-500" />
              <span>End Session</span>
            </button>
          </div>
        </header>

        {/* Emotion status bar */}
        {currentEmotion !== 'neutral' && emotionStatus.label && (
          <div className={clsx(
            'px-6 py-2 text-[11px] font-black uppercase tracking-wider flex items-center gap-3 transition-all border-b animate-in slide-in-from-top duration-500 shadow-sm',
            emotionStatus.bg, emotionStatus.text,
            currentEmotion === 'confused' ? 'border-yellow-200 dark:border-yellow-900/50' : 'border-blue-200 dark:border-blue-900/50'
          )}>
            <Lightbulb size={12} className="animate-pulse" />
            {emotionStatus.label}
          </div>
        )}

        {/* Messages */}
        <div className="flex-1 overflow-y-auto px-4 py-6 scroll-smooth bg-slate-50/50 dark:bg-slate-950">
          {isLoadingMessages ? (
            <div className="h-full flex items-center justify-center">
              <RefreshCw className="animate-spin text-blue-400" size={32} />
            </div>
          ) : (
            <div className="max-w-4xl mx-auto space-y-6">
              {messages.length === 0 && (
                <WelcomeScreen
                  name={session.student?.name || ''}
                  onSuggestion={(q) => { setInputText(q); inputRef.current?.focus(); }}
                />
              )}
              {messages.map(msg => (
                <MessageBubble key={msg.id} message={msg} />
              ))}
              <div ref={messagesEndRef} className="h-4" />
            </div>
          )}
        </div>

        {/* Quiz reminder */}
        {session.pendingQuizQuestion && (
          <div className="max-w-4xl mx-auto w-full px-4 mb-4">
            <div className="px-6 py-4 bg-amber-50 dark:bg-amber-950/20 border border-amber-200 dark:border-amber-900/50 rounded-[1.5rem] text-sm text-amber-800 dark:text-amber-300 flex gap-4 items-center shadow-lg shadow-amber-900/5 animate-in slide-in-from-bottom-4">
              <div className="w-10 h-10 bg-amber-200 dark:bg-amber-900/40 rounded-full flex items-center justify-center flex-shrink-0">
                <span className="text-xl">🧪</span>
              </div>
              <div className="flex-1">
                <p className="text-[10px] font-black text-amber-600 dark:text-amber-500 uppercase tracking-widest mb-1">Active Quiz Task</p>
                <p className="leading-tight font-bold text-base">{session.pendingQuizQuestion}</p>
              </div>
            </div>
          </div>
        )}

        {/* Input area */}
        <div className="bg-white dark:bg-slate-900 border-t border-slate-100 dark:border-slate-800 px-4 py-6 lg:px-8 shadow-[0_-10px_40px_rgba(0,0,0,0.02)] transition-colors">
          <div className="max-w-4xl mx-auto flex items-center gap-4 bg-slate-50 dark:bg-slate-800/50 rounded-[2rem] px-5 py-4 border-2 border-slate-100 dark:border-slate-700 focus-within:border-blue-400 dark:focus-within:border-blue-500 focus-within:ring-8 focus-within:ring-blue-100 dark:focus-within:ring-blue-900/20 focus-within:bg-white dark:focus-within:bg-slate-800 transition-all">
            <input
              ref={inputRef}
              type="text"
              value={inputText}
              onChange={e => setInputText(e.target.value)}
              onKeyDown={e => e.key === 'Enter' && !e.shiftKey && handleSend()}
              placeholder={session.pendingQuizQuestion ? "Answer Aria\'s question..." : 'Ask Aria anything about science...'}
              className="flex-1 bg-transparent text-sm text-slate-800 dark:text-slate-200 placeholder-slate-400 outline-none font-medium"
              disabled={isLoading}
            />

            {/* Voice Mode launch button */}
            <button
              onClick={() => setVoiceModeOpen(true)}
              disabled={!session.sessionId || !session.studentId}
              title="Switch to Voice Mode — speak with Aria naturally"
              className="flex items-center gap-2 px-4 py-2.5 bg-gradient-to-r from-violet-600 to-blue-600 hover:from-violet-500 hover:to-blue-500 text-white rounded-2xl font-bold text-xs uppercase tracking-wider transition-all shadow-lg shadow-violet-200 dark:shadow-none hover:scale-105 active:scale-95 disabled:opacity-30 disabled:cursor-not-allowed whitespace-nowrap"
            >
              <Mic size={16} />
              <span className="hidden sm:inline">Voice Mode</span>
            </button>

            <button
              onClick={handleSend}
              disabled={!inputText.trim() || isLoading}
              className="w-12 h-12 bg-blue-600 hover:bg-blue-700 text-white rounded-2xl flex items-center justify-center transition-all shadow-xl shadow-blue-200 dark:shadow-none hover:scale-110 active:scale-95 disabled:opacity-30"
            >
              <Send size={20} />
            </button>
          </div>
          <div className="flex justify-center gap-6 text-[10px] text-slate-400 dark:text-slate-500 mt-4 font-black uppercase tracking-[0.2em]">
            <span className="hover:text-blue-500 transition-colors cursor-default">Biology</span>
            <span className="w-1 h-1 bg-slate-200 dark:bg-slate-700 rounded-full my-auto" />
            <span className="hover:text-indigo-500 transition-colors cursor-default">Chemistry</span>
            <span className="w-1 h-1 bg-slate-200 dark:bg-slate-700 rounded-full my-auto" />
            <span className="hover:text-purple-500 transition-colors cursor-default">Physics</span>
          </div>
        </div>
      </main>

      {/* Full-duplex Voice Mode overlay */}
      {voiceModeOpen && session.sessionId && session.studentId && (
        <VoiceMode
          sessionId={session.sessionId}
          studentId={session.studentId}
          studentName={session.student?.name || 'Student'}
          onClose={() => setVoiceModeOpen(false)}
          onSessionSync={(meta) => {
            // Sync session state (topic, quiz, emotion) WITHOUT adding chat messages
            if (meta.topic) setSession(prev => ({ ...prev, currentTopic: meta.topic }));
            if (meta.quiz_question) setSession(prev => ({ ...prev, pendingQuizQuestion: meta.quiz_question }));
            if (meta.emotion) setCurrentEmotion(meta.emotion as Emotion);
          }}
        />
      )}

      {/* Delete Confirmation Modal */}
      {showDeleteModal && (
        <div className="fixed inset-0 z-[100] flex items-center justify-center p-4 min-h-screen">
          <div
            className="absolute inset-0 bg-slate-900/40 backdrop-blur-md animate-in fade-in duration-300"
            onClick={() => setShowDeleteModal(false)}
          />
          <div className="relative bg-white dark:bg-slate-900 rounded-[2.5rem] shadow-2xl border border-slate-100 dark:border-slate-800 p-8 w-full max-w-sm animate-in zoom-in slide-in-from-bottom-4 duration-300">
            <button
              onClick={() => setShowDeleteModal(false)}
              className="absolute right-6 top-6 p-2 text-slate-400 hover:text-slate-600 dark:hover:text-slate-200 bg-slate-50 dark:bg-slate-800 rounded-xl transition-all"
            >
              <X size={18} />
            </button>

            <div className="flex flex-col items-center text-center">
              <div className="w-16 h-16 bg-red-50 dark:bg-red-900/20 text-red-600 dark:text-red-400 rounded-3xl flex items-center justify-center mb-6 shadow-xl shadow-red-100 dark:shadow-none">
                <AlertCircle size={32} />
              </div>

              <h3 className="text-xl font-black text-slate-900 dark:text-white mb-2 leading-tight">Delete Discovery?</h3>
              <p className="text-sm text-slate-500 dark:text-slate-400 font-medium mb-8 leading-relaxed">
                This adventure and all your earned knowledge points will be lost forever. Are you sure?
              </p>

              <div className="grid grid-cols-2 gap-3 w-full">
                <button
                  onClick={() => setShowDeleteModal(false)}
                  className="px-6 py-4 rounded-2xl text-sm font-black text-slate-500 dark:text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-800 transition-all border-2 border-transparent"
                >
                  Go Back
                </button>
                <button
                  onClick={confirmDelete}
                  className="px-6 py-4 bg-red-600 hover:bg-red-700 text-white rounded-2xl text-sm font-black transition-all shadow-xl shadow-red-200 dark:shadow-none active:scale-95"
                >
                  Confirm
                </button>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

function WelcomeScreen({ name, onSuggestion }: { name: string; onSuggestion: (q: string) => void }) {
  return (
    <div className="flex flex-col items-center justify-center py-12 px-6">
      <div className="w-20 h-20 bg-blue-600 rounded-[2rem] flex items-center justify-center mb-6 shadow-2xl shadow-blue-200 dark:shadow-none animate-bounce-slow">
        <Sparkles size={36} className="text-white" />
      </div>
      <h2 className="text-3xl font-black text-slate-900 dark:text-white mb-2 text-center tracking-tight">
        Ready for takeoff, {name}? 🚀
      </h2>
      <p className="text-base text-slate-500 dark:text-slate-400 mb-10 text-center max-w-sm font-medium">
        I'm Aria, your science co-pilot. Let's tackle Biology, Chemistry, or Physics together!
      </p>
      <div className="w-full max-w-md">
        <p className="text-[10px] font-black text-slate-400 dark:text-slate-600 uppercase tracking-[0.3em] mb-4 text-center">Suggested Topics</p>
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          {SUGGESTED_QUESTIONS.map((q: string) => (
            <button
              key={q}
              onClick={() => onSuggestion(q)}
              className="text-left px-5 py-4 bg-white dark:bg-slate-900 border border-slate-100 dark:border-slate-800 rounded-2xl text-sm font-bold text-slate-700 dark:text-slate-300 hover:border-blue-400 dark:hover:border-blue-500 hover:bg-blue-50 dark:hover:bg-blue-900/20 hover:text-blue-700 dark:hover:text-blue-300 transition-all flex items-center gap-3 group shadow-sm hover:shadow-md"
            >
              <div className="w-6 h-6 rounded-lg bg-slate-50 dark:bg-slate-800 flex items-center justify-center group-hover:bg-blue-100 dark:group-hover:bg-blue-800 transition-colors">
                <ChevronRight size={14} className="text-slate-300 dark:text-slate-600 group-hover:text-blue-600" />
              </div>
              <span className="">{q}</span>
            </button>
          ))}
        </div>
      </div>
    </div>
  );
}
