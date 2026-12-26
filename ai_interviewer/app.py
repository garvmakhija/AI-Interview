import os
import json
import time
import html
import streamlit as st
import streamlit.components.v1 as components
from dotenv import load_dotenv
from groq import Groq
from resume_parser import extract_resume_text
from interviewer import (
    create_opening_questions,
    get_next_interview_turn,
    evaluate_interview
)
from report import render_report, generate_pdf_report

load_dotenv()

st.set_page_config(
    page_title="AI Interviewer",
    page_icon="🎙️",
    layout="wide"
)

st.markdown("""
<style>
.block-container {
    max-width: 1100px;
    padding-top: 2rem;
}

.hero {
    padding: 1.5rem 1.8rem;
    border-radius: 18px;
    background: linear-gradient(120deg, #152b4a, #286c83);
    color: white;
    margin-bottom: 1.2rem;
}

.hero h1 {
    font-size: 2.2rem;
    margin: 0;
    color: white;
}

.hero p {
    opacity: .9;
    margin-bottom: 0;
}

.card {
    padding: 1rem 1.2rem;
    border: 1px solid #374151;
    border-radius: 14px;
    background: #1e293b;
    color: #ffffff;
}

.card h3 {
    color: #ffffff;
}

.question {
    font-size: 1.35rem;
    font-weight: 650;
    line-height: 1.5;
}

.small-muted {
    color: #94a3b8;
    font-size: .9rem;
}
</style>
""", unsafe_allow_html=True)


@st.cache_resource
def get_client():
    key = os.getenv("GROQ_API_KEY")

    if not key:
        return None

    return Groq(api_key=key)


def initialize_state():
    defaults = {
        "started": False,
        "history": [],
        "question": "",
        "question_number": 0,
        "resume_text": "",
        "report": None,
        "last_latency": None,
        "opening_questions": [],
        "max_questions": 5,
        "role": "",
        "level": "",
        "report_pending": False,
        "interview_id": 0
    }

    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value


def speak(text):
    safe_text = json.dumps(text).replace("<", "\\u003c")

    components.html(f"""
    <script>
        const text = {safe_text};

        if ('speechSynthesis' in window) {{
            window.speechSynthesis.cancel();

            const utterance = new SpeechSynthesisUtterance(text);

            utterance.rate = 1.02;
            utterance.pitch = 1;
            utterance.lang = "en-US";

            window.speechSynthesis.speak(utterance);
        }}
    </script>
    """, height=0)


def transcribe_audio(client, audio):
    transcript = client.audio.transcriptions.create(
        file=(
            audio.name or "answer.wav",
            audio.getvalue()
        ),
        model="whisper-large-v3-turbo",
        response_format="text"
    )

    if isinstance(transcript, str):
        return transcript.strip()

    return transcript.text.strip()


def generate_report(client):
    st.session_state.report_pending = True

    try:
        with st.spinner(
            "Analyzing your interview and generating report..."
        ):
            result = evaluate_interview(
                client,
                st.session_state.role,
                st.session_state.level,
                st.session_state.history
            )

        st.session_state.report = result
        st.session_state.started = False
        st.session_state.report_pending = False

        st.rerun()

    except Exception as exc:
        st.error(f"Report generation failed: {exc}")

        st.warning(
            "Your interview answers are saved in this session. "
            "Click Retry Report Generation to try again."
        )


def reset_interview():
    interview_id = st.session_state.interview_id + 1

    keys = [
        "started",
        "history",
        "question",
        "question_number",
        "resume_text",
        "report",
        "last_latency",
        "opening_questions",
        "max_questions",
        "role",
        "level",
        "report_pending"
    ]

    for key in keys:
        st.session_state.pop(key, None)

    st.session_state.interview_id = interview_id

    st.rerun()


initialize_state()

st.markdown("""
<div class="hero">
    <h1>🎙️ AI Interviewer</h1>
    <p>
        A real-time practice interview with adaptive
        follow-up questions and a performance report.
    </p>
</div>
""", unsafe_allow_html=True)


try:
    client = get_client()

except Exception as exc:
    st.error(f"Could not initialize Groq client: {exc}")
    st.stop()


