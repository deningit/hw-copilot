async function showLauncher() {
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  let result;
  try {
    result = await chrome.tabs.sendMessage(tab.id, { type: "get-homework" });
  } catch {
    return;
  }
  const day = selectedDay(result.dates);
  if (!day) return;
  const [date, tasks] = day;
  const heading = document.querySelector("h1");
  heading.textContent = "Данные схвачены";
  heading.className = "ready";
  document.querySelector("p").textContent = "На " + displayDate(date) + " · " + taskCount(tasks.length);
  const open = document.querySelector("button");
  open.hidden = false;
  open.onclick = () => chrome.tabs.create({
    url: chrome.runtime.getURL("workspace.html?autoroute=1&source=" + tab.id)
  });
}

showLauncher();
