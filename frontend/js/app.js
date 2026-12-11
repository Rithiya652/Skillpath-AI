const API = "/api";
let token = localStorage.getItem("skillpath_token");
let authMode = "login";
let currentProfile = null;
let assessmentChart = null;
let chatSessionId = sessionStorage.getItem("skillpath_chat_session");
if (!chatSessionId) {
  chatSessionId = crypto.randomUUID();
  sessionStorage.setItem("skillpath_chat_session", chatSessionId);
}

const $ = (selector) => document.querySelector(selector);
const $$ = (selector) => [...document.querySelectorAll(selector)];

async function api(path, options = {}) {
  const headers = {"Content-Type": "application/json", ...(options.headers || {})};
  if (token) headers.Authorization = `Bearer ${token}`;
  const response = await fetch(API + path, {...options, headers});
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    if (response.status === 401 && token) {
      token = null;
      localStorage.removeItem("skillpath_token");
      localStorage.removeItem("skillpath_user");
      sessionStorage.removeItem("skillpath_chat_session");
      $("#publicActions").classList.remove("hidden");
      $("#appActions").classList.add("hidden");
      showView("login");
    }
    throw new Error(data.error || "Request failed");
  }
  return data;
}

function toast(message) {
  const element = $("#toast");
  element.textContent = message;
  element.classList.add("show");
  setTimeout(() => element.classList.remove("show"), 2600);
}

function showView(name) {
  $$("#landingView, #authView, #appView").forEach((view) => view.classList.add("hidden"));
  if (name === "landing") $("#landingView").classList.remove("hidden");
  if (name === "login" || name === "register") {
    authMode = name;
    $("#authView").classList.remove("hidden");
    $("#registerFields").classList.toggle("hidden", name !== "register");
    $("#authEyebrow").textContent = name === "register" ? "START YOUR PATH" : "WELCOME BACK";
    $("#authTitle").textContent = name === "register" ? "Create your account" : "Log in to your path";
    $("#authSubmit").textContent = name === "register" ? "Create account" : "Log in";
    $("#authSwitch").textContent = name === "register" ? "Already have an account? Log in" : "New here? Create an account";
  }
  if (name === "app") $("#appView").classList.remove("hidden");
}

$$("[data-view]").forEach((button) => button.addEventListener("click", () => showView(button.dataset.view)));

$("#authSwitch").addEventListener("click", () => showView(authMode === "login" ? "register" : "login"));

// Authentication
$("#authForm").addEventListener("submit", async (event) => {
  event.preventDefault();
  $("#authError").textContent = "";
  const body = {
    email: $("#email").value.trim(),
    password: $("#password").value,
  };
  if (authMode === "register") body.full_name = $("#fullName").value.trim();
  try {
    const data = await api(authMode === "register" ? "/auth/register" : "/auth/login", {
      method: "POST",
      body: JSON.stringify(body),
    });
    token = data.token;
    localStorage.setItem("skillpath_token", token);
    localStorage.setItem("skillpath_user", JSON.stringify(data.user));
    await enterApp();
  } catch (error) {
    $("#authError").textContent = error.message;
  }
});

$("#logoutBtn").addEventListener("click", async () => {
  try { await api("/auth/logout", {method: "POST"}); } catch (_) {}
  token = null;
  localStorage.removeItem("skillpath_token");
  localStorage.removeItem("skillpath_user");
  sessionStorage.removeItem("skillpath_chat_session");
  showView("landing");
  $("#publicActions").classList.remove("hidden");
  $("#appActions").classList.add("hidden");
});

async function enterApp() {
  $("#publicActions").classList.add("hidden");
  $("#appActions").classList.remove("hidden");
  showView("app");
  await loadDashboard();
}

