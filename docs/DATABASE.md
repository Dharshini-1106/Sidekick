# PrepMate AI – MongoDB Database Design (Phase 1 design, built Phase 4)

Database: **MongoDB Atlas**, database name `prepmate_db`, via PyMongo.
Every document has `user_id`. Session-scoped docs also have `session_id`.
No document is ever read without a `user_id` filter (data isolation).

## Collections

### 1. users
Login/demo identity for one student.
`{_id, user_id, name, email, created_at}`

### 2. student_profiles
Onboarding answers: goals, target companies/roles, current level,
subjects, daily study time, placement timeline.
`{_id, user_id, goals[], current_level, subjects[], daily_minutes,
target_role, placement_date, created_at, updated_at}`

### 3. learning_preferences
How the student learns best – the heart of adaptation.
`{_id, user_id, explanation_style: "simple-examples"|"detailed"|"step-by-step",
preferred_length: "short"|"medium"|"long", wants_more_practice: bool,
language_simple: bool, updated_at}`

### 4. learning_plans
Generated plan + user approval state.
`{_id, user_id, plan_id, topics[], weekly_schedule, status:
"draft"|"approved"|"updated", approved_by_user: bool, created_at}`

### 5. learning_sessions
One row per study session. Session number makes Session 1 vs 5 possible.
`{_id, user_id, session_id, session_number, started_at, ended_at,
goal_text, topics_covered[], preferences_snapshot{}, summary}`

> `preferences_snapshot` freezes the preferences *used in that session*,
> so comparison shows real change over time – never rewritten history.

### 6. messages
Chat messages in a session (user + assistant).
`{_id, user_id, session_id, role: "user"|"assistant", content, created_at}`

### 7. practice_questions
Generated questions linked to topic + session.
`{_id, user_id, session_id, question_id, topic, difficulty,
question, options?, correct_answer_ref}`

### 8. assessment_results
Verified evaluation of a submitted answer (score computed by backend).
`{_id, user_id, session_id, question_id, user_answer, is_correct,
score, feedback, evaluated_at}`

### 9. feedback
Explicit student feedback after teaching/practice.
`{_id, user_id, session_id, rating, comment, likes_simple_examples: bool,
difficulty_note, wants_more_practice: bool|null, created_at}`

### 10. long_term_memory
Distilled memory copied from feedback/sessions – what LangGraph reads
at the start of a new session.
`{_id, user_id, difficult_topics[], completed_topics[],
strengths[], weak_areas[], preferences{}, last_session_number,
updated_at}`

## Relationships

```text
users.user_id
  |-< student_profiles.user_id          (1 profile per user)
  |-< learning_preferences.user_id      (1 current preference per user)
  |-< learning_plans.user_id            (many plans over time)
  |-< learning_sessions.user_id         (many sessions, session_number 1..N)
  |     |-< messages.session_id
  |     |-< practice_questions.session_id -> assessment_results.question_id
  |     `-< feedback.session_id
  `-< long_term_memory.user_id           (1 memory doc, updated each session)
```

## How Adaptation Actually Works (no faking)

```text
Session 1: feedback {likes_simple_examples: true, wants_more_practice: true}
           -> saved to `feedback`
           -> memory_service copies it into `long_term_memory.preferences`
Session 2-4: LangGraph node `retrieve_memory` loads long_term_memory,
             prompt builder uses short + example-led style, more practice.
Session 5:  session doc stores preferences_snapshot used that day;
             comparison page reads sessions 1 and 5 + feedback + scores
             from MongoDB and shows the real difference.
```

Indexes (Phase 4): `{user_id:1, session_number:1}` on learning_sessions,
`{user_id:1}` on all user collections, `{session_id:1}` on messages/feedback.
