/* Structured Resume Editor (Vanilla JS, serialized cleanly to hidden JSON field) */

(function () {
  const root = document.getElementById("resume-editor-app");
  if (!root) return;

  const payloadInput = document.getElementById("id_structured_payload");
  const form = root.closest("form");
  let state;

  try {
    state = JSON.parse(payloadInput.value || "{}");
  } catch (e) {
    state = {};
  }

  const ensureArray = (key) => {
    if (!Array.isArray(state[key])) state[key] = [];
    return state[key];
  };

  function syncPayload() {
    if (payloadInput) {
      payloadInput.value = JSON.stringify(state);
    }
  }

  function createInput(labelText, value, onChange, isTextarea) {
    const wrap = document.createElement("div");
    wrap.className = "form-field";
    const label = document.createElement("label");
    label.className = "form-label";
    label.textContent = labelText;
    const el = document.createElement(isTextarea ? "textarea" : "input");
    if (!isTextarea) el.type = "text";
    el.className = "form-control";
    el.value = value || "";
    el.addEventListener("input", function () {
      onChange(el.value);
      syncPayload();
    });
    wrap.appendChild(label);
    wrap.appendChild(el);
    return wrap;
  }

  function renderSection(containerId, key, emptyFactory, renderFields) {
    const container = document.getElementById(containerId);
    if (!container) return;
    container.innerHTML = "";
    const items = ensureArray(key);

    if (items.length === 0) {
      const emptyMsg = document.createElement("p");
      emptyMsg.className = "muted";
      emptyMsg.textContent = "No entries yet. Click Add to include items in this section.";
      container.appendChild(emptyMsg);
    }

    items.forEach(function (item, idx) {
      const card = document.createElement("div");
      card.className = "well-inset";
      card.style.marginBottom = "0.85rem";

      const header = document.createElement("div");
      header.className = "flex-between";
      header.style.marginBottom = "0.65rem";
      const title = document.createElement("strong");
      title.textContent = "#" + (idx + 1);

      const removeBtn = document.createElement("button");
      removeBtn.type = "button";
      removeBtn.className = "btn btn--sm";
      removeBtn.textContent = "Remove";
      removeBtn.addEventListener("click", function () {
        items.splice(idx, 1);
        syncPayload();
        renderAll();
      });

      header.appendChild(title);
      header.appendChild(removeBtn);
      card.appendChild(header);

      renderFields(card, item);
      container.appendChild(card);
    });

    const addBtn = document.querySelector('[data-add-section="' + key + '"]');
    if (addBtn && !addBtn.dataset.bound) {
      addBtn.dataset.bound = "true";
      addBtn.addEventListener("click", function () {
        ensureArray(key).push(emptyFactory());
        syncPayload();
        renderAll();
      });
    }
  }

  function renderSimpleList(containerId, key, placeholder) {
    const container = document.getElementById(containerId);
    if (!container) return;
    container.innerHTML = "";
    const items = ensureArray(key);
    const wrap = document.createElement("div");
    wrap.className = "form-field";
    const area = document.createElement("textarea");
    area.className = "form-control";
    area.rows = 3;
    area.placeholder = placeholder;
    area.value = items.join("\n");
    area.addEventListener("input", function () {
      state[key] = area.value
        .split(/\r?\n/)
        .map((s) => s.trim())
        .filter(Boolean);
      syncPayload();
    });
    wrap.appendChild(area);
    container.appendChild(wrap);
  }

  function renderAll() {
    renderSection(
      "editor-education",
      "education",
      () => ({ institution: "", degree: "", field_of_study: "", location: "", start_date: "", end_date: "", grade: "", description: "" }),
      (card, item) => {
        const grid = document.createElement("div");
        grid.className = "grid grid-2";
        grid.appendChild(createInput("Institution", item.institution, (v) => (item.institution = v)));
        grid.appendChild(createInput("Degree", item.degree, (v) => (item.degree = v)));
        grid.appendChild(createInput("Field of study", item.field_of_study, (v) => (item.field_of_study = v)));
        grid.appendChild(createInput("Grade / GPA", item.grade, (v) => (item.grade = v)));
        grid.appendChild(createInput("Start date", item.start_date, (v) => (item.start_date = v)));
        grid.appendChild(createInput("End date", item.end_date, (v) => (item.end_date = v)));
        card.appendChild(grid);
        card.appendChild(createInput("Details (optional)", item.description, (v) => (item.description = v), true));
      }
    );

    renderSection(
      "editor-experience",
      "experience",
      () => ({ company: "", role: "", employment_type: "", location: "", start_date: "", end_date: "", description: "", bullets: [] }),
      (card, item) => {
        const grid = document.createElement("div");
        grid.className = "grid grid-2";
        grid.appendChild(createInput("Role / Title", item.role, (v) => (item.role = v)));
        grid.appendChild(createInput("Company", item.company, (v) => (item.company = v)));
        grid.appendChild(createInput("Start date", item.start_date, (v) => (item.start_date = v)));
        grid.appendChild(createInput("End date", item.end_date, (v) => (item.end_date = v)));
        grid.appendChild(createInput("Location", item.location, (v) => (item.location = v)));
        grid.appendChild(createInput("Type (e.g., Internship)", item.employment_type, (v) => (item.employment_type = v)));
        card.appendChild(grid);
        card.appendChild(createInput("Overview", item.description, (v) => (item.description = v), true));
        card.appendChild(
          createInput(
            "Bullet points (one per line)",
            (item.bullets || []).join("\n"),
            (v) => (item.bullets = v.split(/\r?\n/).map((s) => s.trim()).filter(Boolean)),
            true
          )
        );
      }
    );

    renderSection(
      "editor-projects",
      "projects",
      () => ({ title: "", role: "", technologies: "", project_url: "", description: "", bullets: [] }),
      (card, item) => {
        const grid = document.createElement("div");
        grid.className = "grid grid-2";
        grid.appendChild(createInput("Project title", item.title, (v) => (item.title = v)));
        grid.appendChild(createInput("Technologies", item.technologies, (v) => (item.technologies = v)));
        grid.appendChild(createInput("Role", item.role, (v) => (item.role = v)));
        grid.appendChild(createInput("Project URL", item.project_url, (v) => (item.project_url = v)));
        card.appendChild(grid);
        card.appendChild(createInput("Description", item.description, (v) => (item.description = v), true));
        card.appendChild(
          createInput(
            "Key outcomes / bullets (one per line)",
            (item.bullets || []).join("\n"),
            (v) => (item.bullets = v.split(/\r?\n/).map((s) => s.trim()).filter(Boolean)),
            true
          )
        );
      }
    );

    // Skills as editable comma/line text
    const skillsContainer = document.getElementById("editor-skills");
    if (skillsContainer) {
      skillsContainer.innerHTML = "";
      const skills = ensureArray("skills");
      const area = document.createElement("textarea");
      area.className = "form-control";
      area.rows = 3;
      area.placeholder = "Python, Django, HTMX, SQL, Git";
      area.value = skills.map((s) => (typeof s === "string" ? s : s.name)).filter(Boolean).join(", ");
      area.addEventListener("input", function () {
        state.skills = area.value
          .split(",")
          .map((s) => s.trim())
          .filter(Boolean)
          .map((name) => ({ name: name, category: "Technical", proficiency: "" }));
        syncPayload();
      });
      skillsContainer.appendChild(area);
    }

    renderSection(
      "editor-certifications",
      "certifications",
      () => ({ name: "", issuer: "", issue_date: "", credential_url: "" }),
      (card, item) => {
        const grid = document.createElement("div");
        grid.className = "grid grid-2";
        grid.appendChild(createInput("Certification name", item.name, (v) => (item.name = v)));
        grid.appendChild(createInput("Issuer", item.issuer, (v) => (item.issuer = v)));
        grid.appendChild(createInput("Issue date", item.issue_date, (v) => (item.issue_date = v)));
        grid.appendChild(createInput("Credential URL", item.credential_url, (v) => (item.credential_url = v)));
        card.appendChild(grid);
      }
    );

    renderSimpleList("editor-achievements", "achievements", "One achievement per line");
    renderSimpleList("editor-languages", "languages", "One language per line (e.g., English - Fluent)");
  }

  if (form) {
    form.addEventListener("submit", syncPayload);
  }

  renderAll();
})();
