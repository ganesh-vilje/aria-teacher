import { Student, StudentProfile, ChatResponse, GradeLevel } from '@/types';

const API_URL = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000';

async function request<T>(path: string, options?: RequestInit): Promise<T> {
  const res = await fetch(`${API_URL}${path}`, {
    headers: { 'Content-Type': 'application/json' },
    ...options,
  });
  if (!res.ok) {
    const err = await res.text();
    throw new Error(`API Error ${res.status}: ${err}`);
  }
  return res.json();
}

export const api = {
  signup: (data: any) =>
    request<Student>(`/auth/signup`, {
      method: 'POST',
      body: JSON.stringify(data),
    }),

  login: (data: any) =>
    request<Student>(`/auth/login`, {
      method: 'POST',
      body: JSON.stringify(data),
    }),

  createStudent: (name: string, grade_level: GradeLevel, language = 'en') =>
    request<Student>('/student', {
      method: 'POST',
      body: JSON.stringify({ name, grade_level, language }),
    }),

  getStudentProfile: (studentId: string) =>
    request<StudentProfile>(`/student/${studentId}/profile`),

  getStudentSessions: (studentId: string) =>
    request<Array<{ id: string; summary: string; first_query: string; created_at: string; ended_at: string | null }>>(
      `/student/${studentId}/sessions`
    ),

  deleteSession: (sessionId: string) =>
    request<{ status: string }>(`/session/${sessionId}`, { method: 'DELETE' }),

  updateStudent: (studentId: string, name: string, grade_level: GradeLevel, language = 'en') =>
    request(`/student/${studentId}`, {
      method: 'PATCH',
      body: JSON.stringify({ name, grade_level, language }),
    }),

  createSession: (studentId: string) =>
    request<{ session_id: string; student_id: string; created_at: string }>('/session', {
      method: 'POST',
      body: JSON.stringify({ student_id: studentId }),
    }),

  getSessionHistory: (sessionId: string) =>
    request<{ session_id: string; messages: Array<{ role: string; content: string }> }>(
      `/session/${sessionId}/history`
    ),

  endSession: (sessionId: string, studentId: string) =>
    request<{ status: string; summary: string }>('/session/end', {
      method: 'POST',
      body: JSON.stringify({ session_id: sessionId, student_id: studentId }),
    }),

  chat: (sessionId: string, studentId: string, message: string, pendingQuizQuestion = '') =>
    request<ChatResponse>('/chat', {
      method: 'POST',
      body: JSON.stringify({
        session_id: sessionId,
        student_id: studentId,
        message,
        pending_quiz_question: pendingQuizQuestion,
      }),
    }),

  textToSpeech: async (text: string): Promise<Blob> => {
    const res = await fetch(`${API_URL}/tts`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ text }),
    });
    if (!res.ok) throw new Error('TTS failed');
    return res.blob();
  },

  health: () => request<{ status: string; openai: boolean; deepgram: boolean; pinecone: boolean }>('/health'),
};
