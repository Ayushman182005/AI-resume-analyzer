"""
AI Resume & Interview Analyzer - Main Application
"""
import os
import json
import sqlite3
import re
from datetime import datetime
from flask import Flask, request, jsonify, render_template, g
from werkzeug.utils import secure_filename
import pypdf #type : ignore
import docx

app = Flask(__name__)
app.config['UPLOAD_FOLDER'] = 'uploads'
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16MB max
app.config['DATABASE'] = 'resume_analyzer.db'
ALLOWED_EXTENSIONS = {'pdf', 'docx', 'txt'}

# ─────────────────────────────────────────────
# DATABASE HELPERS
# ─────────────────────────────────────────────

def get_db():
    db = getattr(g, '_database', None)
    if db is None:
        db = g._database = sqlite3.connect(app.config['DATABASE'])
        db.row_factory = sqlite3.Row
    return db

@app.teardown_appcontext
def close_connection(exception):
    db = getattr(g, '_database', None)
    if db is not None:
        db.close()

def init_db():
    with app.app_context():
        db = get_db()
        db.executescript('''
            CREATE TABLE IF NOT EXISTS resumes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                filename TEXT NOT NULL,
                raw_text TEXT,
                parsed_data TEXT,
                score INTEGER DEFAULT 0,
                uploaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS analyses (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                resume_id INTEGER,
                job_description TEXT,
                match_score INTEGER,
                strengths TEXT,
                weaknesses TEXT,
                recommendations TEXT,
                keywords_matched TEXT,
                keywords_missing TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (resume_id) REFERENCES resumes(id)
            );

            CREATE TABLE IF NOT EXISTS interview_sessions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                resume_id INTEGER,
                job_role TEXT,
                questions TEXT,
                answers TEXT,
                feedback TEXT,
                overall_score INTEGER,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (resume_id) REFERENCES resumes(id)
            );
        ''')
        db.commit()

# ─────────────────────────────────────────────
# FILE HELPERS
# ─────────────────────────────────────────────

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

def extract_text_from_file(filepath):
    ext = filepath.rsplit('.', 1)[1].lower()
    text = ""
    try:
        if ext == 'pdf':
            with open(filepath, 'rb') as f:
                reader = pypdf.PdfReader(f)
                for page in reader.pages:
                    text += page.extract_text() or ""
        elif ext == 'docx':
            doc = docx.Document(filepath)
            for para in doc.paragraphs:
                text += para.text + "\n"
        elif ext == 'txt':
            with open(filepath, 'r', encoding='utf-8', errors='ignore') as f:
                text = f.read()
    except Exception as e:
        text = f"Error extracting text: {str(e)}"
    return text.strip()

# ─────────────────────────────────────────────
# NLP / AI ANALYSIS ENGINE
# ─────────────────────────────────────────────

SKILL_KEYWORDS = {
    "programming": ["python", "java", "javascript", "typescript", "c++", "c#", "ruby", "go",
                    "rust", "php", "swift", "kotlin", "scala", "r", "matlab"],
    "web": ["html", "css", "react", "angular", "vue", "node.js", "express", "django",
            "flask", "fastapi", "spring", "laravel", "rails", "rest", "graphql", "api"],
    "data": ["sql", "mysql", "postgresql", "mongodb", "redis", "elasticsearch",
             "pandas", "numpy", "matplotlib", "seaborn", "tableau", "power bi"],
    "ml_ai": ["machine learning", "deep learning", "nlp", "computer vision", "tensorflow",
              "pytorch", "keras", "scikit-learn", "transformers", "llm", "openai", "langchain"],
    "cloud": ["aws", "azure", "gcp", "docker", "kubernetes", "terraform", "ci/cd",
              "jenkins", "github actions", "devops", "microservices"],
    "soft_skills": ["leadership", "communication", "teamwork", "problem solving", "agile",
                    "scrum", "project management", "analytical", "collaboration", "mentoring"]
}

EDUCATION_PATTERNS = [
    r'\b(b\.?tech|b\.?e\.?|bachelor|b\.?sc|b\.?s\.?|ba)\b',
    r'\b(m\.?tech|m\.?e\.?|master|m\.?sc|m\.?s\.?|ma|mba)\b',
    r'\b(ph\.?d|doctorate|phd)\b',
    r'\b(diploma|associate)\b'
]

