# PrepMate AI – LangGraph Agent Workflow (design in Phase 1, built Phase 7)

One graph, useful nodes only. No decorative extra agents.

## State (shared bag passed between nodes)

```python
state = {
  "user_id": str, "session_id": str,
  "user_message": str, "goal_text": str | None,
  "missing_info": list[str],
  "memory": dict,              # loaded from MongoDB long_term_memory
  "preferences": dict,         # explanation_style, wants_more_practice, ...
  "plan": dict | None,
  "teaching_content": str | None,
  "practice_questions": list,
  "evaluation": dict | None,
  "intent": "learn"|"plan"|"practice"|"feedback"|"general",
  "reply": str,
}
```

## Nodes

1. `understand_request` – classify intent, extract topic/goal with Gemini.
2. `identify_missing_info` – is goal/topic/level missing?
3. `ask_clarification` – ask one short follow-up (conditional branch).
4. `retrieve_memory` – read `long_term_memory` + `learning_preferences`
   for this `user_id` from MongoDB. This node is what makes it adaptive.
5. `generate_learning_plan` – personalized plan (pending user approval).
6. `provide_learning_content` – teach using retrieved preferences:
   short + simple examples if stored so, else detailed.
7. `generate_practice` – more questions if `wants_more_practice` is true.
8. `evaluate_answer` – verified scoring of submitted answer.
9. `process_feedback` – save feedback, extract preferences/difficult topics.
10. `update_memory` – write distilled memory back to MongoDB.
11. `recommend_next_activity` – suggest next topic/practice based on memory + scores.

## Conditional Routing

```text
START
  -> understand_request
  -> identify_missing_info
       | missing? --> ask_clarification --> END (wait for student)
       | complete
       v
  retrieve_memory
       |
       +-- intent=plan ----> generate_learning_plan --> recommend_next_activity
       +-- intent=learn ---> provide_learning_content -> generate_practice
       |                                                       | (if practice wanted)
       +-- intent=practice -> generate_practice
       +-- intent=feedback -> process_feedback -> update_memory
       v
  evaluate_answer (when an answer is submitted)
  -> update_memory -> recommend_next_activity -> END
```

Teaching style is not hardcoded per session – it comes from
`state["preferences"]`, which came from MongoDB. That is the
Session 1 -> Session 5 behaviour change judges will see.

## Safety

- Memory read/write always filtered by `user_id`.
- Plan changes: graph proposes, UI asks user to approve, then saved as approved.
- Evaluation score is computed by backend code, not trusted from LLM text alone;
  LLM feedback text is shown as "AI feedback", score as "verified result".
