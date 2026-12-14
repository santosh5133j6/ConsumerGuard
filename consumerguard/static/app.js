window.lucide?.createIcons();

const menu = document.querySelector("#menu");
const sidebar = document.querySelector(".sidebar");

function toggleMenu(open) {
  sidebar.classList.toggle("open", open);
  menu.setAttribute("aria-expanded", String(open));
  (open ? sidebar.querySelector("nav a") : menu).focus();
}

if (menu && sidebar) {
  menu.addEventListener("click", () => toggleMenu(!sidebar.classList.contains("open")));
  document.addEventListener("keydown", event => {
    if (event.key === "Escape" && sidebar.classList.contains("open")) toggleMenu(false);
  });
  document.addEventListener("click", event => {
    if (sidebar.classList.contains("open") && !sidebar.contains(event.target) && !menu.contains(event.target)) {
      toggleMenu(false);
    }
  });
}

document.querySelectorAll("[data-dismiss]").forEach(button => {
  button.addEventListener("click", () => button.closest(".toast").remove());
});

const dialog = document.querySelector("#confirm");
let pendingForm;
document.querySelectorAll("form[data-confirm]").forEach(form => {
  form.addEventListener("submit", event => {
    if (form.dataset.confirmed) return;
    event.preventDefault();
    pendingForm = form;
    dialog.returnValue = "";
    dialog.querySelector("#confirm-text").textContent = form.dataset.confirm;
    dialog.showModal();
  });
});
dialog.addEventListener("close", () => {
  if (dialog.returnValue === "delete" && pendingForm) {
    pendingForm.dataset.confirmed = "true";
    pendingForm.requestSubmit();
  }
  pendingForm = undefined;
});

document.querySelectorAll('form[method="post"]').forEach(form => {
  form.addEventListener("submit", event => {
    if (event.defaultPrevented) return;
    const button = event.submitter ?? form.querySelector("button");
    if (button) {
      button.classList.add("is-loading");
      button.disabled = true;
    }
  });
});
window.addEventListener("pageshow", () => {
  document.querySelectorAll(".is-loading").forEach(button => {
    button.classList.remove("is-loading");
    button.disabled = false;
  });
});

document.querySelectorAll("[data-copy]").forEach(button => {
  button.addEventListener("click", async () => {
    const status = document.querySelector("#copy-status");
    try {
      await navigator.clipboard.writeText(document.getElementById(button.dataset.copy).textContent);
      status.textContent = "Letter copied.";
    } catch {
      status.textContent = "Clipboard unavailable. Select and copy the letter or download it.";
    }
  });
});

if (window.Chart) {
  const colors = ["#8156f5", "#2ca99d", "#da6e9e", "#c97c23", "#5b8ee8", "#a68bcc", "#69a144", "#d65555"];
  const theme = getComputedStyle(document.documentElement);
  Chart.defaults.color = theme.getPropertyValue("--text").trim();
  Chart.defaults.borderColor = theme.getPropertyValue("--line").trim();
  const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  document.querySelectorAll("canvas[data-chart]").forEach(canvas => {
    const [title, type, values, series] = JSON.parse(canvas.dataset.chart);
    const stacked = type === "stacked";
    const datasets = stacked
      ? Object.entries(series).map(([label, data], index) => ({label, data, backgroundColor: colors[index]}))
      : [{label: title, data: Object.values(values), backgroundColor: colors, borderColor: colors[0], tension: .3}];
    new Chart(canvas, {
      type: stacked ? "bar" : type,
      data: {labels: stacked ? values : Object.keys(values), datasets},
      options: {
        maintainAspectRatio: false,
        animation: reduced ? false : {duration: 400},
        plugins: {legend: {display: stacked || type === "doughnut"}},
        scales: type === "doughnut" ? {} : {
          x: {stacked}, y: {stacked, beginAtZero: true, ticks: title.includes("INR") ? {} : {precision: 0}}
        }
      }
    });
  });
}
