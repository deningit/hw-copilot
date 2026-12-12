(() => {
  const weeks = new Map();
  let student;

  window.addEventListener("message", event => {
    const week = event.data;
    if (event.source !== window || event.origin !== location.origin ||
        week?.type !== "hw-copilot-week" || !Array.isArray(week.tasks)) return;
    if (student !== week.student) weeks.clear();
    student = week.student;
    weeks.set(week.interval, week.tasks);
  });

  chrome.runtime.onMessage.addListener((message, sender, respond) => {
    if (message?.type !== "get-homework") return;
    const dates = new Map();
    const seen = new Set();
    for (const tasks of weeks.values()) {
      for (const task of tasks) {
        if (!task || typeof task.plan_ready_date !== "string") continue;
        if (task.id && seen.has(task.id)) continue;
        seen.add(task.id);
        if (!dates.has(task.plan_ready_date)) dates.set(task.plan_ready_date, []);
        dates.get(task.plan_ready_date).push(task);
      }
    }
    respond({ loaded: weeks.size > 0, dates: [...dates].sort(([a], [b]) => a.localeCompare(b)) });
  });
})();