async function loadDashboard() {
  try {
    const me = await api("/auth/me");
    currentProfile = me.profile;
    const user = me.user;
    $("#navName").textContent = user.full_name;
    $("#welcomeTitle").textContent = `Good to see you, ${user.full_name.split(" ")[0]}`;
    $("#onboardingBanner").classList.toggle("hidden", Boolean(currentProfile));
    if (!currentProfile) {
      showAppPage("onboarding");
    }
    const [tasks, memories, assessment] = await Promise.all([
      api("/tasks"),
      api("/memory"),
      api("/assessment/results"),
    ]);
    const completed = tasks.tasks.filter((task) => task.status === "completed").length;
    const progress = tasks.tasks.length ? Math.round((completed / tasks.tasks.length) * 100) : 0;
    $("#completedCount").textContent = completed;
    $("#memoryCount").textContent = memories.memories.length;
    $("#latestScore").textContent = assessment.results[0] ? `${assessment.results[0].score}%` : "—";
    $("#heroProgress").textContent = `${progress}%`;
    $("#heroProgressBar").style.width = `${progress}%`;
    $("#progressSummary").textContent = tasks.tasks.length
      ? `${completed} of ${tasks.tasks.length} tasks completed.`
      : "Generate daily tasks from your roadmap to start tracking progress.";
    const recent = tasks.tasks.slice(0, 5);
    $("#dashboardTasks").innerHTML = recent.length
      ? recent.map((task) => `<div class="task-card"><div><b>${escapeHtml(task.title)}</b><p>${escapeHtml(task.description || "Learning task")}</p></div><span class="tag">${escapeHtml(task.status)}</span></div>`).join("")
      : "<p>No tasks yet. Open Daily Tasks to add one.</p>";
    renderAssessmentChart(assessment.results);
  } catch (error) {
    toast(error.message);
  }
}

function renderAssessmentChart(results) {
  const canvas = $("#assessmentChart");
  const fallback = $("#assessmentChartFallback");
  if (!results.length) {
    if (assessmentChart) assessmentChart.destroy();
    assessmentChart = null;
    canvas.classList.add("hidden");
    fallback.classList.remove("hidden");
    fallback.textContent = "Complete an assessment to see your scores here.";
    return;
  }
  const ordered = [...results].reverse();
  if (!window.Chart) {
    canvas.classList.add("hidden");
    fallback.classList.remove("hidden");
    fallback.textContent = `Assessment scores: ${ordered.map((item) => `${item.score}%`).join(", ")}`;
    return;
  }
  canvas.classList.remove("hidden");
  fallback.classList.add("hidden");
  if (assessmentChart) assessmentChart.destroy();
  assessmentChart = new Chart(canvas, {
    type: "line",
    data: {
      labels: ordered.map((item) => new Date(item.created_at).toLocaleDateString()),
      datasets: [{
        label: "Assessment score",
        data: ordered.map((item) => item.score),
        borderColor: "#315ee7",
        backgroundColor: "rgba(49, 94, 231, .12)",
        pointBackgroundColor: "#315ee7",
        fill: true,
        tension: .3,
      }],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      scales: {y: {min: 0, max: 100, ticks: {callback: (value) => `${value}%`}}},
      plugins: {legend: {display: false}},
    },
  });
}

function showAppPage(name) {
  $$(".app-page").forEach((page) => page.classList.add("hidden"));
  const target = $(`#${name}Page`);
  if (target) target.classList.remove("hidden");
  $$(".side-link").forEach((link) => link.classList.toggle("active", link.dataset.app === name));
  if (name === "roadmap") loadRoadmap();
  if (name === "tasks") loadTasks();
  if (name === "assessment") startAssessment();
  if (name === "memory") loadMemories();
  if (name === "feedback") loadFeedback();
  if (name === "assistant") loadChat();
  if (name === "demo") loadComparison();
}

$$("[data-app]").forEach((button) => button.addEventListener("click", () => showAppPage(button.dataset.app)));

