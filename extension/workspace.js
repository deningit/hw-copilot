const main = document.querySelector("main");
const API_BASE_URL = "http://127.0.0.1:8000";
const rainbow = "https://gdz.ru/class-11/english/rainbow-afanasjeva/";
let books = {};
function bookFor(subject) {
  return books[subject] || (/английский|english/i.test(subject) ? books["Английский язык"] || rainbow : "");
}

async function saveBook(subject, value) {
  const url = value.trim().replace(/\/?$/, "/");
  if (!/^https:\/\/(www\.)?gdz\.ru\/(?:[\w-]+\/)+$/.test(url)) throw new Error("Укажите ссылку на учебник на gdz.ru.");
  const next = { ...books, [subject]: url };
  await chrome.storage.local.set({ gdzBooks: next });
  books = next;
}

async function setupBooks(subjects) {
  books = (await chrome.storage.local.get("gdzBooks")).gdzBooks || {};
  const panel = document.querySelector("#books");
  const toggle = document.querySelector("#books-toggle");
  toggle.onclick = () => {
    panel.hidden = !panel.hidden;
    toggle.setAttribute("aria-expanded", String(!panel.hidden));
    panel.replaceChildren();
    for (const subject of new Set(["Английский язык", ...subjects, ...Object.keys(books)])) {
      const label = append(panel, "label", subject);
      const input = append(label, "input", "");
      input.type = "url";
      input.value = bookFor(subject);
      input.placeholder = "Ссылка на учебник gdz.ru";
      const save = append(label, "button", "Сохранить");
      const message = append(label, "small", "");
      save.onclick = async () => {
        try { await saveBook(subject, input.value); message.textContent = "Сохранено"; }
        catch (error) { message.textContent = error.message; }
      };
    }
  };
}

async function showGdz(panel, homework, task, date) {
  const subject = homework.subject_name;
  const field = append(panel, "input", "");
  field.placeholder = "Ссылка на учебник gdz.ru";
  field.hidden = Boolean(bookFor(subject));
  const find = append(panel, "button", field.hidden ? "Найти в ГДЗ" : "Сохранить и найти");
  const message = append(panel, "p", "");
  const results = append(panel, "fieldset", "");
  results.hidden = true;
  const ref = task.textbook_ref;
  let solvedBook = null;
  const description = [task.description, homework.description, ref.page && "стр. " + ref.page].filter(Boolean).join(" ");
  const cacheKey = () => "gdz:v2:" + JSON.stringify([date, homework.id, subject, bookFor(subject), description, ref.numbers]);
  function display(data) {
    solvedBook = data.solutions.length && data.solutions.every(item =>
      !item.error && (item.images.length || item.text)) ? data.textbook_url : null;
    results.hidden = false;
    results.replaceChildren();
    message.textContent = data.warning || "";
    const nav = append(results, "nav", "");
    for (const [label, path] of [["← Пред.", data.prev_section], ["След. →", data.next_section]]) {
      const button = append(nav, "button", label);
      button.disabled = !path;
      button.onclick = () => run(path);
    }
    const select = append(nav, "select", "");
    select.setAttribute("aria-label", "Раздел учебника");
    for (const path of data.available_sections) select.add(new Option(path.join(" / ") || "Все упражнения", JSON.stringify(path)));
    select.value = JSON.stringify(data.resolved_section);
    select.onchange = () => run(JSON.parse(select.value));
    for (const item of data.solutions) {
      append(results, "h3", "№ " + item.item);
      for (const src of item.images) {
        const zoom = append(results, "button", "");
        zoom.className = "zoom";
        const image = append(zoom, "img", "");
        image.src = src;
        image.alt = "Решение № " + item.item;
        zoom.onclick = () => {
          const dialog = document.querySelector("#full-image");
          dialog.querySelector("img").src = src;
          dialog.querySelector("button").onclick = () => dialog.close();
          dialog.showModal();
        };
      }
      if (item.text || item.error) append(results, "p", item.text || item.error);
      if (item.source_url) {
        const link = append(results, "a", "Открыть на gdz.ru ↗");
        link.href = item.source_url;
        link.target = "_blank";
        link.rel = "noopener noreferrer";
      }
    }
  }
  async function search(path = null) {
    find.disabled = results.disabled = true;
    message.textContent = "Ищу решение…";
    try {
      if (!field.hidden && field.value.trim()) await saveBook(subject, field.value);
      field.hidden = Boolean(bookFor(subject));
      if (!field.hidden) throw new Error("Укажите ссылку на учебник.");
      find.textContent = "Найти в ГДЗ";
      const key = cacheKey();
      const response = await fetch(API_BASE_URL + "/api/gdz/lookup", {
        method: "POST", headers: { "Content-Type": "application/json" },
        credentials: "omit", redirect: "error", body: JSON.stringify({
          subject_name: subject, textbook_url: bookFor(subject), description,
          section_path: path, items: ref.numbers.length ? ref.numbers : null
        })
      });
      if (!response.ok) throw new Error((await response.json()).detail || "Ошибка поиска ГДЗ");
      const data = await response.json();
      display(data);
      try { await chrome.storage.local.set({ [key]: data }); }
      catch { message.textContent += " Результат показан, но не поместился в кэш."; }
      return Boolean(solvedBook);
    } catch (error) { message.textContent = error.message; return false; }
    finally { find.disabled = results.disabled = false; }
  }
  find.disabled = true;
  try {
    const key = cacheKey();
    const cached = (await chrome.storage.local.get(key))[key];
    if (cached) display(cached);
  } catch { message.textContent = "Не удалось прочитать кэш ГДЗ."; }
  find.disabled = false;
  const run = (path = null) => runOnce(panel, () => search(path));
  find.onclick = () => run();
  panel.eligible = () => Boolean(bookFor(subject));
  panel.solve = () => panel.pending || (solvedBook === bookFor(subject) ? true : run());
}

