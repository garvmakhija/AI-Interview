import math
import streamlit as st
import plotly.graph_objects as go
from io import BytesIO
from datetime import datetime
from xml.sax.saxutils import escape
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
    PageBreak
)
from reportlab.graphics.shapes import (
    Drawing,
    Rect,
    String,
    Line,
    Polygon,
    Circle
)

LABELS = {
    "role_knowledge": "Role knowledge",
    "clarity": "Clarity",
    "problem_solving": "Problem solving",
    "specificity": "Specificity",
    "communication": "Communication"
}

PRIMARY = colors.HexColor("#152b4a")
SECONDARY = colors.HexColor("#286c83")
LIGHT = colors.HexColor("#e2e8f0")
GREEN = colors.HexColor("#15803d")
ORANGE = colors.HexColor("#b45309")
GREY = colors.HexColor("#64748b")


def normalize_score(value):
    return max(0, min(10, float(value)))


def render_report(report, history):
    score = normalize_score(report.get("overall_score", 0))
    dimensions = report.get("dimensions", {})

    left, right = st.columns([1, 1.5])

    with left:
        st.metric(
            "Overall interview score",
            f"{score * 10:g}/100"
        )

        st.metric(
            "Questions answered",
            len(history)
        )

        st.metric(
            "Answers analysed",
            len([x for x in history if x.get("answer")])
        )

    with right:
        names = list(LABELS.keys())

        values = [
            normalize_score(dimensions.get(name, 0))
            for name in names
        ]

        labels = [LABELS[name] for name in names]

        fig = go.Figure(
            go.Scatterpolar(
                r=values + values[:1],
                theta=labels + labels[:1],
                fill="toself",
                line=dict(color="#38bdf8", width=3),
                fillcolor="rgba(56, 189, 248, 0.25)"
            )
        )

        fig.update_layout(
            polar=dict(
                radialaxis=dict(
                    visible=True,
                    range=[0, 10],
                    tickmode="linear",
                    dtick=2
                )
            ),
            showlegend=False,
            margin=dict(l=45, r=45, t=35, b=35),
            height=350
        )

        st.plotly_chart(
            fig,
            use_container_width=True
        )

    st.subheader("Score breakdown")

    cols = st.columns(5)

    for col, key in zip(cols, LABELS):
        value = normalize_score(
            dimensions.get(key, 0)
        )

        with col:
            st.metric(
                LABELS[key],
                f"{value:g}/10"
            )

            st.progress(value / 10)

    st.subheader("Interviewer summary")

    st.write(report.get("summary", ""))

    a, b = st.columns(2)

    with a:
        st.markdown("#### Strengths")

        for item in report.get("strengths", []):
            st.success(item)

    with b:
        st.markdown("#### Areas to improve")

        for item in report.get("improvements", []):
            st.warning(item)

    st.markdown("#### Evidence from your answers")

    for item in report.get("evidence", []):
        st.write(f"• {item}")

    st.markdown("#### Interview transcript")

    for index, item in enumerate(history, start=1):
        with st.expander(
            f"Question {index}: {item['question']}"
        ):
            st.write(item["answer"])

    st.caption(
        "This is an AI-generated practice assessment, "
        "not a validated hiring assessment."
    )


def create_score_bar(label, score):
    score = normalize_score(score)

    width = 490

    drawing = Drawing(width, 44)

    drawing.add(
        String(
            0,
            29,
            label,
            fontName="Helvetica-Bold",
            fontSize=11,
            fillColor=PRIMARY
        )
    )

    drawing.add(
        String(
            width,
            29,
            f"{score:g}/10",
            fontSize=11,
            fillColor=PRIMARY,
            textAnchor="end"
        )
    )

    drawing.add(
        Rect(
            0,
            8,
            width,
            12,
            fillColor=LIGHT,
            strokeColor=None
        )
    )

    if score > 0:
        drawing.add(
            Rect(
                0,
                8,
                width * score / 10,
                12,
                fillColor=SECONDARY,
                strokeColor=None
            )
        )

    return drawing


