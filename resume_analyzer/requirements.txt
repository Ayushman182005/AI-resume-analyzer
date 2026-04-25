/* ═══════════════════════════════════════════
   ResumeAI — Frontend Application Logic
═══════════════════════════════════════════ */

// ── State ──────────────────────────────────
let state = {
  resumeId: null,
  parsedData: null,
  sessionId: null,
  questions: [],         // flat array: {category, text}
  answers: {},
  currentQ: 0,
  jobRole: ""
};

// ── Tab Navigation ──────────────────────────
document.querySelectorAll('.tab-btn').forEach(btn => {
  btn.addEventListener('click', () => goToTab(btn.dataset.tab));
});

function goToTab(name) {
  document.querySelectorAll('.tab-btn').forEach(b => b.classList.toggle('active', b.dataset.tab === name));
  document.querySelectorAll('.tab-panel').forEach(p => p.classList.toggle('active', p.id === `tab-${name}`));
  if (name === 'history') loadHistory();
  window.scrollTo({ top: 0, behavior: 'smooth' });
}

// ── Toast ───────────────────────────────────
function showToast(msg, type = 'info') {
  const t = document.getElementById('toast');
  t.textContent = msg;
  t.className = `toast show ${type}`;
  setTimeout(() => { t.classList.remove('show'); }, 3500);
}

// ── Loading helpers ──────────────────────────
function setLoading(btnId, loaderId, loading) {
  const btn = document.getElementById(btnId);
  const loader = document.getElementById(loaderId);
  if (btn) btn.disabled = loading;
  if (loader) loader.classList.toggle('hidden', !loading);
}

// ── File Upload ──────────────────────────────
const uploadZone = document.getElementById('uploadZone');
const resumeFile = document.getElementById('resumeFile');

uploadZone.addEventListener('dragover', e => { e.preventDefault(); uploadZone.classList.add('drag-over'); });
uploadZone.addEventListener('dragleave', () => uploadZone.classList.remove('drag-over'));
uploadZone.addEventListener('drop', e => {
  e.preventDefault(); uploadZone.classList.remove('drag-over');
  const file = e.dataTransfer.files[0];
  if (file) setFile(file);
});
uploadZone.addEventListener('click', () => resumeFile.click());
resumeFile.addEventListener('change', e => { if (e.target.files[0]) setFile(e.target.files[0]); });

function setFile(file) {
  resumeFile._file = file;
  document.getElementById('fileName').textContent = file.name;
  document.getElementById('fileInfo').classList.remove('hidden');
  document.getElementById('uploadBtn').disabled = false;
}

function clearFile() {
  resumeFile.value = '';
  resumeFile._file = null;
  document.getElementById('fileInfo').classList.add('hidden');
  document.getElementById('uploadBtn').disabled = true;
  document.getElementById('uploadResults').classList.add('hidden');
  state.resumeId = null;
}

async function uploadResume() {
  const file = resumeFile._file || resumeFile.files[0];
  if (!file) return showToast('Please select a file first', 'error');

  setLoading('uploadBtn', 'uploadLoader', true);
  const formData = new FormData();
  formData.append('resume', file);

  try {
    const res = await fetch('/api/upload-resume', { method: 'POST', body: formData });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || 'Upload failed');

    state.resumeId = data.resume_id;
    state.parsedData = data.parsed_data;
    renderUploadResults(data.parsed_data);
    showToast('Resume analyzed successfully!', 'success');
  } catch (err) {
    showToast(err.message, 'error');
  } finally {
    setLoading('uploadBtn', 'uploadLoader', false);
  }
}

function renderUploadResults(d) {
  const el = id => document.getElementById(id);

  el('uploadResults').classList.remove('hidden');
  el('completenessScore').textContent = `${d.completeness_score}/100`;

  // Contact
  const contactList = el('contactList');
  contactList.innerHTML = '';
  for (const [k, v] of Object.entries(d.contact || {})) {
    if (v) contactList.innerHTML += `<li><strong>${k}:</strong> ${v}</li>`;
  }
  if (!contactList.innerHTML) contactList.innerHTML = '<li>No contact info detected</li>';

  // Education & Experience
  el('educationLevel').textContent = d.education_level || '—';
  el('experienceYears').textContent = `${d.total_experience_years} year(s) of experience · ${d.word_count} words`;

  // Sections
  const sectionTags = el('sectionTags');
  sectionTags.innerHTML = (d.sections_found || []).map(s => `<span class="tag">${s}</span>`).join('');

  // Skills
  const skillsGrid = el('skillsGrid');
  skillsGrid.innerHTML = '';
  for (const [cat, skills] of Object.entries(d.skills || {})) {
    skills.forEach(s => {
      skillsGrid.innerHTML += `<span class="skill-tag ${cat}">${s}</span>`;
    });
  }
  if (!skillsGrid.innerHTML) skillsGrid.innerHTML = '<span class="tag">No technical skills detected</span>';
}

