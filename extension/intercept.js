(() => {
  const send = XMLHttpRequest.prototype.send;

  function collect() {
    if (this.status !== 200 || !this.responseURL) return;
    if (!/\/datamart\/?$/.test(new URL(this.responseURL).pathname)) return;

    let response;
    if (this.responseType === "json") {
      response = this.response;
    } else if (!this.responseType || this.responseType === "text") {
      try {
        response = JSON.parse(this.responseText);
      } catch {
        return;
      }
    }
    if (!Array.isArray(response)) return;

    for (const block of response) {
      if (block?.obj_type !== "student_homeworks_materials" ||
          block.data_status !== "snapshot" || !Array.isArray(block.data)) continue;
      const tasks = block.data.filter(task => task?.plan_ready_date).map(task => ({
        id: task.homeworks_id ?? task.id,
        plan_ready_date: task.plan_ready_date,
        issue_date: task.issue_date,
        subject_name: task.subject_name,
        description: task.description,
        materials: Array.isArray(task.materials) ? task.materials.map(({ name, size, link }) => ({ name, size, link })) : []
      }));
      window.postMessage({
        type: "hw-copilot-week",
        student: block.student_id,
        interval: block.interval_id,
        tasks
      }, location.origin);
    }
  }

  XMLHttpRequest.prototype.send = function (...args) {
    this.addEventListener("loadend", collect, { once: true });
    return send.apply(this, args);
  };
})();
