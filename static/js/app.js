/* AgroAI Frontend Interactions */

document.addEventListener("DOMContentLoaded", () => {
  initThemeSystem();
  initSidebarToggle();
  initAnimatedCounters();
  initUploadZone();
  initHistoryCompare();
});

/* Light / Dark / System Theme Controller */
const THEME_STORAGE_KEY = "agroai-theme";

function getStoredThemePref() {
  try {
    const val = localStorage.getItem(THEME_STORAGE_KEY);
    return ["light", "dark", "system"].includes(val) ? val : "system";
  } catch {
    return "system";
  }
}

function resolveEffectiveTheme(pref) {
  if (pref === "dark" || pref === "light") return pref;
  return window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
}

function syncChartTheme(resolved) {
  if (typeof Chart === "undefined") return;
  const isDark = resolved === "dark";
  const textColor = isDark ? "#cfe3d5" : "#475569";
  const gridColor = isDark ? "rgba(148, 163, 184, 0.16)" : "rgba(148, 163, 184, 0.25)";

  Chart.defaults.color = textColor;
  Chart.defaults.borderColor = gridColor;

  if (Chart.instances) {
    Object.values(Chart.instances).forEach((chart) => {
      if (chart.options?.plugins?.legend?.labels) {
        chart.options.plugins.legend.labels.color = textColor;
      }
      if (chart.options?.scales) {
        Object.values(chart.options.scales).forEach((scale) => {
          if (scale.ticks) scale.ticks.color = textColor;
          if (scale.grid && scale.grid.display !== false) scale.grid.color = gridColor;
        });
      }
      chart.data?.datasets?.forEach((ds) => {
        if (ds.borderColor === "#fff" || ds.borderColor === "#111d16") {
          ds.borderColor = isDark ? "#111d16" : "#fff";
        }
      });
      chart.update("none");
    });
  }
}

function applyTheme(pref, persist = false) {
  const resolved = resolveEffectiveTheme(pref);
  document.documentElement.setAttribute("data-bs-theme", resolved);
  document.documentElement.setAttribute("data-theme-pref", pref);
  if (persist) {
    try {
      localStorage.setItem(THEME_STORAGE_KEY, pref);
    } catch {}
  }

  // Update trigger icon(s)
  const iconClass =
    pref === "light"
      ? "fa-solid fa-sun"
      : pref === "dark"
      ? "fa-solid fa-moon"
      : "fa-solid fa-circle-half-stroke";
  document.querySelectorAll("[data-theme-active-icon]").forEach((el) => {
    el.className = iconClass;
  });

  // Update dropdown active states & checkmarks
  document.querySelectorAll("[data-theme-set]").forEach((btn) => {
    const active = btn.dataset.themeSet === pref;
    btn.classList.toggle("active", active);
    btn.querySelector(".theme-check")?.classList.toggle("d-none", !active);
  });

  syncChartTheme(resolved);
}

function initThemeSystem() {
  applyTheme(getStoredThemePref(), false);

  document.querySelectorAll("[data-theme-set]").forEach((btn) => {
    btn.addEventListener("click", () => {
      applyTheme(btn.dataset.themeSet, true);
    });
  });

  if (window.matchMedia) {
    const mq = window.matchMedia("(prefers-color-scheme: dark)");
    const onChange = () => {
      if (getStoredThemePref() === "system") {
        applyTheme("system", false);
      }
    };
    if (mq.addEventListener) {
      mq.addEventListener("change", onChange);
    } else if (mq.addListener) {
      mq.addListener(onChange);
    }
  }
}

/* Responsive Sidebar Drawer */
function initSidebarToggle() {
  const toggleBtn = document.getElementById("sidebarToggleBtn");
  const sidebar = document.getElementById("appSidebar");
  const backdrop = document.getElementById("sidebarBackdrop");
  if (!toggleBtn || !sidebar || !backdrop) return;

  const close = () => {
    sidebar.classList.remove("open");
    backdrop.classList.remove("open");
  };
  toggleBtn.addEventListener("click", () => {
    sidebar.classList.toggle("open");
    backdrop.classList.toggle("open");
  });
  backdrop.addEventListener("click", close);
}

