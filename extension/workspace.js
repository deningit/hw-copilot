const main = document.querySelector("main");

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
  const key = "solution:" + JSON.stringify([date, homework.id ?? null, request]);
  const generate = panel.querySelector(".generate");
  const answer = panel.querySelector(".answer");
  const copy = panel.querySelector(".copy");
  const status = panel.querySelector("small");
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
  generate.disabled = false;
  copy.onclick = async () => {
    try {
      await navigator.clipboard.writeText(answer.textContent);
      status.textContent = "Скопировано";
    } catch {
      status.textContent = "Не удалось скопировать текст.";
    }
  };
  generate.onclick = async () => {
    generate.disabled = edit.disabled = true;
    status.textContent = "Генерирую…";
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 65000);
    try {
      const response = await fetch("http://127.0.0.1:8000/api/solve/text", {
        method: "POST", headers: { "Content-Type": "application/json" },
        credentials: "omit", redirect: "error", signal: controller.signal, body: JSON.stringify(request)
      });
      if (!response.ok) throw new Error(errors[response.status] || "Ошибка HTTP " + response.status);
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
    } catch (error) {
      status.textContent = controller.signal.aborted ? "Время ожидания истекло (65 секунд)."
        : error instanceof TypeError ? "Нет связи с бэкендом." : error.message;
    } finally {
      clearTimeout(timer);
      generate.disabled = edit.disabled = false;
    }
  };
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
    function loadSolution() {
      const panel = document.querySelector("#text-solution").content.firstElementChild.cloneNode(true);
      row.querySelector(".solution")?.remove();
      row.append(panel);
      showSolver(panel, homework, task, date, edit);
    }
    if (task.type === "generate_text") loadSolution();
    edit.onclick = async () => {
      const value = window.prompt("Формулировка подзадачи", task.description)?.trim();
      if (value && value !== task.description && await editText(task, value)) {
        description.textContent = value;
        if (task.type === "generate_text") loadSolution();
      }
    };
    if (task.needs_manual_upload === true) {
      const button = append(row, "button", "Прикрепить файл");
      const input = append(row, "input", "");
      input.type = "file";
      input.hidden = true;
      const info = append(row, "small", "");
      button.onclick = () => input.click();
      input.onchange = () => {
        const file = input.files[0];
        if (file) info.textContent = file.name + " (" + file.size + " байт)";
        input.value = "";
      };
    }
  }
}

async function showDay(date, tasks) {
  document.querySelector("h1").textContent = displayDate(date);
  document.querySelector("#summary").textContent = "Данные схвачены · " + taskCount(tasks.length);
  const route = document.querySelector("#route");
  const status = document.querySelector("#status");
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
    groups.forEach((subtasks, i) => renderSubtasks(containers[i], subtasks, tasks[i], date, async (task, value) => {
      main.inert = true;
      route.disabled = true;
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
        route.disabled = false;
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
    route.disabled = true;
    main.inert = true;
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 65000);
    status.textContent = "Классифицирую ДЗ на " + displayDate(date) + "…";
    try {
      let response;
      try {
        response = await fetch("http://127.0.0.1:8000/api/route", {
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
      route.disabled = false;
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
  const day = selectedDay(result.dates);
  if (day) await showDay(...day);
  else append(main, "p", "Данных пока нет. Откройте нужную неделю на странице ДЗ на Госуслугах.");
}

showHomework();
