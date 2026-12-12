const main = document.querySelector("main");

function append(parent, tag, text) {
  const node = document.createElement(tag);
  node.textContent = text;
  parent.append(node);
  return node;
}

async function showHomework() {
  let result;
  try {
    const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
    result = await chrome.tabs.sendMessage(tab.id, { type: "get-homework" });
  } catch {
    append(main, "p", "Откройте раздел домашних заданий на Госуслугах и обновите страницу.");
    return;
  }
  if (!result.loaded) {
    append(main, "p", "Данные ещё не получены. Откройте нужную неделю в дневнике и снова нажмите на значок расширения.");
  } else if (!result.dates.length) {
    append(main, "p", "На загруженные недели заданий нет.");
  }
  for (const [date, tasks] of result.dates) {
    append(main, "h2", date.split("-").reverse().join("."));
    for (const task of tasks) {
      const article = append(main, "article", "");
      append(article, "h3", task.subject_name);
      append(article, "p", task.description);
      if (task.materials?.length) {
        const files = append(article, "ul", "");
        for (const material of task.materials) append(files, "li", material.name);
      }
    }
  }
}

showHomework();