/* Animated KPI Counters */
function initAnimatedCounters() {
  const els = document.querySelectorAll("[data-counter]");
  if (!els.length) return;

  const animate = (el) => {
    const raw = el.dataset.counter;
    const target = parseFloat(raw);
    if (Number.isNaN(target)) return;
    const isFloat = raw.includes(".");
    const suffix = el.dataset.suffix || "";
    const duration = 700;
    const start = performance.now();

    const step = (now) => {
      const progress = Math.min((now - start) / duration, 1);
      const eased = 1 - Math.pow(1 - progress, 3);
      const value = target * eased;
      el.textContent = (isFloat ? value.toFixed(1) : Math.round(value).toString()) + suffix;
      if (progress < 1) requestAnimationFrame(step);
    };
    requestAnimationFrame(step);
  };

  if ("IntersectionObserver" in window) {
    const observer = new IntersectionObserver(
      (entries, obs) => {
        entries.forEach((entry) => {
          if (entry.isIntersecting) {
            animate(entry.target);
            obs.unobserve(entry.target);
          }
        });
      },
      { threshold: 0.25 }
    );
    els.forEach((el) => observer.observe(el));
  } else {
    els.forEach(animate);
  }
}

/* Drag-and-Drop Leaf Image Upload + Preview */
function initUploadZone() {
  const zone = document.getElementById("uploadZone");
  const input = document.getElementById("leafImageInput");
  const previewWrap = document.getElementById("previewWrapper");
  const previewImg = document.getElementById("previewImage");
  const fileMeta = document.getElementById("fileMeta");
  const removeBtn = document.getElementById("removeImageBtn");
  const submitBtn = document.getElementById("analyzeSubmitBtn");
  const clientErr = document.getElementById("uploadClientError");
  const form = document.getElementById("detectionForm");

  if (!zone || !input) return;

  const MAX_BYTES = 5 * 1024 * 1024;
  const ALLOWED = ["image/jpeg", "image/png", "image/jpg"];

  const showError = (msg) => {
    if (!clientErr) return;
    clientErr.textContent = msg;
    clientErr.classList.remove("d-none");
  };

  const clearError = () => {
    if (!clientErr) return;
    clientErr.textContent = "";
    clientErr.classList.add("d-none");
  };

  const clearPreview = () => {
    input.value = "";
    previewWrap?.classList.add("d-none");
    zone.classList.remove("d-none");
    if (previewImg) previewImg.src = "";
    if (submitBtn) submitBtn.disabled = true;
    clearError();
  };

  const handleFile = (file) => {
    clearError();
    if (!file) return;
    const ext = (file.name.split(".").pop() || "").toLowerCase();
    if (!ALLOWED.includes(file.type) && !["jpg", "jpeg", "png"].includes(ext)) {
      showError("Invalid file format. Please select a JPG, JPEG, or PNG image.");
      clearPreview();
      return;
    }
    if (file.size > MAX_BYTES) {
      showError("File is too large. Maximum allowed size is 5 MB.");
      clearPreview();
      return;
    }

    const reader = new FileReader();
    reader.onload = (e) => {
      if (previewImg) previewImg.src = e.target.result;
      if (fileMeta) {
        const kb = (file.size / 1024).toFixed(1);
        fileMeta.textContent = `${file.name} (${kb} KB)`;
      }
      zone.classList.add("d-none");
      previewWrap?.classList.remove("d-none");
      if (submitBtn && submitBtn.dataset.modelReady !== "false") {
        submitBtn.disabled = false;
      }
    };
    reader.readAsDataURL(file);
  };

  zone.addEventListener("click", () => input.click());
  zone.addEventListener("keydown", (e) => {
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      input.click();
    }
  });

  ["dragenter", "dragover"].forEach((ev) => {
    zone.addEventListener(ev, (e) => {
      e.preventDefault();
      e.stopPropagation();
      zone.classList.add("dragover");
    });
  });

  ["dragleave", "drop"].forEach((ev) => {
    zone.addEventListener(ev, (e) => {
      e.preventDefault();
      e.stopPropagation();
      zone.classList.remove("dragover");
    });
  });

  zone.addEventListener("drop", (e) => {
    const dt = e.dataTransfer;
    if (dt && dt.files && dt.files.length > 0) {
      input.files = dt.files;
      handleFile(dt.files[0]);
    }
  });

  input.addEventListener("change", () => {
    if (input.files && input.files.length > 0) handleFile(input.files[0]);
  });

  removeBtn?.addEventListener("click", clearPreview);

  form?.addEventListener("submit", () => {
    if (submitBtn && !submitBtn.disabled) {
      const label = submitBtn.dataset.analyzing || "Analyzing...";
      submitBtn.disabled = true;
      submitBtn.innerHTML = `<span class="spinner-border spinner-border-sm me-2" role="status"></span>${label}`;
    }
  });
}