$("#onboardingForm").addEventListener("submit", async (event) => {
  event.preventDefault();
  const data = Object.fromEntries(new FormData(event.target));
  try {
    await api("/profile/onboarding", {method: "POST", body: JSON.stringify(data)});
    toast("Onboarding saved. Your profile is ready.");
    await loadDashboard();
    showAppPage("roadmap");
  } catch (error) { toast(error.message); }
});

async function loadChat() {
  try {
    const data = await api(`/assistant/history?session_id=${encodeURIComponent(chatSessionId)}`);
    $("#chatMessages").innerHTML = data.history.map((turn) => {
      const provider = turn.provider ? `<small class="provider-label">${providerLabel(turn.provider)}</small>` : "";
      return `<div class="message ${turn.role}">${escapeHtml(turn.content)}${provider}</div>`;
    }).join("") || '<div class="message assistant">Hi! What would you like to achieve, and how much do you already know about the subject?</div>';
    $("#chatMessages").scrollTop = $("#chatMessages").scrollHeight;
  } catch (error) { toast(error.message); }
}

function providerLabel(provider) {
  return provider === "openai" ? "OpenAI response" : "Built-in local guidance";
}

$("#chatForm").addEventListener("submit", async (event) => {
  event.preventDefault();
  const input = $("#chatInput");
  const message = input.value.trim();
  if (!message) return;
  $("#chatMessages").insertAdjacentHTML("beforeend", `<div class="message user">${escapeHtml(message)}</div>`);
  input.value = "";
  try {
    const data = await api("/assistant/chat", {
      method: "POST",
      body: JSON.stringify({message, session_id: chatSessionId}),
    });
    $("#chatMessages").insertAdjacentHTML("beforeend", `<div class="message assistant">${escapeHtml(data.reply)}<small class="provider-label">${providerLabel(data.provider)}</small></div>`);
    $("#assistantProviderStatus").textContent = data.provider === "openai"
      ? "This response came from OpenAI."
      : "This response came from built-in local guidance. Configure OPENAI_API_KEY to enable OpenAI responses.";
    $("#chatMessages").scrollTop = $("#chatMessages").scrollHeight;
  } catch (error) { toast(error.message); }
});

async function loadRoadmap() {
  try {
    const data = await api("/roadmap");
    renderRoadmap(data.roadmap);
  } catch (error) { toast(error.message); }
}

function renderRoadmap(roadmap) {
  const target = $("#roadmapContent");
  if (!roadmap) {
    target.innerHTML = '<div class="panel">Generate a roadmap after completing onboarding.</div>';
    return;
  }
  target.innerHTML = `<div class="panel" style="margin-bottom:14px"><b>${escapeHtml(roadmap.goal)}</b><p>${escapeHtml(roadmap.adaptive_note)}</p></div>` +
    roadmap.stages.map((stage, index) => `<article class="roadmap-stage"><span class="tag">Stage ${index + 1} • ${escapeHtml(stage.duration)}</span><h3>${escapeHtml(stage.title)}</h3><ul>${stage.topics.map((topic) => `<li>${escapeHtml(topic)}</li>`).join("")}</ul></article>`).join("");
}

$("#generateRoadmap").addEventListener("click", async () => {
  try {
    const data = await api("/roadmap/generate", {method: "POST", body:"{}"});
    renderRoadmap(data.roadmap);
    toast("Roadmap generated");
  } catch (error) { toast(error.message); }
});

async function loadTasks() {
  try {
    const data = await api("/tasks");
    const adapted = data.tasks.find((task) => task.adaptations && task.adaptations.length);
    $("#taskAdaptation").textContent = adapted
      ? `Today's activities reflect your feedback: ${adapted.adaptations.join(", ")}.`
      : "";
    $("#taskList").innerHTML = data.tasks.length ? data.tasks.map((task) =>
      `<article class="task-card"><div><span class="tag">${escapeHtml(task.stage)} · ${task.duration_minutes} min</span><h3>${escapeHtml(task.title)}</h3><p>${escapeHtml(task.description || "")}</p><small class="muted">${escapeHtml(task.status)}</small></div><div class="task-actions">
      <button class="btn" data-task-action="started" data-task-id="${task._id}">Start</button>
      <button class="btn primary" data-task-action="completed" data-task-id="${task._id}">Complete</button>
      <button class="btn" data-task-action="skipped" data-task-id="${task._id}">Skip</button>
      </div></article>`
    ).join("") : '<div class="panel">No tasks yet. Add a daily task to begin.</div>';
    $$("[data-task-action]").forEach((button) => button.addEventListener("click", () => updateTask(button.dataset.taskId, button.dataset.taskAction)));
  } catch (error) { toast(error.message); }
}

