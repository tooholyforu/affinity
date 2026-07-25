const $ = (selector) => document.querySelector(selector);
const $$ = (selector) => [...document.querySelectorAll(selector)];
const state = {
  step: 0,
  safetyReturnStep: 12,
  lastResult: null,
  inviteToken: new URLSearchParams(window.location.search).get("invite"),
  pendingAction: null,
  planExpanded: false,
  publicBase: window.location.origin,
  values: {
    gender: null,
    married: false,
    cohabiting: false,
    parental_approval: true,
    met_online: false,
    safety_concern: null,
    physical_violence: null,
  },
};

const choiceByStep = { 0: "gender" };

function show(id) {
  ["landing", "quiz", "results", "teen-result", "safety-result", "account"].forEach((item) => $("#" + item)?.classList.add("hidden"));
  $("#" + id).classList.remove("hidden");
  window.scrollTo({ top: 0, behavior: "smooth" });
}

function ages() {
  const data = new FormData($("#survey"));
  return { age: Number(data.get("age")), partnerAge: Number(data.get("partner_age")) };
}

function isTeenMode() {
  const { age, partnerAge } = ages();
  return age >= 14 && age < 18 && partnerAge >= 14 && partnerAge < 18;
}

function stepList() {
  return [...Array(8).keys()];
}

function ageModeLabel(age) {
  if (age < 18) return "Тинейджеры 14–17";
  if (age <= 24) return "Молодые взрослые 18–24";
  if (age <= 34) return "Партнёрство 25–34";
  if (age <= 49) return "Зрелые отношения 35–49";
  return "Серебряный возраст 50+";
}

function updateAgeMode() {
  const { age, partnerAge } = ages();
  const preview = $("#age-mode-preview");
  if (!Number.isFinite(age) || !Number.isFinite(partnerAge) || age < 14 || partnerAge < 14) return preview.classList.add("hidden");
  if ((age < 18) !== (partnerAge < 18)) {
    preview.textContent = "Эту пару нельзя анализировать: один партнёр несовершеннолетний, другой совершеннолетний.";
    preview.className = "age-mode-preview age-warning";
  } else {
    const gap = Math.abs(age - partnerAge) >= 10;
    preview.textContent = `Будет включён режим: ${ageModeLabel(age)}${gap ? ". Учтём разницу 10+ лет: контекст вопросов будет про синхронизацию жизненных этапов и целей, без отдельного штрафа к расчёту." : ""}`;
    preview.className = "age-mode-preview";
  }
  applyAdaptiveCopy();
}

function applyAdaptiveCopy() {
  const teen = isTeenMode();
  const { age, partnerAge } = ages();
  const gap = age >= 14 && partnerAge >= 14 && Math.abs(age - partnerAge) >= 10;
  const context = $("#adaptive-context");
  context.classList.toggle("hidden", !(teen || gap));
  context.textContent = teen
    ? "Подростковый контекст: вопросы оценивают уважение, границы и поддержку; взрослая ML-модель не применяется."
    : gap ? "Контекст разницы 10+ лет: обращайте внимание на совпадение жизненных этапов, планов и ожиданий. Базовая математика модели не меняется." : "";
}

function setError(message = "") {
  const box = $("#form-error");
  box.textContent = message;
  box.classList.toggle("hidden", !message);
}

function setStep(next) {
  state.step = Math.max(0, Math.min(7, next));
  const steps = stepList();
  const position = Math.max(0, steps.indexOf(state.step));
  $$(".question").forEach((question, index) => question.classList.toggle("active", index === state.step));
  $("#counter").textContent = `Вопрос ${position + 1} из ${steps.length}`;
  $("#progress").style.width = `${((position + 1) / steps.length) * 100}%`;
  $("#next").textContent = state.step === 7 ? "Построить прогноз →" : "Следующий вопрос →";
  applyAdaptiveCopy();
  setError();
}

function validateStep() {
  const { age, partnerAge } = ages();
  const choice = choiceByStep[state.step];
  if (choice && state.values[choice] === null) return "Выберите один из вариантов ответа.";
  if (state.step === 0 && (!Number.isFinite(age) || age < 14 || age > 100)) return "Укажите возраст от 14 до 100 лет.";
  if (state.step === 1 && (!Number.isFinite(partnerAge) || partnerAge < 14 || partnerAge > 100)) return "Возраст партнёра должен быть от 14 до 100 лет.";
  if (state.step >= 1 && (age < 18) !== (partnerAge < 18)) return "Нельзя создать прогноз для пары несовершеннолетнего и совершеннолетнего.";
  if (state.step === 7 && (state.values.safety_concern === null || state.values.physical_violence === null)) return "Ответьте на оба вопроса безопасности.";
  return "";
}