/* Dashboard Chart.js Builder */
window.renderAgroCharts = function (charts) {
  if (typeof Chart === "undefined" || !charts) return;

  const isDark = document.documentElement.getAttribute("data-bs-theme") === "dark";
  const ringBorder = isDark ? "#111d16" : "#fff";
  syncChartTheme(isDark ? "dark" : "light");

  const palette = ["#166534", "#22c55e", "#ca8a04", "#0f766e", "#65a30d", "#dc2626", "#2563eb", "#7c3aed"];

  const emptyNote = (canvasId) => {
    const canvas = document.getElementById(canvasId);
    if (!canvas) return;
    const parent = canvas.parentElement;
    canvas.classList.add("d-none");
    if (!parent.querySelector(".chart-empty")) {
      const msg = document.createElement("div");
      msg.className = "chart-empty d-flex flex-column align-items-center justify-content-center h-100 text-muted small";
      msg.innerHTML = `<i class="fa-solid fa-chart-simple fa-2x mb-2 opacity-25"></i><span>No detection data yet. Scan a leaf to populate this chart.</span>`;
      parent.appendChild(msg);
    }
  };

  // 1. Disease Distribution Pie
  const distEl = document.getElementById("chartDiseaseDist");
  if (distEl) {
    if (!charts.disease_dist.values.length) {
      emptyNote("chartDiseaseDist");
    } else {
      new Chart(distEl, {
        type: "doughnut",
        data: {
          labels: charts.disease_dist.labels,
          datasets: [{ data: charts.disease_dist.values, backgroundColor: palette, borderWidth: 2, borderColor: ringBorder }],
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          plugins: { legend: { position: "bottom", labels: { boxWidth: 12, font: { size: 11 } } } },
        },
      });
    }
  }

  // 2. Monthly Trend Bar Chart
  const monthEl = document.getElementById("chartMonthly");
  if (monthEl) {
    const totalMonth = [...charts.monthly.healthy, ...charts.monthly.infected].reduce((a, b) => a + b, 0);
    if (!totalMonth) {
      emptyNote("chartMonthly");
    } else {
      new Chart(monthEl, {
        type: "bar",
        data: {
          labels: charts.monthly.labels,
          datasets: [
            { label: "Healthy", data: charts.monthly.healthy, backgroundColor: "#22c55e", borderRadius: 6 },
            { label: "Infected / Flagged", data: charts.monthly.infected, backgroundColor: "#dc2626", borderRadius: 6 },
          ],
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          scales: {
            x: { grid: { display: false } },
            y: { beginAtZero: true, ticks: { precision: 0 } },
          },
          plugins: { legend: { position: "bottom" } },
        },
      });
    }
  }

  // 3. Crop-wise Analysis Bar Chart
  const cropEl = document.getElementById("chartCropWise");
  if (cropEl) {
    if (!charts.crop_wise.labels.length) {
      emptyNote("chartCropWise");
    } else {
      new Chart(cropEl, {
        type: "bar",
        data: {
          labels: charts.crop_wise.labels,
          datasets: [
            { label: "Healthy", data: charts.crop_wise.healthy, backgroundColor: "#166534", borderRadius: 6 },
            { label: "Infected", data: charts.crop_wise.infected, backgroundColor: "#ca8a04", borderRadius: 6 },
          ],
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          scales: {
            x: { grid: { display: false } },
            y: { beginAtZero: true, ticks: { precision: 0 } },
          },
          plugins: { legend: { position: "bottom" } },
        },
      });
    }
  }

  // 4. Healthy vs Infected Pie
  const ratioEl = document.getElementById("chartHealthRatio");
  if (ratioEl) {
    const sum = charts.health_ratio.values.reduce((a, b) => a + b, 0);
    if (!sum) {
      emptyNote("chartHealthRatio");
    } else {
      new Chart(ratioEl, {
        type: "pie",
        data: {
          labels: charts.health_ratio.labels,
          datasets: [
            {
              data: charts.health_ratio.values,
              backgroundColor: ["#22c55e", "#dc2626", "#eab308"],
              borderWidth: 2,
              borderColor: ringBorder,
            },
          ],
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          plugins: { legend: { position: "bottom" } },
        },
      });
    }
  }
};

