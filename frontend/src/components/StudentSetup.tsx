'use client';
import { useState } from 'react';
import { api } from '@/lib/api';
import { Student, GradeLevel } from '@/types';
import { BookOpen, Loader2, Mail, Lock, User, Globe, ChevronDown, Check, Eye, EyeOff } from 'lucide-react';
import clsx from 'clsx';

interface Props {
  onStudentCreated: (student: Student, sessionId: string) => void;
}

const GRADE_LEVELS: { value: GradeLevel; label: string; desc: string }[] = [
  { value: 'elementary', label: 'Elementary', desc: 'Grades 1–5' },
  { value: 'middle_school', label: 'Middle School', desc: 'Grades 6–8' },
  { value: 'high_school', label: 'High School', desc: 'Grades 9–12' },
  { value: 'college', label: 'College', desc: 'University' },
];

const LANGUAGES = [
  { value: 'en', label: 'English' },
  { value: 'hi', label: 'Hindi' },
  { value: 'es', label: 'Spanish' },
  { value: 'fr', label: 'French' },
  { value: 'ar', label: 'Arabic' },
];

const LANGUAGE_ICONS: Record<string, string> = {
  en: '🇺🇸', hi: '🇮🇳', es: '🇪🇸', fr: '🇫🇷', ar: '🇸🇦',
};