if client is None:
    st.error(
        "GROQ_API_KEY is missing. "
        "Add it to your .env file and restart the app."
    )

    st.code("GROQ_API_KEY=your_groq_api_key")

    st.stop()


if (
    not st.session_state.started
    and st.session_state.report is None
    and not st.session_state.report_pending
):
    left, right = st.columns([1.35, 1])

    with left:
        st.subheader("Set up your interview")

        role = st.text_input(
            "Role you are interviewing for",
            value="Entry-level role"
        )

        level = st.selectbox(
            "Interview level",
            ["Beginner", "Intermediate", "Advanced"]
        )

        duration = st.selectbox(
            "Interview length",
            [5, 7, 10],
            index=0,
            format_func=lambda x: f"{x} questions"
        )

        resume_file = st.file_uploader(
            "Upload your resume (PDF or TXT) — optional",
            type=["pdf", "txt"],
            key=f"resume_{st.session_state.interview_id}"
        )

        resume_valid = True

        if resume_file is not None:
            try:
                st.session_state.resume_text = extract_resume_text(
                    resume_file.name,
                    resume_file.getvalue()
                )

                if not st.session_state.resume_text.strip():
                    raise ValueError("Resume is empty.")

                st.success(
                    f"Resume loaded "
                    f"({len(st.session_state.resume_text)} characters)."
                )

            except Exception as exc:
                st.session_state.resume_text = ""
                resume_valid = False

                st.error(f"Could not read the resume: {exc}")

        else:
            st.session_state.resume_text = ""

        st.caption(
            "The first two questions will be based "
            "on your resume when one is uploaded."
        )

        if st.button(
            "Start interview",
            type="primary",
            use_container_width=True,
            disabled=not resume_valid
        ):
            if not role.strip():
                st.warning("Please enter the role.")

            else:
                try:
                    with st.spinner("Preparing your interview..."):
                        start_time = time.perf_counter()

                        questions = create_opening_questions(
                            client,
                            role,
                            level,
                            st.session_state.resume_text
                        )

                        latency = time.perf_counter() - start_time

                    st.session_state.role = role
                    st.session_state.level = level
                    st.session_state.max_questions = duration
                    st.session_state.opening_questions = questions
                    st.session_state.question_number = 1
                    st.session_state.question = questions[0]
                    st.session_state.history = []
                    st.session_state.started = True
                    st.session_state.report = None
                    st.session_state.report_pending = False
                    st.session_state.last_latency = latency

                    st.rerun()

                except Exception as exc:
                    st.error(
                        f"Could not start the interview: {exc}"
                    )

    with right:
        st.markdown("""
        <div class="card">
            <h3>What this demo does</h3>
            <ul>
                <li>Reads an uploaded resume</li>
                <li>Asks two resume-based opening questions</li>
                <li>Listens to spoken answers</li>
                <li>Asks adaptive follow-ups</li>
                <li>Tracks response time</li>
                <li>Creates an infographic-style report</li>
            </ul>
        </div>
        """, unsafe_allow_html=True)