/* Side-by-Side Image Comparison in Detection History */
function initHistoryCompare() {
  const compareBtn = document.getElementById("compareBtn");
  const checkboxes = document.querySelectorAll(".compare-check");
  if (!compareBtn || !checkboxes.length) return;

  const updateState = () => {
    const selected = Array.from(checkboxes).filter((c) => c.checked);
    compareBtn.disabled = selected.length !== 2;
    compareBtn.innerHTML = `<i class="fa-solid fa-code-compare me-1"></i>Compare (${selected.length}/2)`;
    if (selected.length >= 2) {
      checkboxes.forEach((c) => {
        if (!c.checked) c.disabled = true;
      });
    } else {
      checkboxes.forEach((c) => (c.disabled = false));
    }
  };

  checkboxes.forEach((cb) => cb.addEventListener("change", updateState));

  compareBtn.addEventListener("click", () => {
    const selected = Array.from(checkboxes).filter((c) => c.checked);
    if (selected.length !== 2) return;
    const container = document.getElementById("compareModalBody");
    if (!container) return;

    container.innerHTML = selected
      .map((cb) => {
        const d = cb.dataset;
        const badgeClass = d.healthy === "true" ? "badge-soft-success" : "badge-soft-danger";
        const badgeText = d.healthy === "true" ? "Healthy" : "Infected";
        return `
          <div class="col-md-6">
            <div class="agro-card p-3 h-100">
              <img src="${d.img}" alt="${d.disease}" class="w-100 rounded-3 mb-3 border" style="height:240px;object-fit:cover;">
              <div class="d-flex justify-content-between align-items-center mb-2">
                <span class="badge ${badgeClass} rounded-pill px-3 py-1">${badgeText}</span>
                <span class="text-muted small">${d.date}</span>
              </div>
              <h6 class="fw-bold mb-1">${d.disease}</h6>
              <p class="small text-muted mb-2">${d.crop}</p>
              <div class="small fw-semibold mb-1">Confidence: ${d.confidence}%</div>
              <div class="confidence-meter">
                <div class="confidence-fill ${parseFloat(d.confidence) >= 75 ? "high" : parseFloat(d.confidence) >= 60 ? "medium" : "low"}" style="width:${d.confidence}%"></div>
              </div>
            </div>
          </div>`;
      })
      .join("");

    const modalEl = document.getElementById("compareModal");
    if (modalEl && typeof bootstrap !== "undefined") {
      new bootstrap.Modal(modalEl).show();
    }
  });
}