EXPERIENCE_PATTERNS = [
    r'(\d+)\+?\s*years?\s*(?:of\s+)?(?:experience|exp)',
    r'(\d{4})\s*[-–]\s*(?:(\d{4})|present|current)',
]

CONTACT_PATTERNS = {
    "email": r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b',
    "phone": r'[\+\(]?[1-9][0-9 .\-\(\)]{8,}[0-9]',
    "linkedin": r'linkedin\.com/in/[\w-]+',
    "github": r'github\.com/[\w-]+'
}

def parse_resume(text):
    """Extract structured data from raw resume text using rule-based NLP."""
    text_lower = text.lower()
    
    # Extract contact info
    contact = {}
    for key, pattern in CONTACT_PATTERNS.items():
        match = re.search(pattern, text, re.IGNORECASE)
        contact[key] = match.group(0) if match else None

    # Extract skills
    found_skills = {}
    for category, skills in SKILL_KEYWORDS.items():
        matched = [s for s in skills if re.search(r'\b' + re.escape(s) + r'\b', text_lower)]
        if matched:
            found_skills[category] = matched

    # Detect education level
    education_level = "Not Detected"
    for i, pattern in enumerate(EDUCATION_PATTERNS):
        if re.search(pattern, text_lower):
            education_level = ["Bachelor's", "Master's", "PhD", "Diploma"][i]
            break

    # Detect experience
    total_experience = 0
    for pattern in EXPERIENCE_PATTERNS:
        matches = re.findall(pattern, text_lower)
        if matches:
            for m in matches:
                if isinstance(m, tuple):
                    if m[0] and m[0].isdigit() and int(m[0]) < 50:
                        total_experience = max(total_experience, int(m[0]))
                elif m.isdigit() and int(m) < 50:
                    total_experience = max(total_experience, int(m))

    # Detect sections
    sections = []
    section_patterns = ["experience", "education", "skills", "projects", "certifications",
                         "achievements", "summary", "objective", "publications", "awards"]
    for section in section_patterns:
        if re.search(r'\b' + section + r'\b', text_lower):
            sections.append(section.title())

    # Compute resume completeness score
    score = 0
    if contact.get("email"): score += 15
    if contact.get("phone"): score += 10
    if contact.get("linkedin"): score += 10
    if contact.get("github"): score += 5
    if found_skills: score += min(len(found_skills) * 5, 25)
    if education_level != "Not Detected": score += 15
    if total_experience > 0: score += min(total_experience * 2, 20)

    all_skills = [s for lst in found_skills.values() for s in lst]
    word_count = len(text.split())

    return {
        "contact": contact,
        "skills": found_skills,
        "all_skills": all_skills,
        "education_level": education_level,
        "total_experience_years": total_experience,
        "sections_found": sections,
        "word_count": word_count,
        "completeness_score": min(score, 100)
    }

