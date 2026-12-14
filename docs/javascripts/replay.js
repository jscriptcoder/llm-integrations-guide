// Adds "step through" controls to the replays. Without this script every step is simply visible.

const button = (label, onClick) => {
  const element = document.createElement("button");
  element.type = "button";
  element.textContent = label;
  element.addEventListener("click", onClick);
  return element;
};

const addControls = (replay) => {
  const agents = [...replay.querySelectorAll(".replay-agent")].map((agent) => ({
    steps: [...agent.querySelectorAll(".replay-steps > li")],
    outcome: agent.querySelector(".replay-outcome"),
  }));
  const last = Math.max(...agents.map(({ steps }) => steps.length));

  const status = document.createElement("span");
  status.setAttribute("role", "status");
  let shown = last;

  const show = (count) => {
    shown = count;
    agents.forEach(({ steps, outcome }) => {
      steps.forEach((step, index) => (step.hidden = index >= count));
      outcome.hidden = count < steps.length;
    });
    const finished = count === last;
    start.hidden = !finished;
    next.hidden = finished;
    all.hidden = finished;
    status.textContent = finished ? "" : `Step ${count} of ${last}`;
  };

  // Focus follows the visible button, so the keyboard never lands on a hidden one.
  const start = button("Step through", () => {
    show(1);
    next.focus();
  });
  const next = button("Next step", () => {
    show(shown + 1);
    if (shown === last) start.focus();
  });
  const all = button("Show all", () => {
    show(last);
    start.focus();
  });

  const controls = document.createElement("div");
  controls.className = "replay-controls";
  controls.append(start, next, all, status);
  replay.prepend(controls);
  show(last);
};

// document$ also fires after the site's instant navigation, which doesn't reload the page.
document$.subscribe(() => {
  document.querySelectorAll(".replay:not(:has(.replay-controls))").forEach(addControls);
});