if st.session_state.started and not st.session_state.report_pending:

    top1, top2, top3 = st.columns(3)

    top1.metric(
        "Question",
        f"{st.session_state.question_number}/"
        f"{st.session_state.max_questions}"
    )

    top2.metric(
        "Answers recorded",
        len(st.session_state.history)
    )

    top3.metric(
        "Last AI response",
        f"{st.session_state.last_latency:.2f}s"
        if st.session_state.last_latency is not None
        else "—"
    )

    st.progress(
        min(
            len(st.session_state.history)
            / st.session_state.max_questions,
            1.0
        )
    )

    safe_question = html.escape(
        st.session_state.question
    )

    st.markdown(f"""
    <div class="card">
        <h3>Interviewer</h3>
        <div class="question">
            {safe_question}
        </div>
    </div>
    """, unsafe_allow_html=True)

    if st.button("🔊 Read question aloud"):
        speak(st.session_state.question)

    st.write("")

    st.subheader("Your answer")

    question_key = (
        f"{st.session_state.interview_id}_"
        f"{st.session_state.question_number}"
    )

    audio = st.audio_input(
        "Record your answer",
        key=f"audio_{question_key}"
    )

    typed_answer = st.text_area(
        "Or type your answer",
        height=110,
        placeholder="Type your answer here if you prefer...",
        key=f"answer_{question_key}"
    )

    c1, c2 = st.columns(2)

    with c1:
        submit = st.button(
            "Submit answer",
            type="primary",
            use_container_width=True
        )

    with c2:
        finish = st.button(
            "Finish interview and generate report",
            use_container_width=True
        )

    if submit or finish:

        answer_text = typed_answer.strip()
        transcription_time = 0.0
        transcription_failed = False

        if audio is not None and not answer_text:
            try:
                with st.spinner("Transcribing your answer..."):
                    start_time = time.perf_counter()

                    answer_text = transcribe_audio(
                        client,
                        audio
                    )

                    transcription_time = (
                        time.perf_counter() - start_time
                    )

            except Exception as exc:
                transcription_failed = True

                st.error(
                    f"Audio transcription failed: {exc}"
                )

        if not transcription_failed:

            if finish:

                if answer_text:
                    st.session_state.history.append({
                        "question": st.session_state.question,
                        "answer": answer_text
                    })

                if not st.session_state.history:
                    st.warning(
                        "Answer at least one question "
                        "before generating a report."
                    )

                else:
                    generate_report(client)

            elif not answer_text:
                st.warning(
                    "Please record or type an answer first."
                )

            else:

                updated_history = st.session_state.history + [
                    {
                        "question": st.session_state.question,
                        "answer": answer_text
                    }
                ]

                if len(updated_history) >= st.session_state.max_questions:

                    st.session_state.history = updated_history

                    generate_report(client)

                else:
                    try:
                        next_number = (
                            st.session_state.question_number + 1
                        )

                        if (
                            next_number == 2
                            and st.session_state.resume_text
                        ):
                            next_question = (
                                st.session_state.opening_questions[1]
                            )

                            latency = transcription_time

                        else:
                            with st.spinner(
                                "Thinking of a relevant follow-up..."
                            ):
                                start_time = time.perf_counter()

                                next_question = get_next_interview_turn(
                                    client,
                                    st.session_state.role,
                                    st.session_state.level,
                                    updated_history,
                                    next_number,
                                    st.session_state.max_questions
                                )

                                latency = (
                                    time.perf_counter()
                                    - start_time
                                    + transcription_time
                                )

                        st.session_state.history = updated_history
                        st.session_state.question = next_question
                        st.session_state.question_number = next_number
                        st.session_state.last_latency = latency

                        st.rerun()

                    except Exception as exc:
                        st.error(
                            f"Could not generate the next question: {exc}"
                        )

                        st.warning(
                            "Your previous answers are safe. "
                            "Please submit your current answer again."
                        )


if st.session_state.report_pending:

    st.subheader("Interview completed")

    st.info(
        f"{len(st.session_state.history)} answers are saved "
        "and ready for evaluation."
    )

    if st.button(
        "Retry Report Generation",
        type="primary",
        use_container_width=True
    ):
        generate_report(client)

    with st.expander("View saved interview transcript"):

        for index, item in enumerate(
            st.session_state.history,
            start=1
        ):
            st.markdown(f"**Question {index}**")

            st.write(item["question"])

            st.markdown("**Your answer**")

            st.write(item["answer"])

            st.divider()


if st.session_state.report is not None:

    st.success("Interview completed successfully!")

    st.subheader("Interview performance report")

    try:
        render_report(
            st.session_state.report,
            st.session_state.history
        )

    except Exception as exc:
        st.error(
            f"Dashboard rendering failed: {exc}"
        )

    try:
        pdf_data = generate_pdf_report(
            st.session_state.report,
            st.session_state.history,
            st.session_state.role,
            st.session_state.level
        )

        st.download_button(
            label="Download Interview Report (PDF)",
            data=pdf_data,
            file_name="AI_Interview_Report.pdf",
            mime="application/pdf",
            use_container_width=True
        )

    except Exception as exc:
        st.error(f"PDF generation failed: {exc}")

        st.info(
            "Your evaluation is saved. "
            "You can retry PDF generation."
        )

        st.button(
            "Retry PDF generation",
            key="retry_pdf"
        )

    if st.button(
        "Start a new interview",
        type="primary",
        use_container_width=True
    ):
        reset_interview()