function runOnce(panel, action) {
  if (!panel.pending) panel.pending = action().finally(() => { panel.pending = null; });
  return panel.pending;
}

function append(parent, tag, text) {
  const node = document.createElement(tag);
  node.textContent = text;
  parent.append(node);
  return node;
}

const labels = {
  gdz_lookup: "ГДЗ", attachment_task: "Файл", generate_text: "Генерация", ignore: "Пропуск"
};
const errors = {
  429: "Превышен лимит запросов LLM. Попробуйте позже.",
  502: "Бэкенд не получил ответ от LLM. Проверьте настройки модели или повторите позже.",
  503: "LLM недоступна. Проверьте настройки бэкенда.",
  504: "LLM не успела ответить. Попробуйте ещё раз."
};

async function showSolver(panel, homework, task, date, edit) {
  const request = {
    subject: homework.subject_name, homework_description: homework.description,
    task_description: task.description, output_format: task.output_format
  };
  const attachment = task.type === "attachment_task" || task.needs_manual_upload === true;
  const key = (attachment ? "attachment:" : "solution:") + JSON.stringify([date, homework.id ?? null, request]);
  const generate = panel.querySelector(".generate");
  const answer = panel.querySelector(".answer");
  const copy = panel.querySelector(".copy");
  const status = panel.querySelector("small");
  const picker = panel.querySelector(".file-picker");
  const input = picker.querySelector("input");
  const clear = picker.querySelector(".clear");
  picker.hidden = !attachment;
  picker.disabled = true;
  if (attachment) generate.textContent = "Решить по файлам";
  input.onchange = () => {
    const list = picker.querySelector("ul");
    list.replaceChildren();
    for (const file of input.files) append(list, "li", file.name + " · " + file.size + " байт");
    generate.disabled = !input.files.length;
    clear.hidden = !input.files.length;
    answer.hidden = copy.hidden = true;
    generate.textContent = "Решить по файлам";
    status.textContent = "";
  };
  clear.onclick = () => {
    input.value = "";
    input.onchange();
  };
  function display(text) {
    answer.textContent = text;
    answer.hidden = copy.hidden = false;
    generate.textContent = "Перегенерировать";
  }
  generate.disabled = true;
  try {
    const cached = (await chrome.storage.local.get(key))[key];
    if (cached?.content) display(cached.content);
  } catch (error) {
    console.error("Ошибка чтения решения", error);
    status.textContent = "Не удалось прочитать сохранённый ответ.";
  }
  picker.disabled = false;
  generate.disabled = attachment && !input.files.length;
  copy.onclick = async () => {
    try {
      await navigator.clipboard.writeText(answer.textContent);
      status.textContent = "Скопировано";
    } catch {
      status.textContent = "Не удалось скопировать текст.";
    }
  };
  generate.onclick = () => runOnce(panel, async () => {
    generate.disabled = edit.disabled = true;
    picker.disabled = true;
    status.textContent = "Генерирую…";
    const controller = new AbortController();
    const seconds = attachment ? 120 : 65;
    const timer = setTimeout(() => controller.abort(), seconds * 1000);
    try {
      let body = JSON.stringify(request);
      if (attachment) {
        body = new FormData();
        body.set("subject_name", homework.subject_name);
        body.set("description", homework.description);
        body.set("subtask_title", task.description);
        for (const file of input.files) body.append("files", file);
      }
      const response = await fetch(API_BASE_URL + (attachment ? "/api/solve/attachment" : "/api/solve/text"), {
        method: "POST", headers: attachment ? {} : { "Content-Type": "application/json" },
        credentials: "omit", redirect: "error", signal: controller.signal, body
      });
      if (!response.ok) {
        const detail = (await response.json().catch(() => ({}))).detail;
        throw new Error(typeof detail === "string" ? detail : errors[response.status] || "Ошибка HTTP " + response.status);
      }
      const result = await response.json();
      if (typeof result.content !== "string" || !result.content.trim()) throw new Error("Пустой ответ.");
      display(result.content);
      status.textContent = "";
      try {
        await chrome.storage.local.set({ [key]: result });
      } catch (error) {
        console.error("Ошибка сохранения решения", error);
        status.textContent = "Ответ готов, но сохранить его не удалось.";
      }
      return true;
    } catch (error) {
      status.textContent = controller.signal.aborted ? "Время ожидания истекло (" + seconds + " секунд)."
        : error instanceof TypeError ? "Нет связи с бэкендом." : error.message;
      return false;
    } finally {
      clearTimeout(timer);
      generate.disabled = attachment && !input.files.length;
      edit.disabled = picker.disabled = false;
    }
  });
  if (!attachment) {
    panel.eligible = () => true;
    panel.solve = () => panel.pending || (!answer.hidden || generate.onclick());
  }
}

