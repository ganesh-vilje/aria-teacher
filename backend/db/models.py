# FILE: backend/db/models.py
from sqlalchemy import Column, String, Integer, Float, Boolean, DateTime, Text, ForeignKey
from sqlalchemy.orm import declarative_base, relationship
from datetime import datetime
import uuid

Base = declarative_base()

def gen_uuid():
    return str(uuid.uuid4())

class Student(Base):
    __tablename__ = "students"
    id = Column(String, primary_key=True, default=gen_uuid)
    name = Column(String(100), nullable=False)
    # FIX: Added email and password_hash columns — required by auth endpoints in main.py
    email = Column(String(200), nullable=True, unique=True)
    password_hash = Column(String(200), nullable=True)
    grade_level = Column(String(50), default="middle_school")
    language = Column(String(20), default="en")
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    topics = relationship("StudentTopic", back_populates="student", cascade="all, delete-orphan")
    sessions = relationship("Session", back_populates="student", cascade="all, delete-orphan")
    quiz_results = relationship("QuizResult", back_populates="student", cascade="all, delete-orphan")

class StudentTopic(Base):
    __tablename__ = "student_topics"
    id = Column(String, primary_key=True, default=gen_uuid)
    student_id = Column(String, ForeignKey("students.id", ondelete="CASCADE"), nullable=False)
    topic = Column(String(200), nullable=False)
    subject = Column(String(100), default="science")
    score = Column(Float, default=0.5)
    times_seen = Column(Integer, default=1)
    last_seen = Column(DateTime, default=datetime.utcnow)
    student = relationship("Student", back_populates="topics")

class Session(Base):
    __tablename__ = "sessions"
    id = Column(String, primary_key=True, default=gen_uuid)
    student_id = Column(String, ForeignKey("students.id", ondelete="CASCADE"), nullable=False)
    summary = Column(Text, default="")
    topics_covered = Column(Text, default="[]")
    quiz_score = Column(Float, default=0.0)
    emotion_trajectory = Column(Text, default="[]")
    created_at = Column(DateTime, default=datetime.utcnow)
    ended_at = Column(DateTime, nullable=True)
    student = relationship("Student", back_populates="sessions")
    messages = relationship("Message", back_populates="session", cascade="all, delete-orphan")

class Message(Base):
    __tablename__ = "messages"
    id = Column(String, primary_key=True, default=gen_uuid)
    session_id = Column(String, ForeignKey("sessions.id", ondelete="CASCADE"), nullable=False)
    role = Column(String(20), nullable=False)
    content = Column(Text, nullable=False)
    intent = Column(String(50), default="")
    emotion = Column(String(50), default="")
    created_at = Column(DateTime, default=datetime.utcnow)
    session = relationship("Session", back_populates="messages")

class QuizResult(Base):
    __tablename__ = "quiz_results"
    id = Column(String, primary_key=True, default=gen_uuid)
    student_id = Column(String, ForeignKey("students.id", ondelete="CASCADE"), nullable=False)
    session_id = Column(String, ForeignKey("sessions.id", ondelete="CASCADE"), nullable=True)
    topic = Column(String(200), nullable=False)
    question = Column(Text, nullable=False)
    student_answer = Column(Text, default="")
    correct = Column(Boolean, default=False)
    feedback = Column(Text, default="")
    created_at = Column(DateTime, default=datetime.utcnow)
    student = relationship("Student", back_populates="quiz_results")