$$('[data-start]').forEach((button) => button.onclick = () => { show("quiz"); setStep(0); });
$("#back").onclick = () => {
  const steps = stepList();
  const position = steps.indexOf(state.step);
  if (position > 0) setStep(steps[position - 1]);
  else show("landing");
};
$("#safety-back").onclick = () => { show("quiz"); setStep(state.safetyReturnStep); };
$("input[name=age]").addEventListener("input", updateAgeMode);
$("input[name=partner_age]").addEventListener("input", updateAgeMode);

$$('.options').forEach((group) => group.querySelectorAll('button').forEach((button) => {
  button.onclick = () => {
    const raw = button.dataset.value;
    state.values[group.dataset.name] = raw === "true" ? true : raw === "false" ? false : raw;
    group.querySelectorAll('button').forEach((item) => item.classList.toggle('selected', item === button));
    setError();
    if (["physical_violence", "safety_concern"].includes(group.dataset.name) && raw === "true") {
      state.safetyReturnStep = state.step;
      show("safety-result");
    }
  };
}));

$$('input[type=range]').forEach((input) => input.oninput = () => {
  const output = input.parentElement.querySelector('output') || input.previousElementSibling?.querySelector('output');
  if (output) output.textContent = input.value;
});

function payload() {
  const data = new FormData($("#survey"));
  const number = (key) => Number(data.get(key));
  return {
    ...state.values,
    age: number("age"), partner_age: number("partner_age"),
    relationship_years: number("relationship_years"), relationship_quality: number("relationship_quality"),
    education_years: 16, partner_education_years: 16,
    income_level: 10, children: 0,
    gratitude: number("gratitude"), dialogue: number("dialogue"), phone_free_time: number("phone_free_time"),
    shared_leisure: number("shared_leisure"),
    own_engagement: number("own_engagement"), perceived_partner_engagement: number("perceived_partner_engagement"),
    trust_reliability: number("trust_reliability"), conflict_repair: number("conflict_repair"),
    shared_goals: number("shared_goals"), emotional_support: number("emotional_support"), boundaries: number("boundaries"),
  };
}

function renderRelationshipProfile(profile) {
  $("#profile-scores").innerHTML = profile.scores.map((item) => `<article><div><b>${item.name}</b><span>${item.score}%</span></div><i><em style="width:${item.score}%"></em></i></article>`).join("");
  $("#profile-recommendations").innerHTML = profile.recommendations.length
    ? `<h4>На что обратить внимание</h4>${profile.recommendations.map((item) => `<p>${item}</p>`).join("")}`
    : `<h4>Сильный профиль</h4><p>По ответам все пять опор выражены хорошо. Сохраняйте регулярные спокойные разговоры.</p>`;
}

function renderChart(data) {
  $("#result-mode").textContent = data.age_mode;
  $("#chart").innerHTML = data.survival.map((point, index) => `<div class="bar-col"><div class="bar-space"><i class="uncertainty" style="bottom:${point.lower}%;height:${point.upper - point.lower}%" title="Коридор ${point.lower}–${point.upper}%"></i><i class="base-dot" style="bottom:${data.baseline[index].probability}%"></i><i class="bar" style="height:${point.probability}%"></i></div><b>${point.probability}%</b><span>через ${point.year} ${point.year === 1 ? 'год' : 'лет'} · ${point.lower}–${point.upper}%</span></div>`).join("");
  $("#risk").textContent = `${data.observed_breakup_risk_6y}%`;
  $("#gain").textContent = `${data.scenario_gain_10y >= 0 ? '+' : ''}${data.scenario_gain_10y} п.п.`;
  $("#auc").textContent = `ROC-AUC ${data.test_roc_auc}`;
  $("#disclaimer").textContent = data.disclaimer;
  $("#age-gap-result").classList.toggle("hidden", !data.age_gap_context);
  renderRelationshipProfile(data.relationship_profile);
  $("#model-explanation").innerHTML = (data.model_explanation || []).map((item) => `<article><div><b>${item.name}</b><span>${item.impact_pp} п.п.</span></div><p>${item.direction}</p></article>`).join("");
  renderPlan(data.plan_30_days || []);
  syncSimulatorValues();
}

function renderPlan(plan) {
  const visible = state.planExpanded ? plan : plan.slice(0, 7);
  $("#plan-list").innerHTML = visible.map((item) => `<article><b>День ${item.day}</b><p>${item.task}</p></article>`).join("");
  $("#plan-toggle").textContent = state.planExpanded ? "Показать первую неделю" : "Показать все 30 дней";
}