def create_radar_chart(dimensions):
    drawing = Drawing(490, 290)

    labels = list(LABELS.values())

    scores = [
        normalize_score(dimensions.get(key, 0))
        for key in LABELS
    ]

    center_x = 245
    center_y = 140
    radius = 95
    total = len(labels)

    angles = [
        math.pi / 2 - (2 * math.pi * i / total)
        for i in range(total)
    ]

    def get_point(angle, distance):
        return (
            center_x + distance * math.cos(angle),
            center_y + distance * math.sin(angle)
        )

    for level in [2, 4, 6, 8, 10]:
        points = []

        for angle in angles:
            x, y = get_point(
                angle,
                radius * level / 10
            )

            points.extend([x, y])

        drawing.add(
            Polygon(
                points,
                fillColor=None,
                strokeColor=LIGHT,
                strokeWidth=1
            )
        )

        drawing.add(
            String(
                center_x + 4,
                center_y + radius * level / 10,
                str(level),
                fontSize=7,
                fillColor=GREY
            )
        )

    for angle in angles:
        x, y = get_point(angle, radius)

        drawing.add(
            Line(
                center_x,
                center_y,
                x,
                y,
                strokeColor=LIGHT
            )
        )

    score_points = []

    for score, angle in zip(scores, angles):
        x, y = get_point(
            angle,
            radius * score / 10
        )

        score_points.extend([x, y])

    drawing.add(
        Polygon(
            score_points,
            fillColor=colors.HexColor("#bae6fd"),
            strokeColor=SECONDARY,
            strokeWidth=2
        )
    )

    for score, angle in zip(scores, angles):
        x, y = get_point(
            angle,
            radius * score / 10
        )

        drawing.add(
            Circle(
                x,
                y,
                3,
                fillColor=SECONDARY,
                strokeColor=None
            )
        )

    for label, angle in zip(labels, angles):
        x, y = get_point(
            angle,
            radius + 28
        )

        drawing.add(
            String(
                x,
                y,
                label,
                fontSize=10,
                fontName="Helvetica-Bold",
                fillColor=PRIMARY,
                textAnchor="middle"
            )
        )

    return drawing