function renderSubtasks(container, subtasks, homework, date, editText) {
  container.replaceChildren();
  for (const task of subtasks) {
    const row = append(container, "div", "");
    row.className = "subtask";
    const badge = append(row, "span", labels[task.type]);
    badge.className = "badge " + task.type;
    badge.title = task.reason;
    const description = append(row, "strong", task.description);
    description.className = "subtask-description";
    if (task.type === "gdz_lookup") {
      const { page, paragraph, numbers } = task.textbook_ref;
      const details = [
        page != null && "стр. " + page, paragraph && "§ " + paragraph,
        numbers.length > 0 && "№ " + numbers.join(", ")
      ].filter(Boolean).join(" · ");
      if (details) append(row, "span", "· " + details);
    } else if (task.type === "generate_text") {
      append(row, "span", "· " + task.output_format);
    }
    const edit = append(row, "button", "Исправить");
    function loadGdz() {
      row.querySelector(".gdz-panel")?.remove();
      const panel = append(row, "div", "");
      panel.className = "gdz-panel";
      panel.ready = showGdz(panel, homework, task, date);
    }
    if (task.type === "gdz_lookup") loadGdz();
    function loadSolution() {
      const panel = document.querySelector("#text-solution").content.firstElementChild.cloneNode(true);
      row.querySelector(".solution")?.remove();
      row.append(panel);
      panel.ready = showSolver(panel, homework, task, date, edit);
    }
    const solvable = ["generate_text", "attachment_task"].includes(task.type) || task.needs_manual_upload;
    if (solvable) loadSolution();
    edit.onclick = async () => {
      const value = window.prompt("Формулировка подзадачи", task.description)?.trim();
      if (value && value !== task.description && await editText(task, value)) {
        description.textContent = value;
        if (task.type === "gdz_lookup") loadGdz();
        if (solvable) loadSolution();
      }
    };
  }
}