// ── Job Analysis ─────────────────────────────
async function analyzeResume() {
  if (!state.resumeId) return showToast('Please upload a resume first', 'error');
  const jd = document.getElementById('jobDescription').value.trim();
  if (jd.length < 50) return showToast('Please enter a meaningful job description (50+ chars)', 'error');

  setLoading('analyzeLoader', 'analyzeLoader', true);
  document.querySelector('[onclick="analyzeResume()"]').disabled = true;

  try {
    const res = await fetch('/api/analyze', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ resume_id: state.resumeId, job_description: jd })
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || 'Analysis failed');
    renderAnalysis(data.analysis);
    showToast('Analysis complete!', 'success');
  } catch (err) {
    showToast(err.message, 'error');
  } finally {
    document.querySelector('[onclick="analyzeResume()"]').disabled = false;
    document.getElementById('analyzeLoader').classList.add('hidden');
  }
}

function renderAnalysis(a) {
  const el = id => document.getElementById(id);
  el('analyzeResults').classList.remove('hidden');

  // Animated ring
  const circumference = 2 * Math.PI * 50; // r=50
  const pct = a.match_score;
  const fill = (pct / 100) * circumference;
  el('matchRingFill').style.strokeDasharray = `${fill} ${circumference}`;
  el('matchPct').textContent = `${pct}%`;

  // Verdict
  let verdict = '', color = '';
  if (pct >= 75) { verdict = '🎯 Excellent Match'; color = 'var(--green)'; }
  else if (pct >= 50) { verdict = '✅ Good Match'; color = 'var(--accent2)'; }
  else if (pct >= 30) { verdict = '⚡ Partial Match'; color = 'var(--yellow)'; }
  else { verdict = '⚠ Low Match'; color = 'var(--red)'; }
  el('matchVerdict').textContent = verdict;
  el('matchVerdict').style.color = color;

  // Lists
  el('strengthsList').innerHTML = (a.strengths || []).map(s => `<li>${s}</li>`).join('');
  el('weaknessesList').innerHTML = (a.weaknesses || []).map(w => `<li>${w}</li>`).join('');

  // Keywords
  el('matchedCount').textContent = a.keywords_matched.length;
  el('missingCount').textContent = a.keywords_missing.length;
  el('matchedKeywords').innerHTML = a.keywords_matched.map(k => `<span class="tag matched">${k}</span>`).join('');
  el('missingKeywords').innerHTML = a.keywords_missing.map(k => `<span class="tag missing">${k}</span>`).join('');

  // Recommendations
  el('recsList').innerHTML = (a.recommendations || []).map(r => `<li>${r}</li>`).join('');

  el('analyzeResults').scrollIntoView({ behavior: 'smooth', block: 'start' });
}

// ── Interview ────────────────────────────────
async function generateQuestions() {
  if (!state.resumeId) return showToast('Please upload a resume first', 'error');
  const role = document.getElementById('jobRole').value.trim() || 'Software Engineer';
  state.jobRole = role;

  document.getElementById('questionsLoader').classList.remove('hidden');
  document.querySelector('[onclick="generateQuestions()"]').disabled = true;

  try {
    const res = await fetch('/api/generate-questions', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ resume_id: state.resumeId, job_role: role })
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || 'Failed to generate questions');

    state.sessionId = data.session_id;

    // Flatten questions into array
    state.questions = [];
    for (const [cat, qs] of Object.entries(data.questions || {})) {
      qs.forEach(q => state.questions.push({ category: cat, text: q }));
    }
    state.currentQ = 0;
    state.answers = {};

    document.getElementById('interviewSetup').classList.add('hidden');
    document.getElementById('interviewPanel').classList.remove('hidden');
    renderQuestion();
    showToast(`${state.questions.length} questions generated!`, 'success');
  } catch (err) {
    showToast(err.message, 'error');
  } finally {
    document.getElementById('questionsLoader').classList.add('hidden');
    document.querySelector('[onclick="generateQuestions()"]').disabled = false;
  }
}

function renderQuestion() {
  const q = state.questions[state.currentQ];
  const total = state.questions.length;
  const idx = state.currentQ;

  document.getElementById('progressText').textContent = `Question ${idx + 1} of ${total}`;
  document.getElementById('progressFill').style.width = `${((idx + 1) / total) * 100}%`;
  document.getElementById('qCategory').textContent = q.category.replace(/_/g, ' ').toUpperCase();
  document.getElementById('qText').textContent = q.text;
  document.getElementById('answerText').value = state.answers[idx] || '';
  document.getElementById('wordCounter').textContent = wordCount(state.answers[idx] || '') + ' words';
  document.getElementById('liveFeedback').classList.add('hidden');
  document.getElementById('prevBtn').disabled = idx === 0;
  document.getElementById('nextBtn').style.display = idx < total - 1 ? 'inline-flex' : 'none';
  document.getElementById('submitInterviewBtn').style.display = idx === total - 1 ? 'inline-flex' : 'none';
}

