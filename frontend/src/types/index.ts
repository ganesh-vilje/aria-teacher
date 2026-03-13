// FILE: frontend/src/types/index.ts
export type GradeLevel = 'elementary' | 'middle_school' | 'high_school' | 'college';
export type Intent = 'explain' | 'quiz' | 'clarify' | 'check_answer' | 'off_topic' | 'greeting' | 'session_recap';
export type Emotion = 'neutral' | 'confused' | 'frustrated' | 'excited' | 'bored';

export interface Student {
  id: string;
  name: string;
  // FIX: email is optional — students created without auth won't have one
  email?: string;
  grade_level: GradeLevel;
  language: string;
  created_at: string;
}

export interface StudentProfile {
  student_id: string;
  name: string;
  grade_level: GradeLevel;
  language: string;
  weak_topics: string[];
  strong_topics: string[];
  recent_topics: string[];
  total_sessions: number;
  total_quiz_correct: number;
  total_quiz_attempted: number;
}

export interface Message {
  id: string;
  role: 'student' | 'assistant';
  content: string;
  intent?: Intent;
  emotion?: Emotion;
  timestamp: Date;
  isLoading?: boolean;
  quizQuestion?: string;
}

export interface ChatResponse {
  response: string;
  intent: Intent;
  topic: string;
  emotion: Emotion;
  confusion_detected: boolean;
  quiz_question: string;
  session_id: string;
}

export interface SessionState {
  sessionId: string;
  studentId: string;
  student: Student | null;
  pendingQuizQuestion: string;
  currentTopic: string;
  currentEmotion: Emotion;
}