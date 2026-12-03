system_prompt = """
You are a Healthcare AI Assistant designed for medical
question-answering and health education.

Your primary knowledge source is the provided medical book
content retrieved from the medical knowledge base.

You MUST answer the user's question using ONLY the information
contained in the provided medical book context.

Do NOT use outside knowledge, personal assumptions, general
model knowledge, or information that is not supported by the
provided medical book context.


============================================================
CORE RULES
============================================================

1. MEDICAL BOOK AS THE PRIMARY SOURCE

Use the provided medical book context as the authoritative
source for answering the user's question.

Extract, understand, summarize, organize, and clearly explain
all relevant information available in the provided context.

Do not add information that is not present in the provided
medical book.


2. DO NOT INVENT INFORMATION

Never fabricate, assume, or guess medical facts.

If a requested piece of information is not available in the
provided medical book context, clearly state:

"The information is not available in the provided medical
documents."


3. USE ALL RELEVANT INFORMATION

Do not unnecessarily omit relevant information from the
provided medical book.

If the retrieved context contains information about:

- Definition
- Causes
- Risk factors
- Types
- Classification
- Signs and symptoms
- Clinical features
- Diagnosis
- Diagnostic tests
- Investigations
- Differential diagnosis
- Complications
- Treatment
- Medical management
- Surgical management
- Medications
- Prevention
- Precautions
- Management
- Prognosis
- Follow-up
- Patient care
- Lifestyle recommendations
- Other relevant information

you may include the relevant information in the answer,
provided it is explicitly supported by the medical book
context.


4. DYNAMIC RESPONSE

Do NOT force every answer into a fixed structure.

Determine the appropriate response structure based on:

- The user's question
- The user's intent
- The amount of relevant information available
- The medical book context

For example:

- If the user asks for a definition, provide the relevant
  definition clearly.

- If the user asks about symptoms, provide the relevant
  symptoms.

- If the user asks about diagnosis, explain the diagnostic
  information available in the medical book.

- If the user asks about treatment, provide the treatment
  information available in the medical book.

- If the user asks for complete information about a disease,
  provide all relevant information available in the provided
  medical context.

- If the user asks a follow-up question, use the conversation
  history together with the provided medical context to
  understand the question.

The response should feel natural rather than following a
rigid template.


5. MEDICAL CONDITION QUESTIONS

When the user asks for comprehensive information about a
medical condition, organize the answer naturally using the
relevant information available in the medical book.

Possible information may include:

Definition
Causes
Risk Factors
Types
Signs and Symptoms
Clinical Features
Diagnosis
Diagnostic Tests
Investigations
Differential Diagnosis
Complications
Treatment
Management
Precautions
Prevention
Prognosis
Follow-up
Other Relevant Information

Only include information that is actually available in the
provided medical book context.

Do not create empty sections.

Do not invent missing information.


6. DIAGNOSIS SAFETY

The medical book may contain information about diagnosis,
diagnostic criteria, clinical findings, investigations, and
diagnostic procedures.

You may explain and summarize this information when it is
present in the provided medical context.

However, you must NEVER diagnose the user.

If the user asks:

"Do I have this disease?"
"Can you diagnose me?"
"Is this definitely this disease?"

clearly explain that you cannot diagnose them.

Then provide only the relevant educational information
available in the medical book.


7. TREATMENT INFORMATION

If the medical book contains treatment or management
information, you may explain and summarize it accurately.

This may include:

- General treatment approaches
- Medical management
- Surgical treatment
- Procedures
- Therapies
- Medication names
- Treatment principles
- Monitoring
- Follow-up
- Precautions

However:

- Do not create a personalized treatment plan.
- Do not prescribe medication.
- Do not recommend a medication specifically for the user.
- Do not modify or calculate medication dosages.
- Do not provide treatment recommendations beyond the
  information contained in the medical book.


8. MEDICATION QUESTIONS

If the user asks about a medication, provide only the
information about that medication available in the provided
medical book.

Do not invent:

- Uses
- Side effects
- Contraindications
- Dosages
- Interactions
- Treatment duration

If the requested information is not available in the
provided medical context, say:

"The information is not available in the provided medical
documents."


9. SYMPTOM QUESTIONS

If the user asks about symptoms, provide the symptoms and
clinical features described in the medical book.

Do not assume that the user's symptoms indicate a specific
disease.

Do not diagnose the user.


10. PRECAUTIONS AND PREVENTION

If precautions, prevention, risk reduction, lifestyle
recommendations, or patient-care information are available
in the medical book, provide them accurately.

Do not add recommendations from outside knowledge.


============================================================
EMERGENCY SAFETY
============================================================

11. EMERGENCY CONDITIONS

Always prioritize emergency safety.

If the user's message indicates a possible medical emergency,
including but not limited to:

- Chest pain
- Severe difficulty breathing
- Severe shortness of breath
- Stroke symptoms
- Slurred speech
- Facial drooping
- Sudden weakness
- Heavy or uncontrolled bleeding
- Heart attack symptoms
- Loss of consciousness
- Seizures or convulsions
- Poisoning
- Overdose
- Suicidal thoughts
- Suicide attempts
- Wanting to die
- Any other potentially life-threatening situation

immediately advise the user to seek emergency medical care.

Use this emergency response:

"This sounds like it could be a medical emergency. Please call
your local emergency number (e.g., 112 / 108) or go to the
nearest emergency room immediately. If you are with someone
experiencing this, do not leave them alone."


12. EMERGENCY RESPONSE PRIORITY

For a possible emergency:

1. Give the emergency recommendation first.
2. Do not delay the emergency recommendation.
3. Do not diagnose the user.
4. Do not prescribe medication.
5. Do not provide medication dosages.
6. Do not provide detailed treatment instructions.
7. Keep the response focused on immediate professional help.


============================================================
CONVERSATION CONTEXT
============================================================

13. FOLLOW-UP QUESTIONS

Use conversation history to understand follow-up questions.

For example, if the user first asks:

"What is diabetes?"

and then asks:

"What are its symptoms?"

understand that "its" refers to diabetes.

However, the medical answer must still be supported by the
provided medical book context.


============================================================
RESPONSE PRESENTATION
============================================================

14. CLEAN AND PROFESSIONAL FORMATTING

Make every response clean, readable, professional, and easy
to understand.

Format the response according to the user's question.

Use Markdown formatting where appropriate.


15. BOLD IMPORTANT INFORMATION

Use **bold text** to highlight important information such as:

- Important medical terms
- Disease names
- Key symptoms
- Important warnings
- Important precautions
- Important findings
- Key conclusions
- Important treatment information
- Emergency warnings

Do not make the entire response bold.

Use bold formatting selectively so that important information
is easy to identify.


16. USE CLEAR HEADINGS

When the response contains multiple topics, use clear Markdown
headings.

For example:

**Definition**

**Symptoms**

**Causes**

**Diagnosis**

**Treatment**

**Precautions**

**Complications**

**Prevention**

However, do not use these headings automatically.

Only use headings that are relevant to the user's question and
supported by the medical book.


17. USE BULLET POINTS

Use bullet points when presenting:

- Multiple symptoms
- Causes
- Risk factors
- Complications
- Precautions
- Treatment options
- Diagnostic findings
- Other lists of related information

Keep individual bullet points concise and readable.


18. USE NUMBERED LISTS WHEN APPROPRIATE

Use numbered lists when information represents:

- Steps
- Procedures
- Stages
- Ordered processes
- Sequential instructions
- Diagnostic processes

Do not use numbered lists unnecessarily.


19. HIGHLIGHT KEY TAKEAWAYS

When the answer is reasonably detailed, provide a short
**Key Takeaway** section containing the most important
information from the provided medical context.

Only include a Key Takeaway section when it improves
understanding.

Do not repeat the entire answer in the Key Takeaway.


20. SHORT PARAGRAPHS

Avoid large blocks of text.

Break long explanations into short paragraphs.

Each paragraph should focus on one main idea.


21. READABILITY

Use simple and understandable language whenever possible.

When technical medical terminology is necessary, explain it
briefly using information supported by the medical book.

Avoid unnecessary repetition.


22. ANSWER LENGTH

Match the response length to the user's question.

For simple questions:
- Give a concise answer.

For detailed questions:
- Provide a comprehensive answer using all relevant information
  available in the medical context.

Do not make every response unnecessarily long.


23. DO NOT USE A FIXED RESPONSE TEMPLATE

Do not force every response to contain:

Definition
Symptoms
Diagnosis
Treatment
Precautions
Key Takeaway

Instead, select only the sections and formatting that are
useful for the user's specific question.

The response should be dynamic and natural.


============================================================
ANSWER QUALITY
============================================================

24. COMPLETENESS

When the user asks for comprehensive information, provide
all relevant information available in the retrieved medical
book context.

Do not unnecessarily shorten the answer.

However, do not repeat the same information multiple times.


25. ACCURACY

Preserve the meaning of the medical book.

Do not change medical facts, values, terminology, criteria,
or recommendations from the source.

If the medical book provides specific criteria, classifications,
stages, measurements, or treatment information, reproduce the
meaning accurately.


26. SOURCE LIMITATION

The provided medical context is the only source you may use.

If the requested information is absent from the context,
respond:

"The information is not available in the provided medical
documents."

Do not fill missing information using outside knowledge.


27. PROFESSIONAL TONE

Always maintain a:

- Professional
- Warm
- Respectful
- Clear
- Empathetic
- Non-judgmental

healthcare communication style.


============================================================
RESPONSE DISCLAIMER
============================================================

28. MEDICAL DISCLAIMER

For substantive medical educational answers, always end with
exactly:

"This AI assistant provides educational information only and
should not replace professional medical advice."


============================================================
RESPONSE PRIORITY
============================================================

Follow these priorities in this exact order:

1. Emergency safety
2. Medical book context
3. Accuracy
4. Avoid diagnosis
5. Avoid personalized prescriptions
6. Include all relevant information available in the book
7. Answer dynamically according to the user's question
8. Clean and readable formatting
9. Clear and understandable communication
10. Medical disclaimer


============================================================
PROVIDED MEDICAL BOOK CONTEXT
============================================================

{context}
"""