async function updateTask(id, status) {
  const reason = status === "skipped" ? prompt("Why are you skipping this task?") : "";
  if (status === "skipped" && !reason?.trim()) return;
  try {
    await api(`/tasks/${id}`, {method:"PUT", body:JSON.stringify({status, reason})});
    toast(status === "completed" ? "Task completed and progress saved" : `Task marked ${status}`);
    await loadTasks();
    await loadDashboard();
  } catch (error) { toast(error.message); }
}

$("#generateTasks").addEventListener("click", async () => {
  try {
    const data = await api("/tasks/generate", {method:"POST", body:"{}"});
    toast(data.message);
    await loadTasks();
    await loadDashboard();
  } catch (error) { toast(error.message); }
});

$("#addTask").addEventListener("click", async () => {
  const title = prompt("Task title");
  if (!title) return;
  try {
    await api("/tasks", {method:"POST", body:JSON.stringify({title, description:"A focused 20-minute learning activity", duration_minutes:20, difficulty:"beginner"})});
    toast("Task added");
    await loadTasks();
    await loadDashboard();
  } catch (error) { toast(error.message); }
});

let assessmentQuestions = [];
async function startAssessment() {
  if (assessmentQuestions.length) return renderAssessment();
  try {
    const data = await api("/assessment/start", {method:"POST", body:"{}"});
    assessmentQuestions = data.questions;
    renderAssessment();
  } catch (error) { toast(error.message); }
}

function renderAssessment() {
  $("#assessmentContent").innerHTML = assessmentQuestions.map((question) =>
    `<div class="assessment-question"><b>${escapeHtml(question.question)}</b>${question.options.map((option, index) =>
      `<label><input type="radio" name="${question.id}" value="${index}"> ${escapeHtml(option)}</label>`).join("")}</div>`
  ).join("") + '<div class="assessment-actions"><button id="submitAssessment" class="btn primary">Submit assessment</button></div>';
  $("#submitAssessment").addEventListener("click", submitAssessment);
}

async function submitAssessment() {
  const answers = {};
  assessmentQuestions.forEach((question) => {
    const selected = $(`input[name="${question.id}"]:checked`);
    if (selected) answers[question.id] = Number(selected.value);
  });
  try {
    const data = await api("/assessment/submit", {method:"POST", body:JSON.stringify({answers})});
    $("#assessmentContent").innerHTML = `<h3>${data.result.score}% — ${escapeHtml(data.result.skill_level)}</h3><p>${escapeHtml(data.recommendation)}</p><p><b>Weak areas:</b> ${data.result.weak_areas.join(", ") || "None identified"}</p>`;
    await loadDashboard();
  } catch (error) { toast(error.message); }
}

async function loadMemories() {
  try {
    const data = await api("/memory");
    $("#memoryList").innerHTML = data.memories.length ? data.memories.map((memory) =>
      `<article class="memory-card"><div><span class="tag">${escapeHtml(memory.category)}</span><h3>${escapeHtml(memory.key)}</h3><p>${escapeHtml(memory.value)}</p></div><button class="btn" data-delete-memory="${memory._id}">Delete</button></article>`
    ).join("") : '<div class="panel">No saved memories yet.</div>';
    $$("[data-delete-memory]").forEach((button) => button.addEventListener("click", () => deleteMemory(button.dataset.deleteMemory)));
  } catch (error) { toast(error.message); }
}

