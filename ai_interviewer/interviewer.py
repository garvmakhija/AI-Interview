import json
import re

INTERVIEW_MODEL = "openai/gpt-oss-20b"
REPORT_MODEL = "openai/gpt-oss-120b"

def ask_model(client, system_prompt, user_prompt, temperature=0.4, model=INTERVIEW_MODEL):
    result = client.chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt}
        ],
        temperature=temperature,
        max_completion_tokens=4096 if model == REPORT_MODEL else 1024,
        reasoning_effort="low",
        response_format={"type": "json_object"}
    )

    return result.choices[0].message.content.strip()

def clean_json(text):
    text = text.strip()
    text = text.replace("```json", "")
    text = text.replace("```", "")
    return json.loads(text.strip())

def create_opening_questions(client, role, level, resume_text):
    system = "You are a skilled, natural, concise interviewer. Return only valid JSON."
    if resume_text.strip():
        prompt = f"""
Create exactly two distinct opening interview questions grounded in the candidate resume.
The questions must refer to actual projects, skills, education or experience found in the resume.
Do not invent resume facts. Make the questions specific and ask the candidate to explain their own contribution.
Role: {role}
Level: {level}
Resume:
{resume_text[:12000]}
Return JSON exactly in this shape: {{"questions":["question 1","question 2"]}}
"""
    else:
        prompt = f"""
Create exactly two strong opening interview questions for this role.
Role: {role}
Level: {level}
Return JSON exactly in this shape: {{"questions":["question 1","question 2"]}}
"""
    data = clean_json(ask_model(client, system, prompt, 0.3))
    questions = data.get("questions", [])
    if len(questions) != 2:
        raise ValueError("Could not create the opening questions.")
    return questions

def get_next_interview_turn(client, role, level, history, question_number, max_questions):
    system = """You are a thoughtful human interviewer. Ask one question at a time.
Listen to the candidate's latest answer, acknowledge it briefly, and probe a specific detail.
Avoid repeating questions. Ask for examples, reasoning, trade-offs, measurable outcomes or lessons
when useful. Keep the next question clear and conversational. Return only JSON."""
    transcript = "\n".join(
        [f"Interviewer: {item['question']}\nCandidate: {item['answer']}" for item in history]
    )
    prompt = f"""
Role: {role}
Level: {level}
This is question {question_number} of {max_questions}.
Interview so far:
{transcript}
Return JSON exactly: {{"acknowledgement":"one short sentence","next_question":"one relevant follow-up question"}}
Do not include multiple questions in next_question.
"""
    data = clean_json(ask_model(client, system, prompt, 0.45))
    acknowledgement = data.get("acknowledgement", "").strip()
    question = data.get("next_question", "").strip()
    if not question:
        raise ValueError("The interviewer did not return a question.")
    return f"{acknowledgement} {question}".strip()

def evaluate_interview(client, role, level, history):
    system = """You are an evidence-based interview evaluator. Score only what is present in the transcript.
Do not infer skills or facts that the candidate did not demonstrate. Return only valid JSON.
Scores must be integers from 1 to 10."""
    transcript = "\n".join(
        [f"Q: {item['question']}\nA: {item['answer']}" for item in history]
    )
    prompt = f"""
Evaluate this interview for the role: {role}. Level: {level}.
Transcript:
{transcript}
Return JSON with this exact structure:
{{
 "overall_score": 1,
 "dimensions": {{
   "role_knowledge": 1,
   "clarity": 1,
   "problem_solving": 1,
   "specificity": 1,
   "communication": 1
 }},
 "strengths": ["evidence-based strength"],
 "improvements": ["specific improvement"],
 "summary": "short balanced summary",
 "evidence": ["short observation grounded in an answer"]
}}
Use a 1-10 scale. Keep strengths, improvements and evidence to 2-4 items each.
"""
    data = clean_json(
    ask_model(client, system, prompt, 0.2, REPORT_MODEL)
)
    dimensions = data.get("dimensions", {})
    names = ["role_knowledge", "clarity", "problem_solving", "specificity", "communication"]
    for name in names:
        dimensions[name] = max(1, min(10, int(dimensions.get(name, 5))))
    data["dimensions"] = dimensions
    data["overall_score"] = max(1, min(10, int(data.get("overall_score", round(sum(dimensions.values()) / 5)))))
    data.setdefault("strengths", [])
    data.setdefault("improvements", [])
    data.setdefault("summary", "The interview has been evaluated.")
    data.setdefault("evidence", [])
    return data