function renderComparison(comparison) {
  $("#couple-comparison").classList.remove("hidden");
  $("#alignment-score").textContent = `${comparison.alignment}%`;
  const item = (value) => `<article><b>${value.name}</b><span>${value.first} / ${value.second}</span></article>`;
  $("#couple-matches").innerHTML = comparison.matches.length ? comparison.matches.map(item).join("") : "<p>Точных совпадений пока нет.</p>";
  $("#couple-blind-spots").innerHTML = comparison.blind_spots.length ? comparison.blind_spots.map(item).join("") : "<p>Выраженных слепых зон нет.</p>";
  const gapText = (gap) => {
    if (gap.gap <= -2) return `недооценивает вклад: видит ${gap.perceived}, партнёр оценивает себя на ${gap.actual}`;
    if (gap.gap >= 2) return `переоценивает вклад: видит ${gap.perceived}, партнёр оценивает себя на ${gap.actual}`;
    return `восприятие совпадает: ${gap.perceived} против ${gap.actual}`;
  };
  $("#perception-gaps").innerHTML = (comparison.perception_gaps || []).map((gap) => `<article class="${Math.abs(gap.gap) >= 2 ? 'gap-alert' : 'gap-ok'}"><b>${gap.view}</b><p>${gapText(gap)}</p></article>`).join("");
  $("#comparison-note").textContent = comparison.note;
}

$("#plan-toggle").onclick = () => {
  state.planExpanded = !state.planExpanded;
  renderPlan(state.lastResult?.plan_30_days || []);
};

function syncSimulatorValues() {
  $$('[data-habit]').forEach((slider) => {
    const source = $(`input[name=${slider.dataset.habit}]`);
    slider.value = source.value;
    slider.closest('.habit').querySelector('output').textContent = source.value;
  });
}

let simulatorTimer;
$$('[data-habit]').forEach((slider) => slider.addEventListener('input', () => {
  slider.closest('.habit').querySelector('output').textContent = slider.value;
  $(`input[name=${slider.dataset.habit}]`).value = slider.value;
  clearTimeout(simulatorTimer);
  simulatorTimer = setTimeout(async () => {
    $("#simulator-status").textContent = "Пересчитываем кривую…";
    try {
      const response = await fetch('/api/predict', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload()) });
      const data = await response.json();
      if (!response.ok) throw new Error(serverError(data.detail));
      state.lastResult = data;
      renderChart(data);
      $("#simulator-status").textContent = "Кривая обновлена";
    } catch (error) {
      $("#simulator-status").textContent = `Не удалось пересчитать: ${error.message}`;
    }
  }, 220);
}));

function renderTeen(data) {
  $("#teen-score").textContent = data.wellbeing_score;
  $("#teen-recommendations").innerHTML = data.recommendations.map((item, index) => `<article><b>0${index + 1}</b><p>${item}</p></article>`).join("");
}

const PROFILE_KEY = "affinity.profile.v2";
const HISTORY_KEY = "affinity.history.v2";
const CHECKIN_KEY = "affinity.checkins.v1";
const INVITE_KEY = "affinity.lastInvite.v1";
const UNLOCK_KEY = "affinity.unlocked.v1";

function readLocal(key, fallback) {
  try { return JSON.parse(localStorage.getItem(key)) ?? fallback; } catch { return fallback; }
}

function writeLocal(key, value) {
  try { localStorage.setItem(key, JSON.stringify(value)); return true; } catch { return false; }
}

