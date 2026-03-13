'use client';
import { useState } from 'react';
import { api } from '@/lib/api';
import { FileText, Loader2, RotateCcw } from 'lucide-react';

interface Props {
  sessionId: string;
  studentId: string;
  studentName: string;
  onNewSession: () => void;
}

export default function SessionReport({ sessionId, studentId, studentName, onNewSession }: Props) {
  const [summary, setSummary] = useState('');
  const [loading, setLoading] = useState(false);
  const [ended, setEnded] = useState(false);

  const handleEndSession = async () => {
    setLoading(true);
    try {
      const result = await api.endSession(sessionId, studentId);
      setSummary(result.summary);
      setEnded(true);
    } catch (err) {
      setSummary('Session ended.');
      setEnded(true);
    } finally {
      setLoading(false);
    }
  };

  if (!ended) {
    return (
      <button
        onClick={handleEndSession}
        disabled={loading}
        className="flex items-center gap-2 text-xs text-gray-500 hover:text-gray-700 px-3 py-1.5 rounded-lg hover:bg-gray-100 transition-colors"
      >
        {loading ? <Loader2 size={13} className="animate-spin" /> : <FileText size={13} />}
        End Session
      </button>
    );
  }

  return (
    <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50 p-4">
      <div className="bg-white rounded-3xl shadow-2xl p-6 max-w-md w-full">
        <div className="flex items-center gap-3 mb-4">
          <div className="w-10 h-10 bg-blue-600 rounded-xl flex items-center justify-center">
            <FileText size={20} className="text-white" />
          </div>
          <div>
            <h2 className="font-bold text-gray-900">Session Complete!</h2>
            <p className="text-xs text-gray-500">Great work, {studentName}!</p>
          </div>
        </div>

        {summary && (
          <div className="bg-gray-50 rounded-2xl p-4 mb-5 text-sm text-gray-700 leading-relaxed">
            <strong className="block text-xs text-gray-500 uppercase tracking-wide mb-1">Session Summary</strong>
            {summary}
          </div>
        )}

        <button
          onClick={onNewSession}
          className="w-full bg-blue-600 hover:bg-blue-700 text-white font-semibold py-3 rounded-xl flex items-center justify-center gap-2 transition-colors"
        >
          <RotateCcw size={16} />
          Start New Session
        </button>
      </div>
    </div>
  );
}