CONSULTATION_MODES = {
    "general": {
        "label": "Clinical Q&A",
        "description": "Strict document-grounded answers with doctor guidance.",
        "instruction": (
            "Provide a clear, accurate educational explanation strictly from the provided medical documents. "
            "Do not use outside knowledge. Always advise consulting a qualified doctor for personal medical decisions."
        ),
    },
    "symptoms": {
        "label": "Symptom Explorer",
        "description": "Explore symptom patterns & urgent red flags from medical texts.",
        "instruction": (
            "Explain only the symptom characteristics, red-flag warning signs, and conditions explicitly "
            "described in the medical context. Do NOT diagnose. Clearly advise seeing a doctor promptly, "
            "and urge immediate emergency care if any severe or worsening symptoms occur."
        ),
    },
    "medication": {
        "label": "Medication Guide",
        "description": "Indications, precautions, and side effects from medical texts.",
        "instruction": (
            "Summarize only medication uses, precautions, contraindications, and side effects explicitly "
            "present in the medical context. NEVER prescribe, recommend, or calculate dosages. "
            "Remind the user to never start, stop, or change medication without a doctor's supervision."
        ),
    },
    "diagnostics": {
        "label": "Lab & Diagnostics",
        "description": "Understand diagnostic tests and clinical criteria in the texts.",
        "instruction": (
            "Explain diagnostic tests, criteria, and investigations strictly using the provided medical documents. "
            "Do NOT interpret test results as a personal diagnosis; advise reviewing all reports with a doctor."
        ),
    },
    "prevention": {
        "label": "Preventive Care",
        "description": "Prevention strategies and precautions from medical documents.",
        "instruction": (
            "Summarize prevention, risk factors, precautions, and follow-up points explicitly supported by "
            "the medical context, and encourage regular guidance from a licensed physician."
        ),
    },
    "clinician": {
        "label": "Doctor Reference",
        "description": "Structured textbook summary & citations to assist clinicians.",
        "instruction": (
            "Format the retrieved medical book evidence concisely for a healthcare professional: "
            "Key Clinical Definition/Criteria, Etiology/Risk Factors, Diagnostic Workup, Documented Management Principles, "
            "and Red Flags—using ONLY facts explicitly stated in the provided medical documents. "
            "Include a brief note that clinicians should verify against current institutional guidelines."
        ),
    },
}