function saveHistory(data) {
  const history = readLocal(HISTORY_KEY, []);
  const entry = {
    id: Date.now(),
    date: new Date().toLocaleString("ru-RU", { day: "2-digit", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" }),
    mode: data.age_mode,
    teen: Boolean(data.teen_mode),
    result: data.teen_mode ? data.wellbeing_score : data.survival[2].probability,
    label: data.teen_mode ? "Карта здоровых отношений" : "Вероятность через 5 лет",
  };
  writeLocal(HISTORY_KEY, [entry, ...history].slice(0, 20));
}

async function pinHash(pin) {
  const bytes = new TextEncoder().encode(`affinity-local:${pin}`);
  const digest = await crypto.subtle.digest("SHA-256", bytes);
  return [...new Uint8Array(digest)].map((byte) => byte.toString(16).padStart(2, "0")).join("");
}

function renderCheckins() {
  const checkins = readLocal(CHECKIN_KEY, []);
  $("#checkin-chart").innerHTML = checkins.length ? checkins.slice(-8).map((item) => `<article><i style="height:${item.score * 20}%"></i><b>${item.score}</b><span>${item.label}</span></article>`).join("") : `<p>После первого check-in здесь появится график динамики.</p>`;
}

function renderAccount() {
  const profile = readLocal(PROFILE_KEY, { name: "" });
  const history = readLocal(HISTORY_KEY, []);
  $("#profile-name").value = profile.name || "";
  $("#profile-contact").value = profile.contact || "";
  $("#account-title").textContent = profile.name ? `${profile.name}, ваш Affinity` : "Мой Affinity";
  $("#account-avatar").textContent = (profile.name || "A").trim().charAt(0).toUpperCase() || "A";
  $("#history-count").textContent = history.length;
  $("#latest-result").textContent = history.length ? `${history[0].result}%` : "—";
  $("#latest-date").textContent = history.length ? `${history[0].label} · ${history[0].date}` : "Пока нет данных";
  $("#history-clear").classList.toggle("hidden", !history.length);
  $("#history-list").innerHTML = history.length ? history.map((item) => `<article><div><b>${item.mode}</b><span>${item.date}</span></div><div><strong>${item.result}%</strong><small>${item.label}</small></div></article>`).join("") : `<div class="empty-history"><b>История пока пуста</b><p>Пройдите первый анализ — результат автоматически появится здесь.</p><button class="primary-btn" type="button" data-start-account>Начать анализ</button></div>`;
  $("[data-start-account]")?.addEventListener("click", () => { show("quiz"); setStep(0); });
  renderCheckins();
}

function openAccountUnlocked() { renderAccount(); show("account"); }

function closeAuth() { $("#auth-modal").classList.add("hidden"); $("#auth-error").classList.add("hidden"); }

function requestAccount(action) {
  state.pendingAction = action;
  const profile = readLocal(PROFILE_KEY, null);
  if (profile && sessionStorage.getItem(UNLOCK_KEY) === "yes") return performAccountAction(action);
  const creating = !profile;
  $("#auth-title").textContent = creating ? "Создайте профиль, когда он понадобился" : "Введите PIN-код";
  $("#auth-copy").textContent = creating ? "Опрос уже пройден. Профиль нужен только для сохранения и режима для двоих." : "Личный кабинет защищён локальным PIN-кодом.";
  $("#auth-name-wrap").classList.toggle("hidden", !creating);
  $("#auth-contact-wrap").classList.toggle("hidden", !creating);
  $("#auth-submit").textContent = creating ? "Создать профиль и продолжить" : "Разблокировать";
  $("#auth-pin").value = "";
  $("#auth-modal").classList.remove("hidden");
}

async function performAccountAction(action) {
  if (action === "save") {
    if (state.lastResult) saveHistory(state.lastResult);
    $("#result-save").textContent = "Результат сохранён ✓";
  } else if (action === "invite") await createPartnerInvite();
  else if (action === "account") openAccountUnlocked();
}

$("#auth-submit").onclick = async () => {
  const profile = readLocal(PROFILE_KEY, null);
  const pin = $("#auth-pin").value.trim();
  const error = $("#auth-error");
  if (!/^\d{4,8}$/.test(pin)) { error.textContent = "PIN должен содержать от 4 до 8 цифр."; error.classList.remove("hidden"); return; }
  if (!profile) {
    const name = $("#auth-name").value.trim().slice(0, 40);
    const contact = $("#auth-contact").value.trim().slice(0, 80);
    if (!name || !contact) { error.textContent = "Укажите имя и контакт."; error.classList.remove("hidden"); return; }
    writeLocal(PROFILE_KEY, { name, contact, pinHash: await pinHash(pin) });
  } else if (profile.pinHash !== await pinHash(pin)) {
    error.textContent = "Неверный PIN-код."; error.classList.remove("hidden"); return;
  }
  sessionStorage.setItem(UNLOCK_KEY, "yes");
  const action = state.pendingAction;
  closeAuth();
  await performAccountAction(action);
};

$("#auth-close").onclick = closeAuth;
$("#account-open").onclick = () => requestAccount("account");
$("#result-account").onclick = () => requestAccount("account");
$("#result-save").onclick = () => requestAccount("save");
$("#invite-partner").onclick = () => requestAccount("invite");
$("#account-close").onclick = () => state.lastResult ? show("results") : show("quiz");
$("#profile-save").onclick = () => {
  const name = $("#profile-name").value.trim().slice(0, 40);
  const contact = $("#profile-contact").value.trim().slice(0, 80);
  const profile = readLocal(PROFILE_KEY, {});
  const saved = writeLocal(PROFILE_KEY, { ...profile, name, contact });
  $("#profile-status").textContent = saved ? "Профиль сохранён на этом устройстве" : "Не удалось сохранить профиль";
  renderAccount();
};
$("#checkin-save").onclick = () => {
  const score = Math.round((Number($("#checkin-closeness").value) + Number($("#checkin-calm").value) + Number($("#checkin-team").value)) / 3);
  const checkins = readLocal(CHECKIN_KEY, []);
  const label = new Date().toLocaleDateString("ru-RU", { day: "2-digit", month: "short" });
  writeLocal(CHECKIN_KEY, [...checkins, { score, label }].slice(-52));
  renderCheckins();
};
$("#history-clear").onclick = () => {
  if (!window.confirm("Удалить локальную историю результатов?")) return;
  writeLocal(HISTORY_KEY, []);
  renderAccount();
};

async function createPartnerInvite() {
  const profile = readLocal(PROFILE_KEY, { name: "Партнёр" });
  const response = await fetch("/api/invites", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ owner_name: profile.name, answers: payload() }) });
  const data = await response.json();
  if (!response.ok) return alert(serverError(data.detail));
  writeLocal(INVITE_KEY, data.token);
  $("#invite-link").value = `${state.publicBase}${data.path}`;
  $("#invite-box").classList.remove("hidden");
  $("#invite-box").scrollIntoView({ behavior: "smooth", block: "center" });
}