def analyze_against_job(resume_text, job_description, parsed_data):
    """Match resume against a job description."""
    resume_lower = resume_text.lower()
    job_lower = job_description.lower()

    # Extract keywords from JD (words with 4+ chars, not stopwords)
    stopwords = {"with", "that", "this", "will", "have", "from", "they",
                 "been", "their", "what", "your", "which", "about", "would"}
    jd_words = re.findall(r'\b[a-z]{4,}\b', job_lower)
    jd_keywords = list({w for w in jd_words if w not in stopwords})

    matched = [kw for kw in jd_keywords if re.search(r'\b' + re.escape(kw) + r'\b', resume_lower)]
    missing = [kw for kw in jd_keywords if kw not in matched]

    match_pct = round(len(matched) / len(jd_keywords) * 100) if jd_keywords else 0

    # Strength signals
    strengths = []
    if parsed_data.get("contact", {}).get("email"): strengths.append("Contact information present")
    if parsed_data.get("contact", {}).get("linkedin"): strengths.append("LinkedIn profile included")
    if parsed_data.get("contact", {}).get("github"): strengths.append("GitHub profile included")
    if parsed_data.get("total_experience_years", 0) > 2: strengths.append(f"{parsed_data['total_experience_years']} years of experience detected")
    if parsed_data.get("all_skills"): strengths.append(f"{len(parsed_data['all_skills'])} relevant technical skills found")
    if len(parsed_data.get("sections_found", [])) >= 4: strengths.append("Well-structured resume with multiple sections")

    # Weakness signals
    weaknesses = []
    if not parsed_data.get("contact", {}).get("email"): weaknesses.append("No email address found")
    if not parsed_data.get("contact", {}).get("phone"): weaknesses.append("No phone number found")
    if parsed_data.get("word_count", 0) < 200: weaknesses.append("Resume content seems too short")
    if parsed_data.get("word_count", 0) > 900: weaknesses.append("Resume may be too long (aim for 1-2 pages)")
    if "Projects" not in parsed_data.get("sections_found", []): weaknesses.append("No Projects section found")
    if "Summary" not in parsed_data.get("sections_found", []) and "Objective" not in parsed_data.get("sections_found", []):
        weaknesses.append("Missing a professional summary/objective")
    if len(missing) > len(matched): weaknesses.append("Many job keywords not present in resume")

    # Recommendations
    recs = []
    if missing[:5]: recs.append(f"Add these missing keywords: {', '.join(missing[:5])}")
    if match_pct < 40: recs.append("Tailor your resume more closely to the job description")
    if not parsed_data.get("contact", {}).get("linkedin"): recs.append("Add your LinkedIn profile URL")
    if not parsed_data.get("contact", {}).get("github"): recs.append("Add your GitHub profile URL")
    if parsed_data.get("word_count", 0) < 300: recs.append("Expand your resume with more details and accomplishments")
    recs.append("Use quantifiable achievements (e.g., 'Increased performance by 40%')")
    recs.append("Use strong action verbs: Led, Designed, Implemented, Optimized, etc.")

    return {
        "match_score": match_pct,
        "keywords_matched": matched[:20],
        "keywords_missing": missing[:20],
        "strengths": strengths,
        "weaknesses": weaknesses,
        "recommendations": recs
    }

def generate_interview_questions(job_role, skills, experience_years):
    """Generate role-specific interview questions."""
    base_questions = {
        "behavioral": [
            f"Tell me about yourself and your journey into {job_role}.",
            "Describe a challenging project you worked on and how you overcame obstacles.",
            "Tell me about a time you had to learn something new quickly.",
            "How do you handle disagreements with teammates or managers?",
            "Describe a situation where you had to meet a tight deadline."
        ],
        "technical": [
            f"What are the core principles you follow when working as a {job_role}?",
            "How do you ensure code/work quality in your projects?",
            "Explain how you would approach debugging a complex issue.",
            "How do you stay up to date with industry trends?",
            "Describe your experience with version control and collaboration tools."
        ],
        "situational": [
            "If you joined our team tomorrow, what would be your first 30 days plan?",
            "How would you handle a situation where requirements change midway?",
            "What would you do if you disagreed with your manager's technical decision?",
            "How do you prioritize tasks when everything seems urgent?",
            "Describe how you would mentor a junior team member."
        ]
    }

    # Skill-specific questions
    skill_questions = []
    for skill in skills[:6]:
        skill_questions.append(f"Can you explain your experience with {skill} and how you've used it in real projects?")

    base_questions["skill_based"] = skill_questions if skill_questions else [
        "What technical tools do you use daily and why?",
        "How do you evaluate whether to use a new technology or framework?"
    ]

    return base_questions