async function showDay(date, tasks) {
  document.querySelector("h1").textContent = displayDate(date);
  document.querySelector("#summary").textContent = "Данные схвачены · " + taskCount(tasks.length);
  const route = document.querySelector("#route");
  const status = document.querySelector("#status");
  const solveDay = document.querySelector("#solve-day");
  solveDay.onclick = async () => {
    if (solveDay.disabled || route.disabled) return;
    solveDay.disabled = route.disabled = main.inert = true;
    const daySelect = document.querySelector("#day");
    daySelect.disabled = true;
    let solved = 0;
    let failed = 0;
    try {
      const panels = [...main.querySelectorAll(".solution, .gdz-panel")];
      await Promise.all(panels.map(panel => panel.ready));
      const queue = panels.filter(panel => panel.eligible?.());
      const progress = () => {
        status.textContent = "Решено " + solved + " из " + queue.length + (failed ? " · Ошибок: " + failed : "");
      };
      progress();
      for (const panel of queue) {
        try {
          if (await panel.solve()) solved++;
          else failed++;
        } catch { failed++; }
        progress();
      }
      if (!queue.length) status.textContent = "На этот день нет текстовых заданий или ГДЗ с выбранным учебником.";
    } finally {
      solveDay.disabled = route.disabled = main.inert = daySelect.disabled = false;
    }
  };
  const containers = tasks.map(task => {
    const article = append(main, "article", "");
    append(article, "h2", task.subject_name);
    append(article, "p", task.description);
    if (task.materials?.length) {
      const files = append(article, "ul", "");
      for (const material of task.materials) append(files, "li", material.name);
    }
    return append(article, "div", "");
  });
  const payload = tasks.map(task => ({
    id: task.id == null ? null : String(task.id),
    subject_name: task.subject_name, description: task.description,
    issue_date: task.issue_date || null, plan_ready_date: date,
    materials: (task.materials || []).map(({ name, link }) => ({ name, link: link ?? null }))
  }));
  const body = JSON.stringify(payload);
  const key = "route:" + date;
  const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(body));
  const signature = Array.from(new Uint8Array(digest)).join(".");
  let groups = [];
  let editedItems = [];
  function persist() {
    return chrome.storage.local.set({ [key]: { signature, groups, editedItems } });
  }
  function display() {
    solveDay.hidden = false;
    groups.forEach((subtasks, i) => renderSubtasks(containers[i], subtasks, tasks[i], date, async (task, value) => {
      main.inert = true;
      solveDay.disabled = route.disabled = true;
      const previous = task.description;
      const wasEdited = editedItems.includes(i);
      task.description = value;
      if (!wasEdited) editedItems.push(i);
      try {
        await persist();
        status.textContent = "Правка сохранена.";
        return true;
      } catch (error) {
        task.description = previous;
        if (!wasEdited) editedItems.pop();
        console.error("Ошибка сохранения правки", key, error);
        status.textContent = "Не удалось сохранить правку.";
        return false;
      } finally {
        main.inert = false;
        solveDay.disabled = route.disabled = false;
      }
    }));
  }
  let hasCache = false;
  try {
    const cached = (await chrome.storage.local.get(key))[key];
    if (cached?.signature === signature && cached.groups?.length === tasks.length) {
      groups = cached.groups;
      editedItems = cached.editedItems ?? [];
      display();
      hasCache = true;
    }
  } catch (error) {
    console.error("Не удалось загрузить разметку", key, error);
    status.textContent = "Не удалось прочитать сохранённую разметку.";
  }
  route.hidden = false;
  async function classify(force = false) {
    if (route.disabled) return;
    solveDay.disabled = route.disabled = true;
    main.inert = true;
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 65000);
    status.textContent = "Классифицирую ДЗ на " + displayDate(date) + "…";
    try {
      let response;
      try {
        response = await fetch(API_BASE_URL + "/api/route", {
          method: "POST", headers: { "Content-Type": "application/json" },
          credentials: "omit", redirect: "error", signal: controller.signal, body
        });
      } catch {
        throw new Error("Нет связи с бэкендом. Запустите FastAPI на 127.0.0.1:8000.");
      }
      if (!response.ok) throw new Error(errors[response.status] || "Ошибка бэкенда: HTTP " + response.status);
      const rows = await response.json();
      clearTimeout(timer);
      if (!Array.isArray(rows) || rows.length !== tasks.length || !rows.every(row => Array.isArray(row?.subtasks))) {
        throw new Error("Бэкенд вернул неполную разметку.");
      }
      if (force) editedItems = [];
      groups = rows.map((row, i) => editedItems.includes(i) ? groups[i] : row.subtasks);
      display();
      try {
        await persist();
        status.textContent = "Разметка сохранена.";
        const url = new URL(location.href);
        url.searchParams.delete("autoroute");
        history.replaceState(null, "", url);
      } catch (error) {
        console.error("Ошибка chrome.storage.local.set", key, error);
        status.textContent = "Разметка готова, но сохранить её в браузере не удалось.";
      }
    } catch (error) {
      status.textContent = controller.signal.aborted
        ? "Время ожидания истекло (65 секунд). Попробуйте позже."
        : error.message;
    } finally {
      clearTimeout(timer);
      solveDay.disabled = route.disabled = false;
      main.inert = false;
    }
  }
  route.onclick = () => {
    if (!editedItems.length || window.confirm("Переразобрать день и заменить ручные правки?")) {
      return classify(true);
    }
  };
  if (!hasCache || new URLSearchParams(location.search).get("autoroute") === "1") {
    await classify();
  }
}

