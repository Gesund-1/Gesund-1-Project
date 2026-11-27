/* ============================================
   MYVAULT - Frontend Logic
   ============================================ */

const $ = (sel) => document.querySelector(sel);
const $$ = (sel) => document.querySelectorAll(sel);

// ---------- State ----------
let allNotes = [];
let allBookmarks = [];
let allArticles = [];
let activeFilter = "all";
let iframeTimeout = null;

// ---------- Init ----------
document.addEventListener("DOMContentLoaded", async () => {
  lucide.createIcons();
  initTheme();
  bindNav();
  bindForms();
  bindFilters();
  bindIframe();
  bindReader();
  bindArticleForm();
  
  await Promise.all([loadNotes(), loadBookmarks(), loadArticles()]);
  lucide.createIcons();
});

// ============================================
// THEME
// ============================================
function initTheme() {
  const saved = localStorage.getItem("theme") || "dark";
  document.documentElement.setAttribute("data-theme", saved);
  updateThemeBtn();

  $("#themeToggle").addEventListener("click", () => {
    const current = document.documentElement.getAttribute("data-theme");
    const next = current === "dark" ? "light" : "dark";
    document.documentElement.setAttribute("data-theme", next);
    localStorage.setItem("theme", next);
    updateThemeBtn();
  });
}

function updateThemeBtn() {
  const isDark = document.documentElement.getAttribute("data-theme") === "dark";
  const btn = $("#themeToggle");
  btn.innerHTML = isDark
    ? '<i data-lucide="sun"></i><span>Light Mode</span>'
    : '<i data-lucide="moon"></i><span>Dark Mode</span>';
  lucide.createIcons();
}

// ============================================
// NAVIGASI VIEW
// ============================================
function bindNav() {
  $$(".nav-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      $$(".nav-btn").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      $$(".view").forEach((v) => v.classList.remove("active"));
      $(`#view-${btn.dataset.view}`).classList.add("active");
      closeIframe();
      closeReader();
    });
  });
}

// ============================================
// FILTER NOTES
// ============================================
function bindFilters() {
  $$(".chip").forEach((chip) => {
    chip.addEventListener("click", () => {
      $$(".chip").forEach((c) => c.classList.remove("active"));
      chip.classList.add("active");
      activeFilter = chip.dataset.filter;
      renderNotes();
    });
  });
}

// ============================================
// TOAST
// ============================================
let toastTimer = null;
function toast(msg, isError = false) {
  const el = $("#toast");
  el.textContent = msg;
  el.classList.toggle("error", isError);
  el.classList.remove("hidden");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.classList.add("hidden"), 2500);
}

// ============================================
// NOTES
// ============================================
async function loadNotes() {
  try {
    const res = await fetch("/api/notes");
    allNotes = await res.json();
    renderNotes();
  } catch {
    toast("Gagal memuat catatan", true);
  }
}

function renderNotes() {
  const list = $("#notesList");
  const data = activeFilter === "all"
    ? allNotes
    : allNotes.filter((n) => n.category === activeFilter);

  if (data.length === 0) {
    list.innerHTML = `<p style="color:var(--text-dim);font-size:.9rem">
      Belum ada catatan${activeFilter !== "all" ? " di kategori ini" : ""}.
    </p>`;
    return;
  }

  const labels = { todo: "To-Do", ide: "Ide", tempat: "Tempat" };

  list.innerHTML = data.map((n) => `
    <div class="item-card">
      <h3>${escapeHtml(n.title)}</h3>
      ${n.content ? `<p>${escapeHtml(n.content)}</p>` : ""}
      <div class="meta">
        <span class="tag">${labels[n.category] || n.category}</span>
        <div class="card-actions">
          <button class="icon-btn" title="Hapus" onclick="deleteNote('${n.id}')">
            <i data-lucide="trash-2" width="15" height="15"></i>
          </button>
        </div>
      </div>
    </div>
  `).join("");

  lucide.createIcons();
}

async function deleteNote(id) {
  if (!confirm("Hapus catatan ini?")) return;
  try {
    await fetch(`/api/notes/${id}`, { method: "DELETE" });
    toast("Catatan dihapus");
    await loadNotes();
  } catch {
    toast("Gagal menghapus", true);
  }
}

