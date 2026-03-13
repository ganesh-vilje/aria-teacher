'use client';
import { StudentProfile } from '@/types';
import { Brain, TrendingUp, TrendingDown, Award, BookOpen } from 'lucide-react';
import clsx from 'clsx';

const GRADE_LABELS: Record<string, string> = {
  elementary: 'Elementary',
  middle_school: 'Middle School',
  high_school: 'High School',
  college: 'College',
};

interface Props {
  profile: StudentProfile;
  onClose: () => void;
}

export default function StudentProfilePanel({ profile, onClose }: Props) {
  const quizAccuracy = profile.total_quiz_attempted > 0
    ? Math.round((profile.total_quiz_correct / profile.total_quiz_attempted) * 100)
    : 0;

  return (
    <div className="h-full flex flex-col bg-white dark:bg-slate-900 transition-colors duration-300">
      <div className="flex items-center justify-between p-5 border-b border-slate-100 dark:border-slate-800">
        <h2 className="font-black text-slate-800 dark:text-slate-200 flex items-center gap-2 text-xs uppercase tracking-[0.2em]">
          <Brain size={16} className="text-blue-600 dark:text-blue-400" />
          Learning Profile
        </h2>
        <button onClick={onClose} className="p-1 px-2.5 bg-slate-50 dark:bg-slate-800 rounded-lg text-slate-400 hover:text-slate-600 dark:hover:text-slate-200 transition-all font-bold">×</button>
      </div>

      <div className="flex-1 overflow-y-auto p-6 space-y-6 custom-scrollbar">
        {/* Student info */}
        <div className="bg-gradient-to-br from-blue-600 to-indigo-700 dark:from-blue-700 dark:to-indigo-900 rounded-[1.5rem] p-5 text-white shadow-xl shadow-blue-200 dark:shadow-none">
          <div className="font-black text-2xl tracking-tight mb-0.5">{profile.name}</div>
          <div className="text-[10px] font-black uppercase tracking-widest opacity-80">{GRADE_LABELS[profile.grade_level]} Student</div>
        </div>

        {/* Stats */}
        <div className="grid grid-cols-3 gap-3">
          <StatCard icon={<BookOpen size={14} />} value={profile.total_sessions} label="Sessions" color="blue" />
          <StatCard icon={<Award size={14} />} value={`${quizAccuracy}%`} label="Accuracy" color="green" />
          <StatCard icon={<Brain size={14} />} value={profile.total_quiz_attempted} label="Quizzes" color="purple" />
        </div>

        {/* Strong topics */}
        {profile.strong_topics.length > 0 && (
          <TopicList
            title="Smashed It"
            topics={profile.strong_topics}
            icon={<TrendingUp size={13} className="text-green-600 dark:text-green-400" />}
            chipClass="bg-green-50 dark:bg-green-900/30 text-green-700 dark:text-green-400 border border-green-100 dark:border-green-900/50"
          />
        )}

        {/* Weak topics */}
        {profile.weak_topics.length > 0 && (
          <TopicList
            title="Needs Focus"
            topics={profile.weak_topics}
            icon={<TrendingDown size={13} className="text-orange-600 dark:text-orange-400" />}
            chipClass="bg-orange-50 dark:bg-orange-950/30 text-orange-700 dark:text-orange-400 border border-orange-100 dark:border-orange-900/50"
          />
        )}

        {/* Recent topics */}
        {profile.recent_topics.length > 0 && (
          <TopicList
            title="On the Radar"
            topics={profile.recent_topics}
            icon={<BookOpen size={13} className="text-blue-600 dark:text-blue-400" />}
            chipClass="bg-blue-50 dark:bg-blue-900/30 text-blue-700 dark:text-blue-400 border border-blue-100 dark:border-blue-900/50"
          />
        )}

        {profile.strong_topics.length === 0 && profile.weak_topics.length === 0 && (
          <div className="py-12 text-center flex flex-col items-center gap-3 opacity-40">
            <div className="w-12 h-12 bg-slate-50 dark:bg-slate-800 rounded-full flex items-center justify-center">
              <Brain size={20} className="text-slate-400 dark:text-slate-500" />
            </div>
            <p className="text-xs text-slate-500 font-bold uppercase tracking-wider">Empty Profile Engine</p>
            <p className="text-[10px] text-slate-400 max-w-[150px] leading-tight">Start asking questions to build your AI learning map!</p>
          </div>
        )}
      </div>
    </div>
  );
}

function StatCard({ icon, value, label, color }: { icon: React.ReactNode; value: string | number; label: string; color: string }) {
  const colors: Record<string, string> = {
    blue: 'bg-blue-50 dark:bg-blue-900/20 text-blue-700 dark:text-blue-400 border-blue-100 dark:border-blue-900/50',
    green: 'bg-green-50 dark:bg-green-900/20 text-green-700 dark:text-green-400 border-green-100 dark:border-green-900/50',
    purple: 'bg-purple-50 dark:bg-purple-900/20 text-purple-700 dark:text-purple-400 border-purple-100 dark:border-purple-900/50',
  };
  return (
    <div className={clsx('rounded-2xl p-4 text-center border-2 transition-all hover:scale-105 duration-300', colors[color])}>
      <div className="flex justify-center mb-1.5 opacity-80">{icon}</div>
      <div className="font-black text-xl tracking-tighter mb-0.5">{value}</div>
      <div className="text-[9px] font-black uppercase tracking-widest opacity-60">{label}</div>
    </div>
  );
}

function TopicList({ title, topics, icon, chipClass }: { title: string; topics: string[]; icon: React.ReactNode; chipClass: string }) {
  return (
    <div className="space-y-3">
      <div className="flex items-center gap-2 text-[10px] font-black text-slate-400 dark:text-slate-500 uppercase tracking-[0.25em]">
        {icon} {title}
      </div>
      <div className="flex flex-wrap gap-2">
        {topics.map(t => (
          <span key={t} className={clsx('px-3.5 py-1.5 rounded-xl text-xs font-bold capitalize transition-all hover:scale-105 duration-300 shadow-sm', chipClass)}>
            {t}
          </span>
        ))}
      </div>
    </div>
  );
}