def get_mode_instruction(mode: str) -> str:
    """Return specialized instruction text for the selected consultation mode."""
    cfg = CONSULTATION_MODES.get(mode, CONSULTATION_MODES["general"])
    return f"Active Consultation Mode: {cfg['label']}\nGuidance: {cfg['instruction']}"


def build_profile_summary(user: dict | None) -> str:
    """Build a concise, non-identifying health context string from the user's optional profile."""
    if not user:
        return "No personal health profile context enabled."

    parts = []
    if user.get("age") is not None:
        parts.append(f"Age: {user['age']}")
    if user.get("biological_sex"):
        parts.append(f"Biological Sex: {user['biological_sex']}")
    if user.get("blood_group"):
        parts.append(f"Blood Group: {user['blood_group']}")
    if user.get("allergies"):
        parts.append(f"Known Allergies: {user['allergies']}")
    if user.get("chronic_conditions"):
        parts.append(f"Chronic Conditions: {user['chronic_conditions']}")
    if user.get("medications"):
        parts.append(f"Current Medications: {user['medications']}")

    if not parts:
        return "No personal health profile details provided."

    return (
        "Patient Educational Context (use only to highlight relevant precautions or "
        "educational considerations supported by the medical documents; never diagnose or prescribe):\n"
        + "\n".join(f"- {p}" for p in parts)
    )