document.getElementById('answerText').addEventListener('input', function () {
  const wc = wordCount(this.value);
  document.getElementById('wordCounter').textContent = `${wc} words`;
  state.answers[state.currentQ] = this.value;
});

function wordCount(text) {
  return text.trim() ? text.trim().split(/\s+/).length : 0;
}

async function evaluateCurrentAnswer() {
  const answer = document.getElementById('answerText').value.trim();
  const q = state.questions[state.currentQ];

  try {
    const res = await fetch('/api/evaluate-answer', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ question: q.text, answer, job_role: state.jobRole })
    });
    const data = await res.json();
    const ev = data.evaluation;
    const fb = document.getElementById('liveFeedback');
    fb.classList.remove('hidden');
    document.getElementById('fbScore').textContent = `${ev.score}/10`;
    const gradeEl = document.getElementById('fbGrade');
    gradeEl.textContent = ev.grade;
    gradeEl.className = `fb-grade ${ev.grade}`;
    document.getElementById('fbText').textContent = ev.feedback;
  } catch (err) {
    showToast('Evaluation failed', 'error');
  }
}

function prevQuestion() {
  if (state.currentQ > 0) {
    state.answers[state.currentQ] = document.getElementById('answerText').value;
    state.currentQ--;
    renderQuestion();
  }
}

function nextQuestion() {
  state.answers[state.currentQ] = document.getElementById('answerText').value;
  if (state.currentQ < state.questions.length - 1) {
    state.currentQ++;
    renderQuestion();
  }
}

async function submitInterview() {
  state.answers[state.currentQ] = document.getElementById('answerText').value;

  try {
    const res = await fetch('/api/submit-interview', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ session_id: state.sessionId, answers: state.answers })
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || 'Submit failed');
    renderInterviewResults(data);
  } catch (err) {
    showToast(err.message, 'error');
  }
}

function renderInterviewResults(data) {
  document.getElementById('interviewPanel').classList.add('hidden');
  document.getElementById('interviewResults').classList.remove('hidden');

  const score = data.overall_score;
  const circle = document.getElementById('finalScoreCircle');
  circle.textContent = `${score}/10`;
  circle.style.background = score >= 8 ? 'var(--green)' : score >= 6 ? 'var(--accent)' : score >= 4 ? 'var(--yellow)' : 'var(--red)';
  circle.style.color = score >= 4 ? '#000' : '#fff';

  document.getElementById('finalScoreTitle').textContent =
    score >= 8 ? 'Outstanding Performance!' : score >= 6 ? 'Good Performance' : score >= 4 ? 'Average Performance' : 'Needs Improvement';
  document.getElementById('finalScoreSub').textContent = data.feedback.overall[0] || '';

  const perQ = document.getElementById('perQuestionResults');
  perQ.innerHTML = '';
  (data.feedback.per_question || []).forEach((item, i) => {
    const ev = item.evaluation;
    perQ.innerHTML += `
      <div class="per-q-item">
        <div class="per-q-meta">
          <span class="per-q-cat">${item.category.replace(/_/g, ' ')}</span>
          <span class="per-q-score">${ev.score}/10 · ${ev.grade}</span>
        </div>
        <p class="per-q-q">Q${i + 1}: ${item.question}</p>
        <p class="per-q-fb">${ev.feedback}</p>
      </div>`;
  });

  document.getElementById('interviewResults').scrollIntoView({ behavior: 'smooth' });
}

function resetInterview() {
  state.sessionId = null;
  state.questions = [];
  state.answers = {};
  state.currentQ = 0;
  document.getElementById('interviewResults').classList.add('hidden');
  document.getElementById('interviewPanel').classList.add('hidden');
  document.getElementById('interviewSetup').classList.remove('hidden');
  document.getElementById('jobRole').value = '';
}

// ── History ──────────────────────────────────
async function loadHistory() {
  try {
    const res = await fetch('/api/history');
    const data = await res.json();
    const list = document.getElementById('historyList');
    if (!data.resumes || !data.resumes.length) {
      list.innerHTML = '<div class="empty-state">No resumes uploaded yet.</div>';
      return;
    }
    list.innerHTML = data.resumes.map(r => `
      <div class="history-item">
        <div>
          <div class="h-name">${r.filename.replace(/^\d{8}_\d{6}_/, '')}</div>
          <div class="h-date">${new Date(r.uploaded_at).toLocaleString()}</div>
        </div>
        <div class="h-score">${r.score}/100</div>
      </div>`).join('');
  } catch (err) {
    document.getElementById('historyList').innerHTML = '<div class="empty-state">Failed to load history.</div>';
  }
}
