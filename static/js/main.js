// ExamPlanner: small helpers for the pages, without any library

// ---------- menu on small screens ----------
const menuButton = document.querySelector(".menu-button");
if (menuButton) {
  menuButton.addEventListener("click", () => {
    const open = document.body.classList.toggle("menu-open");
    menuButton.setAttribute("aria-expanded", open);
  });
}

// ---------- ask before a form that deletes or replaces something ----------
document.querySelectorAll("form[data-confirm]").forEach((form) => {
  form.addEventListener("submit", (event) => {
    if (!confirm(form.dataset.confirm)) {
      event.preventDefault();
    }
  });
});

document.querySelectorAll("[data-print]").forEach((button) => {
  button.addEventListener("click", () => window.print());
});

// ---------- seating page: show the slot as soon as it is chosen ----------
const slotSelect = document.querySelector("#slot-select");
if (slotSelect) {
  slotSelect.addEventListener("change", () => slotSelect.form.submit());
}

// ---------- search box above the lists ----------
const search = document.querySelector("#table-search");
if (search) {
  const rows = document.querySelectorAll("#list tbody tr");
  const count = document.querySelector("#table-count");
  search.addEventListener("input", () => {
    const words = search.value.toLowerCase().split(/\s+/);
    let shown = 0;
    rows.forEach((row) => {
      const text = row.textContent.toLowerCase();
      const match = words.every((word) => text.includes(word));
      row.hidden = !match;
      if (match) shown++;
    });
    count.textContent = shown === 0 ? "Nothing found" : shown + " shown";
  });
}

// ---------- timetable: click a paper, then click the new slot ----------
const grid = document.querySelector("#timetable");
if (grid) {
  const help = document.querySelector("#move-help");
  const helpText = help.textContent;
  const form = document.querySelector("#move-form");
  let selected = null;

  function clearSelection() {
    selected = null;
    grid.querySelectorAll(".paper").forEach((p) => p.setAttribute("aria-pressed", "false"));
    grid.querySelectorAll("td[data-slot]").forEach((cell) => cell.classList.remove("allowed", "blocked"));
    grid.querySelectorAll(".slot-note").forEach((note) => note.remove());
    help.textContent = helpText;
  }

  function showOption(option, code) {
    const cell = grid.querySelector(`td[data-slot="${option.slot_id}"]`);
    cell.classList.add(option.allowed ? "allowed" : "blocked");
    const note = document.createElement(option.allowed ? "button" : "p");
    note.className = "slot-note";
    note.textContent = option.allowed ? "Move here" : option.reason;
    if (option.allowed) {
      note.type = "button";
      note.addEventListener("click", () => {
        form.elements.course_code.value = code;
        form.elements.slot_id.value = option.slot_id;
        form.submit();
      });
    }
    cell.append(note);
  }

  async function select(paper) {
    const code = paper.dataset.code;
    const sameAgain = selected === code;
    clearSelection();
    if (sameAgain) return;          // the second click cancels

    selected = code;
    paper.setAttribute("aria-pressed", "true");
    const response = await fetch(grid.dataset.options.replace("CODE", encodeURIComponent(code)));
    if (selected !== code) return;  // another paper was clicked in the meantime
    if (!response.ok) {
      help.textContent = "Could not load the free slots. Reload the page and try again.";
      return;
    }
    const options = await response.json();
    options.forEach((option) => showOption(option, code));
    const free = options.filter((option) => option.allowed).length;
    help.textContent = `${code} can move to ${free} slot${free === 1 ? "" : "s"}. Press Esc to cancel.`;
  }

  grid.querySelectorAll(".paper").forEach((paper) => {
    paper.addEventListener("click", () => select(paper));
  });
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape") clearSelection();
  });
}