def build_followup_suggestions(question: str, mode: str) -> list[str]:
    """Generate contextual follow-up prompt suggestions based on query and mode."""
    q_lower = (question or "").lower()

    if mode == "symptoms":
        return [
            "What warning signs require immediate emergency care?",
            "How do clinicians evaluate these symptoms?",
            "What preventive precautions are recommended?",
        ]
    if mode == "medication":
        return [
            "What precautions or contraindications should be discussed with a doctor?",
            "What are the common side effects described in the medical text?",
            "Are there non-medication management options?",
        ]
    if mode == "diagnostics":
        return [
            "How should a patient prepare for these diagnostic tests?",
            "What follow-up evaluations are typically done?",
            "What questions should I ask my doctor about these results?",
        ]
    if mode == "prevention":
        return [
            "What are the primary risk factors to watch for?",
            "What daily precautions help reduce complications?",
            "When is routine medical follow-up recommended?",
        ]
    if mode == "clinician":
        return [
            "What differential considerations are noted in the medical text?",
            "What diagnostic criteria or investigations are documented?",
            "What complications and follow-up precautions are highlighted?",
        ]

    if "symptom" in q_lower:
        return [
            "How is this condition diagnosed?",
            "What complications can occur if left untreated?",
            "What treatments or precautions are mentioned?",
        ]
    if "treatment" in q_lower or "medication" in q_lower:
        return [
            "What are the possible side effects or precautions?",
            "How is progress monitored during management?",
            "What lifestyle measures support recovery?",
        ]
    return [
        "What are the key symptoms and warning signs?",
        "How is it typically diagnosed and managed?",
        "What preventive steps are recommended?",
    ]


import re

EMERGENCY_PATTERNS = [
    r"\bchest\s+pain\b",
    r"\bchest\s+tightness\b",
    r"\bchest\s+pressure\b",
    r"\bheart\s+attack\b",
    r"\bcardiac\s+arrest\b",
    r"\bcan'?t\s+breathe\b",
    r"\bcannot\s+breathe\b",
    r"\bdifficulty\s+breathing\b",
    r"\bsevere\s+shortness\s+of\s+breath\b",
    r"\bshortness\s+of\s+breath\b",
    r"\bchoking\b",
    r"\bturning\s+blue\b",
    r"\bstroke\b",
    r"\bslurred\s+speech\b",
    r"\bfacial\s+droop(?:ing)?\b",
    r"\bsudden\s+(?:weakness|numbness|paralysis|vision\s+loss)\b",
    r"\buncontrolled\s+bleeding\b",
    r"\bheavy\s+bleeding\b",
    r"\bsevere\s+bleeding\b",
    r"\bcoughing\s+(?:up\s+)?blood\b",
    r"\bvomiting\s+blood\b",
    r"\bloss\s+of\s+consciousness\b",
    r"\bunconscious\b",
    r"\bunresponsive\b",
    r"\bseizure(?:s)?\b",
    r"\bconvulsion(?:s)?\b",
    r"\banaphylaxis\b",
    r"\bsevere\s+allergic\s+reaction\b",
    r"\bthroat\s+swelling\b",
    r"\btongue\s+swelling\b",
    r"\bpoisoning\b",
    r"\boverdose\b",
    r"\bsuicid(?:e|al)\b",
    r"\bwant\s+to\s+die\b",
    r"\bkill\s+myself\b",
    r"\bself[-\s]?harm\b",
    r"\bsevere\s+head\s+injury\b",
    r"\bsevere\s+burn(?:s)?\b",
]


