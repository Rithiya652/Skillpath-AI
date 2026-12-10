const API = "/api";
let token = localStorage.getItem("skillpath_token");
let authMode = "login";
let currentProfile = null;

const $ = (selector) => document.querySelector(selector);
const $$ = (selector) => [...document.querySelectorAll(selector)];

async function api(path, options = {}) {
  const headers = {"Content-Type": "application/json", ...(options.headers || {})};
  if (token) headers.Authorization = `Bearer ${token}`;
  const response = await fetch(API + path, {...options, headers});
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.error || "Request failed");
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
    $("#completedCount").textContent = completed;
    $("#memoryCount").textContent = memories.memories.length;
    $("#latestScore").textContent = assessment.results[0] ? `${assessment.results[0].score}%` : "—";
    $("#heroProgress").textContent = `${completed ? Math.min(completed * 20, 100) : 0}%`;
    $("#heroProgressBar").style.width = `${completed ? Math.min(completed * 20, 100) : 0}%`;
    const recent = tasks.tasks.slice(0, 5);
    $("#dashboardTasks").innerHTML = recent.length
      ? recent.map((task) => `<div class="task-card"><div><b>${escapeHtml(task.title)}</b><p>${escapeHtml(task.description || "Learning task")}</p></div><span class="tag">${escapeHtml(task.status)}</span></div>`).join("")
      : "<p>No tasks yet. Open Daily Tasks to add one.</p>";
  } catch (error) {
    toast(error.message);
  }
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
    const data = await api("/assistant/history");
    $("#chatMessages").innerHTML = data.history.map((turn) =>
      `<div class="message ${turn.role}">${escapeHtml(turn.content)}</div>`
    ).join("") || '<div class="message assistant">Hi! What would you like to achieve, and how much do you already know about the subject?</div>';
  } catch (error) { toast(error.message); }
}

$("#chatForm").addEventListener("submit", async (event) => {
  event.preventDefault();
  const input = $("#chatInput");
  const message = input.value.trim();
  if (!message) return;
  $("#chatMessages").insertAdjacentHTML("beforeend", `<div class="message user">${escapeHtml(message)}</div>`);
  input.value = "";
  try {
    const data = await api("/assistant/chat", {method: "POST", body: JSON.stringify({message})});
    $("#chatMessages").insertAdjacentHTML("beforeend", `<div class="message assistant">${escapeHtml(data.reply)}</div>`);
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
    $("#taskList").innerHTML = data.tasks.length ? data.tasks.map((task) =>
      `<article class="task-card"><div><span class="tag">${escapeHtml(task.stage)}</span><h3>${escapeHtml(task.title)}</h3><p>${escapeHtml(task.description || "")}</p></div><div class="task-actions">
      <button class="btn" data-task-action="started" data-task-id="${task._id}">Start</button>
      <button class="btn primary" data-task-action="completed" data-task-id="${task._id}">Complete</button>
      <button class="btn" data-task-action="skipped" data-task-id="${task._id}">Skip</button>
      </div></article>`
    ).join("") : '<div class="panel">No tasks yet. Add a daily task to begin.</div>';
    $$("[data-task-action]").forEach((button) => button.addEventListener("click", () => updateTask(button.dataset.taskId, button.dataset.taskAction)));
  } catch (error) { toast(error.message); }
}

async function updateTask(id, status) {
  try {
    await api(`/tasks/${id}`, {method:"PUT", body:JSON.stringify({status, reason: status === "skipped" ? "Skipped from dashboard" : ""})});
    toast(status === "completed" ? "Task completed and progress saved" : `Task marked ${status}`);
    await loadTasks();
    await loadDashboard();
  } catch (error) { toast(error.message); }
}

$("#addTask").addEventListener("click", async () => {
  const title = prompt("Task title");
  if (!title) return;
  try {
    await api("/tasks", {method:"POST", body:JSON.stringify({title, description:"A focused 20-minute learning activity", duration_minutes:20, difficulty:"beginner"})});
    toast("Task added");
    await loadTasks();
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
    await api("/feedback", {method:"POST", body:JSON.stringify(data)});
    toast("Feedback saved and preferences updated");
    event.target.reset();
    await loadFeedback();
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
      $("#comparison").innerHTML = '<div class="panel">Capture Session 1, then Session 5 after creating memories and completing tasks.</div>';
      return;
    }
    const c = data.comparison;
    $("#comparison").innerHTML = `
      <article class="compare-card"><span class="eyebrow">SESSION 1</span><h3>${c.session_1.memory_count} memories</h3><p>${c.session_1.completed_tasks} completed tasks</p></article>
      <article class="compare-card"><span class="eyebrow">SESSION 5</span><h3>${c.session_5.memory_count} memories</h3><p>${c.session_5.completed_tasks} completed tasks</p></article>
      <article class="panel" style="grid-column:1/-1"><b>What changed</b><p>${escapeHtml(c.what_changed)}</p></article>`;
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
