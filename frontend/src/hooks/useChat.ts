'use client';
import { useState, useCallback, useRef } from 'react';
import { api } from '@/lib/api';
import { Message, SessionState, ChatResponse, Emotion } from '@/types';

let msgCounter = 0;
const newId = () => `msg-${++msgCounter}-${Date.now()}`;

export function useChat(sessionState: SessionState, onQuizQuestion: (q: string) => void) {
  const [messages, setMessages] = useState<Message[]>([]);
  const [isLoading, setIsLoading] = useState(false);
  const pendingQuizRef = useRef<string>('');

  const addMessage = useCallback((msg: Omit<Message, 'id' | 'timestamp'>) => {
    const full: Message = { ...msg, id: newId(), timestamp: new Date() };
    setMessages(prev => [...prev, full]);
    return full.id;
  }, []);

  const updateMessage = useCallback((id: string, updates: Partial<Message>) => {
    setMessages(prev => prev.map(m => m.id === id ? { ...m, ...updates } : m));
  }, []);

  const sendMessage = useCallback(async (text: string) => {
    if (!text.trim() || isLoading) return;

    addMessage({ role: 'student', content: text });
    const loadingId = addMessage({ role: 'assistant', content: '', isLoading: true });
    setIsLoading(true);

    try {
      const response = await api.chat(
        sessionState.sessionId,
        sessionState.studentId,
        text,
        pendingQuizRef.current,
      );

      updateMessage(loadingId, {
        content: response.response,
        isLoading: false,
        intent: response.intent,
        emotion: response.emotion,
        quizQuestion: response.quiz_question,
      });

      if (response.quiz_question) {
        pendingQuizRef.current = response.quiz_question;
        onQuizQuestion(response.quiz_question);
      } else if (response.intent === 'check_answer') {
        pendingQuizRef.current = '';
      }

      return response;
    } catch (err: any) {
      updateMessage(loadingId, {
        content: `Sorry, I had a problem responding. Please try again. (${err.message})`,
        isLoading: false,
      });
    } finally {
      setIsLoading(false);
    }
  }, [sessionState, isLoading, addMessage, updateMessage, onQuizQuestion]);

  const addVoiceResponse = useCallback((text: string, metadata: Partial<Message>) => {
    addMessage({ role: 'assistant', content: text, ...metadata });
  }, [addMessage]);

  const clearMessages = useCallback(() => {
    setMessages([]);
    pendingQuizRef.current = '';
  }, []);

  return {
    messages,
    isLoading,
    pendingQuiz: pendingQuizRef.current,
    sendMessage,
    addMessage,
    addVoiceResponse,
    clearMessages,
    setPendingQuiz: (q: string) => { pendingQuizRef.current = q; },
    setMessages,
  };
}