async function showHomework() {
  let result;
  try {
    const source = new URLSearchParams(location.search).get("source");
    const tabId = source === null ? (await chrome.tabs.getCurrent())?.openerTabId : Number(source);
    result = await chrome.tabs.sendMessage(tabId, { type: "get-homework" });
  } catch {
    append(main, "p", "Откройте раздел домашних заданий на Госуслугах и обновите страницу.");
    return;
  }
  const days = result.dates.filter(([, tasks]) => tasks.length);
  await setupBooks(days.flatMap(([, tasks]) => tasks.map(task => task.subject_name)));
  const url = new URL(location.href);
  const requested = url.searchParams.get("date");
  const day = days.find(([date]) => date === requested) ?? selectedDay(days);
  if (!day) {
    append(main, "p", "Данных пока нет. Откройте нужную неделю на странице ДЗ на Госуслугах.");
    return;
  }
  const select = document.querySelector("#day");
  for (const [date, tasks] of days) {
    select.add(new Option(displayDate(date) + " · " + taskCount(tasks.length), date));
  }
  select.value = day[0];
  document.querySelector("#day-picker").hidden = days.length < 2;
  select.onchange = () => {
    url.searchParams.set("date", select.value);
    url.searchParams.delete("autoroute");
    location.assign(url);
  };
  await showDay(...day);
}

showHomework();