function bindForms() {
  // Form note
  $("#noteForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const payload = {
      title: $("#noteTitle").value.trim(),
      content: $("#noteContent").value.trim(),
      category: $("#noteCategory").value,
    };
    if (!payload.title) return;

    try {
      const res = await fetch("/api/notes", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      if (!res.ok) throw new Error();
      e.target.reset();
      toast("Catatan ditambahkan");
      await loadNotes();
    } catch {
      toast("Gagal menambah catatan", true);
    }
  });

  // Form bookmark
  $("#bookmarkForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const payload = {
      title: $("#bmTitle").value.trim(),
      url: $("#bmUrl").value.trim(),
    };
    if (!payload.title || !payload.url) return;

    try {
      const res = await fetch("/api/bookmarks", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      if (!res.ok) throw new Error();
      e.target.reset();
      toast("Bookmark disimpan");
      await loadBookmarks();
    } catch {
      toast("Gagal menyimpan bookmark", true);
    }
  });
}

// ============================================
// BOOKMARKS
// ============================================
async function loadBookmarks() {
  try {
    const res = await fetch("/api/bookmarks");
    allBookmarks = await res.json();
    renderBookmarks();
  } catch {
    toast("Gagal memuat bookmark", true);
  }
}

function renderBookmarks() {
  const list = $("#bookmarksList");

  if (allBookmarks.length === 0) {
    list.innerHTML = `<p style="color:var(--text-dim);font-size:.9rem">
      Belum ada bookmark. Tambahkan link keren di atas!
    </p>`;
    return;
  }

  list.innerHTML = allBookmarks.map((b) => {
    const domain = safeDomain(b.url);
    const favicon = `https://www.google.com/s2/favicons?domain=${domain}&sz=64`;
    return `
      <div class="item-card bm-card" onclick="openIframe('${escapeAttr(b.url)}', '${escapeAttr(b.title)}')">
        <div style="display:flex;align-items:center;">
          <span class="favicon"><img src="${favicon}" alt="" onerror="this.style.display='none'"></span>
          <h3 style="margin:0;">${escapeHtml(b.title)}</h3>
        </div>
        <div class="url">${escapeHtml(b.url)}</div>
        <div class="meta">
          <span style="font-size:.72rem;color:var(--text-dim)">klik untuk preview</span>
          <div class="card-actions">
            <button class="icon-btn" title="Hapus"
              onclick="event.stopPropagation(); deleteBookmark('${b.id}')">
              <i data-lucide="trash-2" width="15" height="15"></i>
            </button>
          </div>
        </div>
      </div>
    `;
  }).join("");

  lucide.createIcons();
}

async function deleteBookmark(id) {
  if (!confirm("Hapus bookmark ini?")) return;
  try {
    await fetch(`/api/bookmarks/${id}`, { method: "DELETE" });
    toast("Bookmark dihapus");
    await loadBookmarks();
  } catch {
    toast("Gagal menghapus", true);
  }
}

// ============================================
// IFRAME PREVIEW
// ============================================
function bindIframe() {
  $("#iframeClose").addEventListener("click", closeIframe);
}

function openIframe(url, title) {
  const panel = $("#iframePanel");
  const frame = $("#previewFrame");
  const fallback = $("#iframeFallback");
  const headTitle = $("#iframeTitle");

  headTitle.textContent = title;
  $("#iframeNewTab").href = url;
  $("#fallbackLink").href = url;

  frame.src = url;
  fallback.classList.add("hidden");
  panel.classList.remove("hidden");

  clearTimeout(iframeTimeout);
  iframeTimeout = setTimeout(() => {
    try {
      const doc = frame.contentDocument;
      if (!doc || doc.URL === "about:blank") {
        fallback.classList.remove("hidden");
      }
    } catch {
      // Cross-origin: kemungkinan berhasil load. Biarkan.
    }
  }, 2500);

  frame.onload = () => {
    clearTimeout(iframeTimeout);
    try {
      if (!frame.contentDocument || frame.contentDocument.body?.innerHTML === "") {
        fallback.classList.remove("hidden");
      }
    } catch { }
  };

  frame.onerror = () => {
    fallback.classList.remove("hidden");
  };
}