def generate_pdf_report(report, history, role, level):
    buffer = BytesIO()

    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=40,
        leftMargin=40,
        topMargin=40,
        bottomMargin=40,
        title="AI Interview Performance Report",
        author="AI Interviewer"
    )

    styles = getSampleStyleSheet()

    styles.add(
        ParagraphStyle(
            name="ReportTitle",
            fontName="Helvetica-Bold",
            fontSize=22,
            leading=28,
            textColor=PRIMARY,
            alignment=1,
            spaceAfter=12
        )
    )

    styles.add(
        ParagraphStyle(
            name="ReportSubtitle",
            fontSize=10,
            leading=15,
            textColor=GREY,
            alignment=1,
            spaceAfter=15
        )
    )

    styles.add(
        ParagraphStyle(
            name="SectionTitle",
            fontName="Helvetica-Bold",
            fontSize=15,
            leading=20,
            textColor=PRIMARY,
            spaceBefore=15,
            spaceAfter=10,
            keepWithNext=True
        )
    )

    styles.add(
        ParagraphStyle(
            name="ReportBody",
            fontSize=10,
            leading=16,
            textColor=PRIMARY,
            spaceAfter=8
        )
    )

    styles.add(
        ParagraphStyle(
            name="QuestionStyle",
            fontName="Helvetica-Bold",
            fontSize=11,
            leading=17,
            textColor=SECONDARY,
            spaceBefore=10,
            spaceAfter=8,
            keepWithNext=True
        )
    )

    styles.add(
        ParagraphStyle(
            name="StrengthStyle",
            fontSize=10,
            leading=16,
            textColor=GREEN,
            spaceAfter=8
        )
    )

    styles.add(
        ParagraphStyle(
            name="ImprovementStyle",
            fontSize=10,
            leading=16,
            textColor=ORANGE,
            spaceAfter=8
        )
    )

    story = []

    def add_text(text, style="ReportBody"):
        safe_text = escape(str(text)).replace(
            "\n",
            "<br/>"
        )

        story.append(
            Paragraph(safe_text, styles[style])
        )

    def add_heading(text):
        add_text(text, "SectionTitle")

    overall = normalize_score(
        report.get("overall_score", 0)
    )

    dimensions = report.get("dimensions", {})

    add_text(
        "AI INTERVIEW PERFORMANCE REPORT",
        "ReportTitle"
    )

    add_text(
        "Personalized interview assessment",
        "ReportSubtitle"
    )

    details = [
        [
            "Interview Role",
            Paragraph(
                escape(str(role)),
                styles["ReportBody"]
            )
        ],
        [
            "Difficulty",
            str(level)
        ],
        [
            "Date",
            datetime.now().strftime("%d %B %Y")
        ],
        [
            "Questions Answered",
            str(len(history))
        ],
        [
            "Overall Score",
            f"{overall * 10:g}/100"
        ]
    ]

    table = Table(
        details,
        colWidths=[150, 340]
    )

    table.setStyle(
        TableStyle([
            (
                "BACKGROUND",
                (0, 0),
                (0, -1),
                PRIMARY
            ),
            (
                "TEXTCOLOR",
                (0, 0),
                (0, -1),
                colors.white
            ),
            (
                "BACKGROUND",
                (1, 0),
                (1, -1),
                LIGHT
            ),
            (
                "FONTNAME",
                (0, 0),
                (0, -1),
                "Helvetica-Bold"
            ),
            (
                "FONTNAME",
                (1, 0),
                (1, -1),
                "Helvetica"
            ),
            (
                "VALIGN",
                (0, 0),
                (-1, -1),
                "MIDDLE"
            ),
            (
                "TOPPADDING",
                (0, 0),
                (-1, -1),
                12
            ),
            (
                "BOTTOMPADDING",
                (0, 0),
                (-1, -1),
                12
            ),
            (
                "LINEBELOW",
                (0, 0),
                (-1, -1),
                0.5,
                colors.white
            )
        ])
    )

    story.append(table)

    story.append(Spacer(1, 15))

    add_heading("Overall Performance")

    story.append(
        create_score_bar(
            "Overall Interview Score",
            overall
        )
    )

    add_heading("Performance Radar Chart")

    story.append(
        create_radar_chart(dimensions)
    )

    story.append(PageBreak())

    add_heading("Skill-wise Performance")

    for key, label in LABELS.items():
        story.append(
            create_score_bar(
                label,
                dimensions.get(key, 0)
            )
        )

    add_heading("Interview Summary")

    add_text(
        report.get("summary", "")
    )

    add_heading("Key Strengths")

    strengths = report.get("strengths", [])

    if strengths:
        for index, item in enumerate(strengths, 1):
            add_text(
                f"{index}. {item}",
                "StrengthStyle"
            )
    else:
        add_text("No specific strengths were identified.")

    add_heading("Areas for Improvement")

    improvements = report.get("improvements", [])

    if improvements:
        for index, item in enumerate(improvements, 1):
            add_text(
                f"{index}. {item}",
                "ImprovementStyle"
            )
    else:
        add_text("No specific improvements were provided.")

    add_heading("Evidence-Based Evaluation")

    for index, item in enumerate(
        report.get("evidence", []),
        1
    ):
        add_text(f"{index}. {item}")

    story.append(PageBreak())

    add_heading("Complete Interview Transcript")

    for index, item in enumerate(history, 1):
        add_text(
            f"Question {index}: {item['question']}",
            "QuestionStyle"
        )

        add_text(
            f"Candidate Answer: {item['answer']}"
        )

        story.append(Spacer(1, 8))

    add_heading("Assessment Disclaimer")

    add_text(
        "This report is an AI-generated practice "
        "assessment based on the recorded interview "
        "responses. It is not a validated hiring "
        "assessment. Scores and observations should "
        "be reviewed by a human evaluator."
    )

    def footer(canvas, doc):
        canvas.setStrokeColor(LIGHT)

        canvas.line(
            40,
            35,
            A4[0] - 40,
            35
        )

        canvas.setFont("Helvetica", 9)
        canvas.setFillColor(GREY)

        canvas.drawString(
            40,
            20,
            "AI Interviewer | Performance Report"
        )

        canvas.drawRightString(
            A4[0] - 40,
            20,
            f"Page {doc.page}"
        )

    doc.build(
        story,
        onFirstPage=footer,
        onLaterPages=footer
    )

    buffer.seek(0)

    return buffer.getvalue()