$("#invite-copy").onclick = async () => {
  await navigator.clipboard.writeText($("#invite-link").value);
  $("#invite-copy").textContent = "Скопировано ✓";
};
$("#invite-check").onclick = async () => {
  const token = readLocal(INVITE_KEY, null);
  if (!token) return;
  const response = await fetch(`/api/invites/${encodeURIComponent(token)}/comparison`);
  const data = await response.json();
  if (data.ready) renderComparison(data.comparison);
  else $("#invite-check").textContent = "Партнёр ещё не ответил";
};
$("#export-pdf").onclick = () => window.print();

function serverError(detail) {
  if (Array.isArray(detail)) return detail.map((item) => item.msg?.replace(/^Value error,\s*/, "") || "Проверьте ответы").join(" ");
  return typeof detail === "string" ? detail : "Проверьте заполненные ответы.";
}

$("#next").onclick = async () => {
  const validation = validateStep();
  if (validation) { setError(validation); return; }
  const steps = stepList();
  const position = steps.indexOf(state.step);
  if (position < steps.length - 1) { setStep(steps[position + 1]); return; }
  const button = $("#next");
  button.disabled = true;
  button.textContent = "Модель считает…";
  try {
    const response = await fetch('/api/predict', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload()) });
    const data = await response.json();
    if (!response.ok) throw new Error(serverError(data.detail));
    state.lastResult = data;
    if (data.safety_gate) show('safety-result');
    else if (data.teen_mode) { renderTeen(data); show('teen-result'); }
    else {
      renderChart(data);
      if (state.inviteToken) {
        const partnerResponse = await fetch(`/api/invites/${encodeURIComponent(state.inviteToken)}/respond`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ answers: payload() }) });
        const partnerData = await partnerResponse.json();
        if (partnerData.safety_gate) { show("safety-result"); return; }
        if (partnerResponse.ok && partnerData.comparison) renderComparison(partnerData.comparison);
      }
      show('results');
    }
  } catch (error) {
    setError(`Не удалось построить прогноз: ${error.message}`);
  } finally {
    button.disabled = false;
    button.textContent = "Построить прогноз →";
  }
};

$("#restart").onclick = () => { show('quiz'); setStep(0); };
$("#teen-restart").onclick = () => { show('quiz'); setStep(0); };

async function initializeExperience() {
  show("quiz");
  setStep(0);
  try {
    const runtime = await fetch("/api/runtime").then((response) => response.json());
    if (runtime.public_base) state.publicBase = runtime.public_base;
  } catch {}
  if (!state.inviteToken) return;
  try {
    const response = await fetch(`/api/invites/${encodeURIComponent(state.inviteToken)}`);
    const data = await response.json();
    if (!response.ok) throw new Error(serverError(data.detail));
    $("#invite-context").textContent = `${data.owner_name} пригласил(а) вас пройти независимый опрос. Его или её ответы вам не показываются.`;
    $("#invite-context").classList.remove("hidden");
  } catch (error) {
    $("#invite-context").textContent = `Приглашение недоступно: ${error.message}`;
    $("#invite-context").classList.remove("hidden");
  }
}

initializeExperience();