function closeIframe() {
  const panel = $("#iframePanel");
  const frame = $("#previewFrame");
  if(panel) panel.classList.add("hidden");
  if(frame) frame.src = "about:blank";
  clearTimeout(iframeTimeout);
}

// ============================================
// READ LATER (ARTICLES)
// ============================================
async function loadArticles() {
  try {
    const res = await fetch("/api/articles");
    allArticles = await res.json();
    renderArticles();
  } catch {
    toast("Gagal memuat artikel", true);
  }
}

function renderArticles() {
  const list = $("#articlesList");

  if (allArticles.length === 0) {
    list.innerHTML = `<p style="color:var(--text-dim);font-size:.9rem">
      Belum ada artikel tersimpan. Paste link di atas!
    </p>`;
    return;
  }

  list.innerHTML = allArticles.map((a) => {
    const domain = safeDomain(a.url);
    const date = new Date(a.created_at).toLocaleDateString("id-ID");
    return `
      <div class="item-card bm-card" onclick="openReader('${a.id}')">
        <div style="display:flex;align-items:center;margin-bottom:8px;">
          <span class="favicon"><img src="https://www.google.com/s2/favicons?domain=${domain}&sz=64" alt="" onerror="this.style.display='none'"></span>
          <span style="font-size:.75rem;color:var(--text-dim);margin-left:8px">${domain}</span>
        </div>
        <h3 style="margin-bottom:8px;">${escapeHtml(a.title)}</h3>
        <p style="font-size:.8rem;display:-webkit-box;-webkit-line-clamp:3;-webkit-box-orient:vertical;overflow:hidden;">
          ${escapeHtml(a.content.substring(0, 150))}...
        </p>
        <div class="meta">
          <span style="font-size:.72rem">${date}</span>
          <div class="card-actions">
            <button class="icon-btn" title="Hapus" onclick="event.stopPropagation(); deleteArticle('${a.id}')">
              <i data-lucide="trash-2" width="15" height="15"></i>
            </button>
          </div>
        </div>
      </div>
    `;
  }).join("");

  lucide.createIcons();
}

async function deleteArticle(id) {
  if (!confirm("Hapus artikel ini?")) return;
  try {
    await fetch(`/api/articles/${id}`, { method: "DELETE" });
    toast("Artikel dihapus");
    await loadArticles();
  } catch {
    toast("Gagal menghapus", true);
  }
}

function openReader(id) {
  const article = allArticles.find((a) => a.id === id);
  if (!article) return;

  $("#readerTitle").textContent = safeDomain(article.url);
  $("#readerHeadline").textContent = article.title;
  $("#readerText").textContent = article.content;
  $("#readerOriginal").href = article.url;
  $("#readerPanel").classList.remove("hidden");
}

function closeReader() {
  const panel = $("#readerPanel");
  if(panel) panel.classList.add("hidden");
}

function bindReader() {
  $("#readerClose").addEventListener("click", closeReader);
}

function bindArticleForm() {
  $("#articleForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const url = $("#artUrl").value.trim();
    if (!url) return;

    const btn = e.target.querySelector("button");
    const originalText = btn.innerHTML;
    btn.innerHTML = "Mengekstrak...";
    btn.disabled = true;

    try {
      const res = await fetch("/api/articles", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ url }),
      });
      
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || "Gagal");

      e.target.reset();
      toast("Artikel berhasil disimpan!");
      await loadArticles();
    } catch (err) {
      toast(err.message || "Gagal mengambil artikel", true);
    } finally {
      btn.innerHTML = originalText;
      btn.disabled = false;
      lucide.createIcons();
    }
  });
}

// ============================================
// HELPERS
// ============================================
function escapeHtml(s) {
  return String(s)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function escapeAttr(s) {
  return String(s).replace(/'/g, "\\'").replace(/"/g, "&quot;");
}

function safeDomain(url) {
  try {
    return new URL(url).hostname;
  } catch {
    return url;
  }
}