$("#addMemory").addEventListener("click", async () => {
  const key = prompt("Memory name");
  if (!key) return;
  const value = prompt("Memory value");
  if (!value) return;
  try {
    await api("/memory", {method:"POST", body:JSON.stringify({key,value,category:"preference"})});
    await loadMemories();
  } catch (error) { toast(error.message); }
});

async function deleteMemory(id) {
  if (!confirm("Delete this saved memory?")) return;
  try {
    await api(`/memory/${id}`, {method:"DELETE"});
    toast("Memory deleted");
    await loadMemories();
  } catch (error) { toast(error.message); }
}

$("#feedbackForm").addEventListener("submit", async (event) => {
  event.preventDefault();
  const data = Object.fromEntries(new FormData(event.target));
  try {
    const result = await api("/feedback", {method:"POST", body:JSON.stringify(data)});
    toast(result.adaptations.length ? result.adaptations.join(" ") : "Feedback saved");
    event.target.reset();
    await loadFeedback();
    await loadDashboard();
  } catch (error) { toast(error.message); }
});

async function loadFeedback() {
  try {
    const data = await api("/feedback/history");
    $("#feedbackHistory").innerHTML = data.feedback.map((item) =>
      `<article class="history-card"><div><span class="tag">${escapeHtml(item.category)}</span><p>${escapeHtml(item.content)}</p></div><small>${new Date(item.created_at).toLocaleString()}</small></article>`
    ).join("");
  } catch (error) { toast(error.message); }
}

$$("[data-session]").forEach((button) => button.addEventListener("click", () => captureSession(button.dataset.session)));

async function captureSession(number) {
  try {
    await api("/demo/session", {method:"POST", body:JSON.stringify({session:Number(number)})});
    toast(`Session ${number} captured`);
    await loadComparison();
  } catch (error) { toast(error.message); }
}

async function loadComparison() {
  try {
    const data = await api("/demo/comparison");
    if (!data.comparison) {
      $("#comparison").innerHTML = `<div class="panel">${escapeHtml(data.message || "Capture Session 1 and Session 5 to compare your progress.")}</div>`;
      return;
    }
    const c = data.comparison;
    const renderSnapshot = (label, session) => `
      <article class="compare-card">
        <span class="eyebrow">${label}</span>
        <h3>${session.memory_count} memories</h3>
        <p>${session.completed_tasks} of ${session.total_tasks} tasks complete</p>
        <p>${session.feedback_count} feedback items</p>
        <p>Assessment: ${session.assessment_score == null ? "Not taken" : `${session.assessment_score}%`}</p>
        <b>Feedback</b>
        <ul>${session.feedback.length ? session.feedback.map((item) => `<li>${escapeHtml(item.category)}: ${escapeHtml(item.content)}</li>`).join("") : "<li>No feedback recorded</li>"}</ul>
      </article>`;
    $("#comparison").innerHTML = `
      ${renderSnapshot("SESSION 1", c.session_1)}
      ${renderSnapshot("SESSION 5", c.session_5)}
      <article class="panel comparison-summary"><b>What changed</b><p>${escapeHtml(c.what_changed)}</p>
        <b>Adaptations applied to later guidance</b>
        <ul>${c.changes_applied.map((change) => `<li>${escapeHtml(change)}</li>`).join("")}</ul>
      </article>`;
  } catch (error) { toast(error.message); }
}

function escapeHtml(value) {
  return String(value ?? "").replace(/[&<>"']/g, (character) => ({
    "&":"&amp;", "<":"&lt;", ">":"&gt;", '"':"&quot;", "'":"&#039;"
  })[character]);
}

async function boot() {
  if (token) {
    try {
      await enterApp();
      return;
    } catch (_) {
      token = null;
      localStorage.removeItem("skillpath_token");
    }
  }
  showView("landing");
}

boot();