def evaluate_answer(question, answer, job_role):
    """Rule-based answer evaluation."""
    if not answer or len(answer.strip()) < 20:
        return {"score": 1, "feedback": "Answer is too short. Please provide more detail.", "grade": "Poor"}

    word_count = len(answer.split())
    score = 0
    feedback_points = []

    # Length scoring
    if word_count >= 80: score += 3
    elif word_count >= 40: score += 2
    else: score += 1; feedback_points.append("Consider elaborating more on your answer.")

    # STAR method detection
    star_keywords = {"situation": 1, "task": 1, "action": 1, "result": 1,
                     "challenge": 1, "problem": 1, "solution": 1, "outcome": 1,
                     "impact": 1, "achieved": 1, "led": 1, "implemented": 1}
    star_hits = sum(1 for k in star_keywords if k in answer.lower())
    if star_hits >= 4: score += 3; feedback_points.append("Great use of structured storytelling (STAR method).")
    elif star_hits >= 2: score += 2
    else: feedback_points.append("Try using the STAR method (Situation, Task, Action, Result).")

    # Specificity — numbers/metrics
    if re.search(r'\d+%|\d+ (users|clients|projects|people|months|years)', answer.lower()):
        score += 2; feedback_points.append("Good use of specific metrics and numbers.")
    else:
        feedback_points.append("Add specific numbers or metrics to strengthen your answer.")

    # Confidence language
    weak_phrases = ["i think", "maybe", "i guess", "not sure", "kind of", "sort of"]
    strong_phrases = ["i led", "i built", "i designed", "i achieved", "successfully", "directly"]
    if any(p in answer.lower() for p in strong_phrases): score += 1
    if any(p in answer.lower() for p in weak_phrases): feedback_points.append("Avoid uncertain language; be more confident and direct.")

    score = min(score, 10)
    grade = "Excellent" if score >= 8 else "Good" if score >= 6 else "Average" if score >= 4 else "Needs Improvement"

    return {
        "score": score,
        "grade": grade,
        "feedback": " | ".join(feedback_points) if feedback_points else "Solid answer with clear structure.",
        "word_count": word_count
    }

# ─────────────────────────────────────────────
# ROUTES
# ─────────────────────────────────────────────

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/api/upload-resume', methods=['POST'])
def upload_resume():
    if 'resume' not in request.files:
        return jsonify({"error": "No file provided"}), 400
    file = request.files['resume']
    if file.filename == '':
        return jsonify({"error": "No file selected"}), 400
    if not allowed_file(file.filename):
        return jsonify({"error": "Allowed formats: PDF, DOCX, TXT"}), 400

    filename = secure_filename(file.filename)
    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S_')
    filename = timestamp + filename
    filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
    file.save(filepath)

    raw_text = extract_text_from_file(filepath)
    if not raw_text or len(raw_text) < 50:
        return jsonify({"error": "Could not extract readable text from the file."}), 400

    parsed_data = parse_resume(raw_text)

    db = get_db()
    cursor = db.execute(
        'INSERT INTO resumes (filename, raw_text, parsed_data, score) VALUES (?, ?, ?, ?)',
        (filename, raw_text, json.dumps(parsed_data), parsed_data['completeness_score'])
    )
    db.commit()
    resume_id = cursor.lastrowid

    return jsonify({
        "success": True,
        "resume_id": resume_id,
        "filename": file.filename,
        "parsed_data": parsed_data
    })

@app.route('/api/analyze', methods=['POST'])
def analyze_resume():
    data = request.get_json()
    resume_id = data.get('resume_id')
    job_description = data.get('job_description', '').strip()

    if not resume_id or not job_description:
        return jsonify({"error": "Resume ID and job description are required"}), 400

    db = get_db()
    resume = db.execute('SELECT * FROM resumes WHERE id = ?', (resume_id,)).fetchone()
    if not resume:
        return jsonify({"error": "Resume not found"}), 404

    parsed_data = json.loads(resume['parsed_data'])
    analysis = analyze_against_job(resume['raw_text'], job_description, parsed_data)

    db.execute(
        '''INSERT INTO analyses (resume_id, job_description, match_score, strengths,
           weaknesses, recommendations, keywords_matched, keywords_missing)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?)''',
        (resume_id, job_description, analysis['match_score'],
         json.dumps(analysis['strengths']), json.dumps(analysis['weaknesses']),
         json.dumps(analysis['recommendations']),
         json.dumps(analysis['keywords_matched']),
         json.dumps(analysis['keywords_missing']))
    )
    db.commit()

    return jsonify({"success": True, "analysis": analysis, "parsed_data": parsed_data})

