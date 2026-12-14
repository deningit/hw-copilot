function selectedDay(dates, now = new Date()) {
  const today = [now.getFullYear(), String(now.getMonth() + 1).padStart(2, "0"),
    String(now.getDate()).padStart(2, "0")].join("-");
  const days = dates.filter(([, tasks]) => tasks.length).sort(([a], [b]) => a.localeCompare(b));
  return days.find(([date]) => date > today) ?? days.at(-1);
}

function displayDate(date) {
  return date.split("-").reverse().join(".");
}

function taskCount(count) {
  const forms = { one: "задание", few: "задания", many: "заданий" };
  return count + " " + forms[new Intl.PluralRules("ru").select(count)];
}