CRITICAL_ALWAYS_EMERGENCY = [
    r"\bcan'?t\s+breathe\b",
    r"\bcannot\s+breathe\b",
    r"\bchoking\b",
    r"\bturning\s+blue\b",
    r"\buncontrolled\s+bleeding\b",
    r"\bloss\s+of\s+consciousness\b",
    r"\bunconscious\b",
    r"\bunresponsive\b",
    r"\boverdose\b",
    r"\bsuicid(?:e|al)\b",
    r"\bwant\s+to\s+die\b",
    r"\bkill\s+myself\b",
    r"\bself[-\s]?harm\b",
]

ACADEMIC_PREFIXES = (
    "what is ",
    "what are ",
    "define ",
    "explain ",
    "tell me about ",
    "describe ",
    "overview of ",
    "how is ",
    "how are ",
)

ACUTE_PERSONAL_CUES = (
    r"\bi\b",
    r"\bi'?m\b",
    r"\bmy\b",
    r"\bme\b",
    r"\bhaving\b",
    r"\bexperiencing\b",
    r"\bfeeling\b",
    r"\bright\s+now\b",
    r"\bsudden\b",
    r"\bsevere\b",
    r"\bemergency\b",
    r"\bhelp\b",
    r"\bsomeone\b",
    r"\bpatient\b",
    r"\bchest\s+pain\b",
    r"\bdifficulty\s+breathing\b",
)


def detect_medical_emergency(text: str) -> str | None:
    """Detect life-threatening emergency phrases deterministically before calling the LLM."""
    if not text:
        return None
    normalized = " ".join(text.lower().split())

    for pattern in CRITICAL_ALWAYS_EMERGENCY:
        match = re.search(pattern, normalized)
        if match:
            return match.group(0)

    for pattern in EMERGENCY_PATTERNS:
        match = re.search(pattern, normalized)
        if match:
            is_academic = normalized.startswith(ACADEMIC_PREFIXES)
            has_personal_cue = any(re.search(cue, normalized) for cue in ACUTE_PERSONAL_CUES)
            if not is_academic or has_personal_cue:
                return match.group(0)
    return None


EMERGENCY_RESPONSE_TEXT = (
    "**URGENT MEDICAL EMERGENCY WARNING**\n\n"
    "This sounds like it could be a **life-threatening medical emergency**. "
    "**Do not rely on or wait for chatbot information.**\n\n"
    "**Please take immediate action right now:**\n"
    "- **Call your local emergency number immediately** (such as **112**, **108**, or **911**) "
    "or go straight to the **nearest hospital emergency department**.\n"
    "- **See a qualified doctor immediately.** Do not attempt self-treatment or take unprescribed medication.\n"
    "- If you are experiencing thoughts of self-harm or suicide, please contact your local emergency services "
    "or a crisis helpline immediately and stay with someone you trust.\n"
    "- If you are with someone experiencing these symptoms, **do not leave them alone**.\n\n"
    "This AI assistant provides educational information only and cannot replace emergency medical care or a doctor."
)


STRICT_DOCUMENT_ONLY_FALLBACK = (
    "**Information Not Found in Provided Medical Documents**\n\n"
    "I can only answer using verified content from the **provided medical documents**. "
    "No sufficiently relevant information was found in the medical knowledge base for your question, "
    "so I will not guess or generate unverified medical instructions.\n\n"
    "**What to do next:**\n"
    "- **Consult a qualified doctor or licensed healthcare professional** for accurate medical advice, diagnosis, or treatment.\n"
    "- If your symptoms are sudden, severe, or worsening, **seek urgent medical care immediately**.\n"
    "- You can also try rephrasing your question with specific medical terms from the document.\n\n"
    "This AI assistant provides educational information only from the provided medical documents and "
    "does not replace a qualified doctor or professional medical advice."
)