@app.route('/api/generate-questions', methods=['POST'])
def generate_questions():
    data = request.get_json()
    resume_id = data.get('resume_id')
    job_role = data.get('job_role', 'Software Engineer').strip()

    if not resume_id:
        return jsonify({"error": "Resume ID required"}), 400

    db = get_db()
    resume = db.execute('SELECT * FROM resumes WHERE id = ?', (resume_id,)).fetchone()
    if not resume:
        return jsonify({"error": "Resume not found"}), 404

    parsed_data = json.loads(resume['parsed_data'])
    all_skills = parsed_data.get('all_skills', [])
    experience = parsed_data.get('total_experience_years', 0)
    questions = generate_interview_questions(job_role, all_skills, experience)

    session_cursor = db.execute(
        'INSERT INTO interview_sessions (resume_id, job_role, questions) VALUES (?, ?, ?)',
        (resume_id, job_role, json.dumps(questions))
    )
    db.commit()

    return jsonify({
        "success": True,
        "session_id": session_cursor.lastrowid,
        "job_role": job_role,
        "questions": questions
    })

@app.route('/api/evaluate-answer', methods=['POST'])
def evaluate_answer_route():
    data = request.get_json()
    question = data.get('question', '')
    answer = data.get('answer', '')
    job_role = data.get('job_role', 'professional')

    if not question or not answer:
        return jsonify({"error": "Question and answer are required"}), 400

    result = evaluate_answer(question, answer, job_role)
    return jsonify({"success": True, "evaluation": result})

@app.route('/api/submit-interview', methods=['POST'])
def submit_interview():
    data = request.get_json()
    session_id = data.get('session_id')
    answers = data.get('answers', {})

    if not session_id:
        return jsonify({"error": "Session ID required"}), 400

    db = get_db()
    session = db.execute('SELECT * FROM interview_sessions WHERE id = ?', (session_id,)).fetchone()
    if not session:
        return jsonify({"error": "Session not found"}), 404

    questions_data = json.loads(session['questions'])
    all_questions = []
    for category, qs in questions_data.items():
        for q in qs:
            all_questions.append((category, q))

    evaluations = []
    total_score = 0
    for i, (cat, q) in enumerate(all_questions):
        ans = answers.get(str(i), "")
        ev = evaluate_answer(q, ans, session['job_role'])
        evaluations.append({
            "category": cat,
            "question": q,
            "answer": ans,
            "evaluation": ev
        })
        total_score += ev['score']

    avg_score = round(total_score / len(all_questions)) if all_questions else 0

    overall_feedback = []
    if avg_score >= 8: overall_feedback.append("Outstanding performance! You're well-prepared for this role.")
    elif avg_score >= 6: overall_feedback.append("Good performance with some areas to improve.")
    elif avg_score >= 4: overall_feedback.append("Average performance. Focus on structuring your answers better.")
    else: overall_feedback.append("Needs significant improvement. Practice with the STAR method.")

    overall_feedback.append("Tip: Record yourself answering questions to improve delivery.")
    overall_feedback.append("Research the company deeply before your actual interview.")

    feedback_data = {"overall": overall_feedback, "per_question": evaluations}

    db.execute(
        'UPDATE interview_sessions SET answers = ?, feedback = ?, overall_score = ? WHERE id = ?',
        (json.dumps(answers), json.dumps(feedback_data), avg_score, session_id)
    )
    db.commit()

    return jsonify({
        "success": True,
        "overall_score": avg_score,
        "feedback": feedback_data,
        "total_questions": len(all_questions)
    })

@app.route('/api/history', methods=['GET'])
def get_history():
    db = get_db()
    resumes = db.execute(
        'SELECT id, filename, score, uploaded_at FROM resumes ORDER BY uploaded_at DESC LIMIT 10'
    ).fetchall()
    return jsonify({"resumes": [dict(r) for r in resumes]})

# ─────────────────────────────────────────────
# ENTRY POINT
# ─────────────────────────────────────────────

if __name__ == '__main__':
    os.makedirs('uploads', exist_ok=True)
    init_db()
    print("🚀 AI Resume & Interview Analyzer running at http://127.0.0.1:5000")
    app.run(debug=True, port=5000)
