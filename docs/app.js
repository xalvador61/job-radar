(() => {
  const STORAGE_KEY = "job_radar_tracker_v1";
  const PROFILE_KEY = "job_radar_profile_v1";

  function trackerKeyFor(profileId) {
    return profileId === "personal" ? STORAGE_KEY : `${STORAGE_KEY}_${profileId}`;
  }

  function loadTracker(profileId = "personal") {
    try {
      const raw = localStorage.getItem(trackerKeyFor(profileId));
      return raw ? JSON.parse(raw) : {};
    } catch {
      return {};
    }
  }

  function saveTracker() {
    try {
      localStorage.setItem(trackerKeyFor(state.profileId), JSON.stringify(state.tracker));
    } catch {
      // ignore storage quota errors
    }
  }

  const state = {
    data: null,
    profileId: "personal",
    statusFilter: "active", // active | saved | applied | hidden
    groupFilter: "all",
    workmodeFilter: "all",
    onlySpanish: false,
    onlyFresh: false,
    search: "",
    sort: "newest",
    tracker: loadTracker("personal"),
  };

  function getActiveProfile() {
    const profiles = state.data?.profiles || [];
    return profiles.find((p) => p.id === state.profileId) || profiles[0] || null;
  }

  function escapeHtml(str) {
    return String(str || "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function hoursSince(iso) {
    if (!iso) return Infinity;
    const ms = Date.now() - new Date(iso).getTime();
    if (Number.isNaN(ms)) return Infinity;
    return ms / 3600000;
  }

  function formatRelativeTime(iso) {
    if (!iso) return "necunoscut";
    const diffSec = Math.max(0, Math.floor((Date.now() - new Date(iso).getTime()) / 1000));
    if (Number.isNaN(diffSec)) return iso;
    if (diffSec < 60) return "chiar acum";
    const mins = Math.floor(diffSec / 60);
    if (mins < 60) return `acum ${mins} min`;
    const hours = Math.floor(mins / 60);
    if (hours < 24) return `acum ${hours}h`;
    const days = Math.floor(hours / 24);
    return days === 1 ? "acum 1 zi" : `acum ${days} zile`;
  }

  function isSpanishJob(match) {
    return (match?.badges || []).some((b) => b.toLowerCase().includes("spaniol"));
  }

  function getJobsForProfile() {
    if (!state.data?.jobs) return [];
    return state.data.jobs.filter((job) => job.profiles && job.profiles[state.profileId]);
  }

  function renderGroupFilters() {
    const container = document.getElementById("group-filters");
    const prof = getActiveProfile();
    const groups = prof?.role_groups || [];
    const buttons = [
      `<span class="filter-label">Categorie:</span>`,
      `<button class="chip ${state.groupFilter === "all" ? "active" : ""}" data-group="all" type="button">Toate</button>`,
      ...groups.map(
        (g) =>
          `<button class="chip ${state.groupFilter === g.id ? "active" : ""}" data-group="${escapeHtml(g.id)}" type="button">${escapeHtml(g.emoji || "💼")} ${escapeHtml(g.label)}</button>`
      ),
    ];
    container.innerHTML = buttons.join("");
  }

  function renderSources() {
    const grid = document.getElementById("sources-grid");
    const sources = state.data?.sources || [];
    grid.innerHTML = sources
      .map((src) => {
        const st = String(src.status || "ok");
        const cls = st.startsWith("ok")
          ? "ok"
          : st.startsWith("error")
          ? "error"
          : st.startsWith("partial")
          ? "partial"
          : "skipped";
        return `
          <div class="source-item">
            <div>
              <strong>${escapeHtml(src.name)}</strong>
              <div class="muted">${src.fetched || 0} scanate</div>
            </div>
            <span class="source-status ${cls}">${escapeHtml(st)}</span>
          </div>
        `;
      })
      .join("");
  }

  function renderStats(profileJobs) {
    const visibleJobs = profileJobs.filter((j) => state.tracker[j.id] !== "hidden");
    const freshCount = visibleJobs.filter((j) => hoursSince(j.first_seen_at) <= 24).length;

    const prof = getActiveProfile();
    const primaryGroup = prof?.role_groups?.[0];
    const primaryGroupId = primaryGroup?.id || "datacenter";
    const groupCount = visibleJobs.filter(
      (j) => j.profiles[state.profileId]?.role_group_id === primaryGroupId
    ).length;
    const esCount = visibleJobs.filter((j) => isSpanishJob(j.profiles[state.profileId])).length;

    document.getElementById("stat-total").textContent = String(visibleJobs.length);
    document.getElementById("stat-fresh").textContent = String(freshCount);
    document.getElementById("stat-dc").textContent = String(groupCount);
    const groupLabelEl = document.getElementById("stat-group-label");
    if (groupLabelEl && primaryGroup) {
      groupLabelEl.textContent = `${primaryGroup.emoji || "💼"} ${primaryGroup.label}`;
    }
    document.getElementById("stat-spanish").textContent = String(esCount);

    const hasSpanish = esCount > 0 || state.profileId === "personal";
    document.getElementById("chip-spanish").classList.toggle("hidden", !hasSpanish);
    const spanishCard = document.getElementById("stat-card-spanish");
    if (spanishCard) {
      spanishCard.classList.toggle("hidden", !hasSpanish);
    }
  }

  function renderJobs() {
    const profileJobs = getJobsForProfile();
    renderStats(profileJobs);

    const q = state.search.trim().toLowerCase();
    const filtered = profileJobs.filter((job) => {
      const match = job.profiles[state.profileId] || {};
      const userStatus = state.tracker[job.id] || "new";

      if (state.statusFilter === "active" && userStatus === "hidden") return false;
      if (state.statusFilter === "saved" && userStatus !== "saved") return false;
      if (state.statusFilter === "applied" && userStatus !== "applied") return false;
      if (state.statusFilter === "hidden" && userStatus !== "hidden") return false;

      if (state.groupFilter !== "all" && match.role_group_id !== state.groupFilter) return false;
      if (state.workmodeFilter !== "all" && job.workmode !== state.workmodeFilter) return false;
      if (state.onlySpanish && !isSpanishJob(match)) return false;
      if (state.onlyFresh && hoursSince(job.first_seen_at) > 24) return false;

      if (q) {
        const hay = [
          job.title,
          job.company,
          job.location,
          job.source,
          ...(job.sources || []),
          ...(match.matched_keywords || []),
          ...(match.badges || []),
          job.excerpt || "",
        ]
          .join(" ")
          .toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });

    filtered.sort((a, b) => {
      const ma = a.profiles[state.profileId] || {};
      const mb = b.profiles[state.profileId] || {};
      if (state.sort === "score") {
        return (mb.score || 0) - (ma.score || 0) || (b.first_seen_at || "").localeCompare(a.first_seen_at || "");
      }
      if (state.sort === "company") {
        return (a.company || "").localeCompare(b.company || "");
      }
      return (b.first_seen_at || "").localeCompare(a.first_seen_at || "") || (mb.score || 0) - (ma.score || 0);
    });

    document.getElementById("results-count").textContent =
      filtered.length === 1 ? "1 job afișat" : `${filtered.length} joburi afișate`;

    const listEl = document.getElementById("jobs-list");
    if (!filtered.length) {
      listEl.innerHTML = `
        <div class="empty-state">
          Niciun job nu corespunde filtrelor curente. Încearcă să resetezi un filtru sau revino după următoarea scanare.
        </div>
      `;
      return;
    }

    listEl.innerHTML = filtered
      .map((job) => {
        const match = job.profiles[state.profileId] || {};
        const score = match.score || 0;
        const scoreCls = score >= 80 ? "score-high" : score >= 65 ? "score-mid" : "score-low";
        const userStatus = state.tracker[job.id] || "new";
        const fresh = hoursSince(job.first_seen_at) <= 24;
        const wmLabel = { "on-site": "On-site", hybrid: "Hybrid", remote: "Remote" }[job.workmode] || "Nespecificat";
        const sourcesText = (job.sources && job.sources.length ? job.sources : [job.source]).join(", ");

        const badges = [];
        if (fresh) badges.push(`<span class="badge badge-fresh">⚡ NOU · ${escapeHtml(formatRelativeTime(job.first_seen_at))}</span>`);
        if (match.role_group_label) {
          badges.push(`<span class="badge badge-group">${escapeHtml(match.role_group_emoji || "")} ${escapeHtml(match.role_group_label)}</span>`);
        }
        badges.push(`<span class="badge">${escapeHtml(wmLabel)}</span>`);
        (match.badges || []).forEach((b) => {
          badges.push(`<span class="badge badge-spanish">${escapeHtml(b)}</span>`);
        });
        if (job.salary) {
          badges.push(`<span class="badge badge-salary">💰 ${escapeHtml(job.salary)}</span>`);
        }
        (match.matched_keywords || []).slice(0, 4).forEach((kw) => {
          badges.push(`<span class="badge">#${escapeHtml(kw)}</span>`);
        });

        const cardCls =
          userStatus === "applied" ? "job-card is-applied" : userStatus === "saved" ? "job-card is-saved" : "job-card";

        return `
          <article class="${cardCls}" data-job-id="${escapeHtml(job.id)}">
            <div class="job-main">
              <div class="job-top">
                <a class="job-title" href="${escapeHtml(job.url)}" target="_blank" rel="noopener noreferrer">
                  ${escapeHtml(job.title)}
                </a>
              </div>
              <div class="job-meta">
                <span class="job-company">${escapeHtml(job.company)}</span>
                <span>📍 ${escapeHtml(job.location || "România")}</span>
                <span>🔎 ${escapeHtml(sourcesText)}</span>
                <span>🕒 ${escapeHtml(formatRelativeTime(job.first_seen_at))}</span>
              </div>
              <div class="badges-row">${badges.join("")}</div>
              ${job.excerpt ? `<p class="job-excerpt">${escapeHtml(job.excerpt)}</p>` : ""}
            </div>
            <div class="job-side">
              <span class="score-pill ${scoreCls}">${score}% match</span>
              <div class="job-actions">
                <button class="btn-icon ${userStatus === "saved" ? "active-saved" : ""}" data-action="saved" type="button" title="Salvează">⭐</button>
                <button class="btn-icon ${userStatus === "applied" ? "active-applied" : ""}" data-action="applied" type="button" title="Marchează aplicat">✅</button>
                <button class="btn-icon" data-action="hidden" type="button" title="${userStatus === "hidden" ? "Readuce în listă" : "Ascunde"}">
                  ${userStatus === "hidden" ? "↩️" : "🚫"}
                </button>
                <a class="btn-apply" href="${escapeHtml(job.url)}" target="_blank" rel="noopener noreferrer">Aplică ↗</a>
              </div>
            </div>
          </article>
        `;
      })
      .join("");
  }

  function wireEvents() {
    document.getElementById("btn-sources").addEventListener("click", () => {
      document.getElementById("sources-panel").classList.toggle("hidden");
    });

    document.getElementById("search-input").addEventListener("input", (e) => {
      state.search = e.target.value;
      renderJobs();
    });

    document.getElementById("sort-select").addEventListener("change", (e) => {
      state.sort = e.target.value;
      renderJobs();
    });

    document.getElementById("status-filters").addEventListener("click", (e) => {
      const btn = e.target.closest("[data-status]");
      if (!btn) return;
      state.statusFilter = btn.dataset.status;
      document.querySelectorAll("#status-filters .chip").forEach((c) => c.classList.toggle("active", c === btn));
      renderJobs();
    });

    document.getElementById("group-filters").addEventListener("click", (e) => {
      const btn = e.target.closest("[data-group]");
      if (!btn) return;
      state.groupFilter = btn.dataset.group;
      document.querySelectorAll("#group-filters .chip").forEach((c) => c.classList.toggle("active", c === btn));
      renderJobs();
    });

    document.getElementById("workmode-filters").addEventListener("click", (e) => {
      const btn = e.target.closest("[data-wm]");
      if (!btn) return;
      state.workmodeFilter = btn.dataset.wm;
      document.querySelectorAll("#workmode-filters .chip").forEach((c) => c.classList.toggle("active", c === btn));
      renderJobs();
    });

    document.getElementById("chip-spanish").addEventListener("click", (e) => {
      state.onlySpanish = !state.onlySpanish;
      e.currentTarget.classList.toggle("active", state.onlySpanish);
      renderJobs();
    });

    document.getElementById("chip-fresh").addEventListener("click", (e) => {
      state.onlyFresh = !state.onlyFresh;
      e.currentTarget.classList.toggle("active", state.onlyFresh);
      renderJobs();
    });

    document.querySelectorAll(".stat-card").forEach((card) => {
      card.addEventListener("click", () => {
        const mode = card.dataset.quick;
        const primaryGroupId = getActiveProfile()?.role_groups?.[0]?.id || "datacenter";
        state.statusFilter = "active";
        state.groupFilter = mode === "group" ? primaryGroupId : "all";
        state.onlyFresh = mode === "fresh";
        state.onlySpanish = mode === "spanish";

        document.querySelectorAll("#status-filters .chip").forEach((c) => c.classList.toggle("active", c.dataset.status === "active"));
        document.querySelectorAll("#group-filters .chip").forEach((c) => c.classList.toggle("active", c.dataset.group === state.groupFilter));
        document.getElementById("chip-fresh").classList.toggle("active", state.onlyFresh);
        document.getElementById("chip-spanish").classList.toggle("active", state.onlySpanish);
        renderJobs();
      });
    });

    document.getElementById("jobs-list").addEventListener("click", (e) => {
      const btn = e.target.closest("[data-action]");
      if (!btn) return;
      const card = btn.closest("[data-job-id]");
      if (!card) return;
      const id = card.dataset.jobId;
      const action = btn.dataset.action;
      if (state.tracker[id] === action) {
        delete state.tracker[id];
      } else {
        state.tracker[id] = action;
      }
      saveTracker();
      renderJobs();
    });

    document.getElementById("profile-select").addEventListener("change", (e) => {
      state.profileId = e.target.value;
      try {
        localStorage.setItem(PROFILE_KEY, state.profileId);
      } catch {
        // ignore storage errors
      }
      state.groupFilter = "all";
      state.onlySpanish = false;
      state.tracker = loadTracker(state.profileId);
      document.getElementById("chip-spanish").classList.remove("active");
      const prof = getActiveProfile();
      if (prof) {
        document.getElementById("profile-subtitle").textContent = prof.name;
      }
      renderGroupFilters();
      renderJobs();
    });

    document.getElementById("btn-export").addEventListener("click", () => {
      const blob = new Blob([JSON.stringify(state.tracker, null, 2)], { type: "application/json" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `job-radar-tracker-${state.profileId}.json`;
      a.click();
      URL.revokeObjectURL(url);
    });

    document.getElementById("import-file").addEventListener("change", async (e) => {
      const file = e.target.files?.[0];
      if (!file) return;
      try {
        const parsed = JSON.parse(await file.text());
        if (parsed && typeof parsed === "object") {
          state.tracker = { ...state.tracker, ...parsed };
          saveTracker();
          renderJobs();
        }
      } catch {
        alert("Fișier JSON invalid.");
      }
      e.target.value = "";
    });
  }

  async function init() {
    wireEvents();
    try {
      const resp = await fetch(`data/jobs.json?t=${Date.now()}`, { cache: "no-store" });
      if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
      state.data = await resp.json();

      const profiles = state.data.profiles || [];
      let savedProfileId = null;
      try {
        savedProfileId = localStorage.getItem(PROFILE_KEY);
      } catch {
        savedProfileId = null;
      }
      const initialProfile =
        profiles.find((p) => p.id === savedProfileId) ||
        profiles.find((p) => p.id === "personal") ||
        profiles[0];

      if (initialProfile) {
        state.profileId = initialProfile.id;
        state.tracker = loadTracker(state.profileId);
        document.getElementById("profile-subtitle").textContent = initialProfile.name;
      }
      if (profiles.length > 1) {
        const sel = document.getElementById("profile-select");
        sel.innerHTML = profiles
          .map((p) => `<option value="${escapeHtml(p.id)}">${escapeHtml(p.name)}</option>`)
          .join("");
        sel.value = state.profileId;
        sel.classList.remove("hidden");
      }

      document.getElementById("last-scan").textContent =
        `Ultima scanare: ${formatRelativeTime(state.data.generated_at)}`;
      renderGroupFilters();
      renderSources();
      renderJobs();
    } catch (err) {
      document.getElementById("jobs-list").innerHTML = `
        <div class="empty-state">
          Nu s-au putut încărca datele (<code>data/jobs.json</code>). Rulează workflow-ul din GitHub Actions pentru prima scanare.
        </div>
      `;
      document.getElementById("last-scan").textContent = "Așteaptă prima scanare";
    }
  }

  init();
})();