export default function Auth({ onStudentCreated }: Props) {
  const [mode, setMode] = useState<'login' | 'signup'>('login');
  const [showPassword, setShowPassword] = useState(false);
  const [showLangMenu, setShowLangMenu] = useState(false);
  const [form, setForm] = useState({
    name: '', email: '', password: '',
    grade_level: 'middle_school' as GradeLevel,
    language: 'en'
  });
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!form.email || !form.password) { setError('Please fill in all required fields'); return; }
    if (mode === 'signup' && !form.name) { setError('Please enter your name'); return; }

    setLoading(true);
    setError('');
    try {
      let student: Student;
      if (mode === 'signup') {
        student = await api.signup(form);
      } else {
        student = await api.login({ email: form.email, password: form.password });
      }
      const session = await api.createSession(student.id);
      onStudentCreated(student, session.session_id);
    } catch (err: any) {
      setError(err.message || 'Authentication failed. Please check your credentials.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-gradient-to-br from-blue-50 via-white to-indigo-50 dark:from-slate-950 dark:via-slate-900 dark:to-slate-950 flex items-center justify-center p-4 transition-colors">
      <div className="bg-white dark:bg-slate-900 rounded-[2.5rem] shadow-2xl border border-gray-100 dark:border-slate-800 p-8 w-full max-w-lg relative overflow-hidden transition-colors">
        <div className="absolute -top-24 -right-24 w-48 h-48 bg-blue-100/50 dark:bg-blue-900/20 rounded-full blur-3xl" />
        <div className="absolute -bottom-24 -left-24 w-48 h-48 bg-indigo-100/50 dark:bg-indigo-900/20 rounded-full blur-3xl" />

        <div className="relative">
          <div className="text-center mb-8">
            <div className="w-16 h-16 bg-blue-600 rounded-2xl flex items-center justify-center mx-auto mb-4 shadow-xl shadow-blue-200 dark:shadow-none transition-transform hover:scale-105 active:scale-95 duration-300">
              <BookOpen size={32} className="text-white" />
            </div>
            <h1 className="text-3xl font-extrabold text-gray-900 dark:text-white tracking-tight">
              {mode === 'login' ? 'Welcome Back!' : 'Start Learning'}
            </h1>
            <p className="text-gray-500 dark:text-slate-400 mt-2 text-sm italic">
              {mode === 'login' ? 'Continue your journey with Aria' : 'Your personal AI Science Tutor is waiting'}
            </p>
          </div>

          {error && (
            <div className="mb-6 bg-red-50 dark:bg-red-950/30 border border-red-100 dark:border-red-900/50 rounded-2xl px-4 py-3 text-sm text-red-600 dark:text-red-400 animate-in fade-in slide-in-from-top-1">
              {error}
            </div>
          )}

          <form onSubmit={handleSubmit} className="space-y-4">
            {mode === 'signup' && (
              <div className="space-y-1.5">
                <label className="text-[10px] font-bold text-gray-400 dark:text-slate-500 uppercase tracking-[0.2em] ml-1">Full Name</label>
                <div className="relative group">
                  <User className="absolute left-4 top-1/2 -translate-y-1/2 text-gray-400 group-focus-within:text-blue-500 transition-colors" size={18} />
                  <input
                    type="text" required value={form.name}
                    onChange={e => setForm({ ...form, name: e.target.value })}
                    placeholder="e.g. Alex Johnson"
                    className="w-full bg-gray-50 dark:bg-slate-800/50 border border-gray-100 dark:border-slate-700 rounded-2xl pl-12 pr-4 py-3.5 text-sm dark:text-white focus:outline-none focus:ring-4 focus:ring-blue-100 dark:focus:ring-blue-900/20 focus:bg-white dark:focus:bg-slate-800 focus:border-blue-400 transition-all font-medium"
                  />
                </div>
              </div>
            )}

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div className="space-y-1.5">
                <label className="text-[10px] font-bold text-gray-400 dark:text-slate-500 uppercase tracking-[0.2em] ml-1">Email Address</label>
                <div className="relative group">
                  <Mail className="absolute left-4 top-1/2 -translate-y-1/2 text-gray-400 group-focus-within:text-blue-500 transition-colors" size={18} />
                  <input
                    type="email" required value={form.email}
                    onChange={e => setForm({ ...form, email: e.target.value })}
                    placeholder="student@school.com"
                    className="w-full bg-gray-50 dark:bg-slate-800/50 border border-gray-100 dark:border-slate-700 rounded-2xl pl-12 pr-4 py-3.5 text-sm dark:text-white focus:outline-none focus:ring-4 focus:ring-blue-100 dark:focus:ring-blue-900/20 focus:bg-white dark:focus:bg-slate-800 focus:border-blue-400 transition-all font-medium"
                  />
                </div>
              </div>

              <div className="space-y-1.5">
                <label className="text-[10px] font-bold text-gray-400 dark:text-slate-500 uppercase tracking-[0.2em] ml-1">Password</label>
                <div className="relative group">
                  <Lock className="absolute left-4 top-1/2 -translate-y-1/2 text-gray-400 group-focus-within:text-blue-500 transition-colors" size={18} />
                  <input
                    type={showPassword ? "text" : "password"}
                    required value={form.password}
                    onChange={e => setForm({ ...form, password: e.target.value })}
                    placeholder="••••••••"
                    className="w-full bg-gray-50 dark:bg-slate-800/50 border border-gray-100 dark:border-slate-700 rounded-2xl pl-12 pr-12 py-3.5 text-sm dark:text-white focus:outline-none focus:ring-4 focus:ring-blue-100 dark:focus:ring-blue-900/20 focus:bg-white dark:focus:bg-slate-800 focus:border-blue-400 transition-all font-medium"
                  />
                  <button
                    type="button"
                    onClick={() => setShowPassword(!showPassword)}
                    className="absolute right-4 top-1/2 -translate-y-1/2 text-gray-300 hover:text-blue-500 transition-colors"
                  >
                    {showPassword ? <EyeOff size={18} /> : <Eye size={18} />}
                  </button>
                </div>
              </div>
            </div>

            {mode === 'signup' && (
              <>
                <div className="space-y-1.5 pt-2">
                  <label className="text-[10px] font-bold text-gray-400 dark:text-slate-500 uppercase tracking-[0.2em] ml-1">Grade Level</label>
                  <div className="grid grid-cols-2 gap-2">
                    {GRADE_LEVELS.map(g => (
                      <button
                        key={g.value} type="button"
                        onClick={() => setForm({ ...form, grade_level: g.value })}
                        className={clsx(
                          'p-3 rounded-2xl border-2 text-left transition-all',
                          form.grade_level === g.value
                            ? 'border-blue-500 bg-blue-50 dark:bg-blue-900/20 text-blue-700 dark:text-blue-400 shadow-sm'
                            : 'border-transparent bg-gray-50 dark:bg-slate-800/50 hover:border-gray-200 dark:hover:border-slate-600 text-gray-600 dark:text-slate-400'
                        )}
                      >
                        <div className="font-bold text-sm">{g.label}</div>
                        <div className="text-[10px] opacity-70">{g.desc}</div>
                      </button>
                    ))}
                  </div>
                </div>

                <div className="space-y-1.5 pt-2 relative">
                  <label className="text-[10px] font-bold text-gray-400 dark:text-slate-500 uppercase tracking-[0.2em] ml-1">Learning Language</label>
                  <button
                    type="button"
                    onClick={() => setShowLangMenu(!showLangMenu)}
                    className="w-full bg-gray-50 dark:bg-slate-800/50 border border-gray-100 dark:border-slate-700 rounded-2xl px-4 py-3.5 text-sm dark:text-white flex items-center justify-between hover:bg-gray-100 dark:hover:bg-slate-800 transition-all focus:ring-4 focus:ring-blue-100 dark:focus:ring-blue-900/20"
                  >
                    <div className="flex items-center gap-3">
                      <span className="text-lg">{LANGUAGE_ICONS[form.language]}</span>
                      <span className="font-bold">{LANGUAGES.find(l => l.value === form.language)?.label}</span>
                    </div>
                    <ChevronDown size={18} className={clsx("transition-transform duration-200", showLangMenu && "rotate-180")} />
                  </button>

                  {showLangMenu && (
                    <>
                      <div className="fixed inset-0 z-10" onClick={() => setShowLangMenu(false)} />
                      <div className="absolute left-0 right-0 bottom-full mb-2 bg-white dark:bg-slate-800 border border-gray-100 dark:border-slate-700 rounded-2xl shadow-2xl overflow-hidden z-20 animate-in fade-in zoom-in slide-in-from-bottom-2 duration-200">
                        {LANGUAGES.map(l => (
                          <button
                            key={l.value} type="button"
                            onClick={() => { setForm({ ...form, language: l.value as any }); setShowLangMenu(false); }}
                            className="w-full px-4 py-3 text-sm text-left flex items-center justify-between hover:bg-blue-50 dark:hover:bg-slate-700/50 transition-colors group"
                          >
                            <div className="flex items-center gap-3">
                              <span className="text-lg">{LANGUAGE_ICONS[l.value]}</span>
                              <span className={clsx("font-bold", form.language === l.value ? "text-blue-600 dark:text-blue-400" : "text-gray-700 dark:text-slate-300")}>{l.label}</span>
                            </div>
                            {form.language === l.value && <Check size={16} className="text-blue-500" />}
                          </button>
                        ))}
                      </div>
                    </>
                  )}
                </div>
              </>
            )}

            <button
              type="submit" disabled={loading}
              className="w-full bg-blue-600 hover:bg-blue-700 text-white font-bold py-4 px-6 rounded-2xl transition-all flex items-center justify-center gap-2 disabled:opacity-60 shadow-xl shadow-blue-100 dark:shadow-none mt-4 active:scale-[0.98]"
            >
              {loading ? <Loader2 size={18} className="animate-spin" /> : null}
              {loading ? 'Authenticating...' : mode === 'login' ? 'Sign In' : 'Create My Account'}
            </button>
          </form>

          <div className="mt-8 text-center">
            <div className="text-sm font-medium text-gray-500 dark:text-slate-400">
              {mode === 'login' ? "New to Aria? " : "Already have an account? "}
              <button
                type="button"
                onClick={() => { setMode(mode === 'login' ? 'signup' : 'login'); setError(''); }}
                className="text-blue-600 dark:text-blue-400 hover:underline font-bold transition-all decoration-2 underline-offset-4"
              >
                {mode === 'login' ? 'Create an account' : 'Sign in'}
              </button>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
