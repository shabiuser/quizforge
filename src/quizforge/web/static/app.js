(() => {
  const dropzone = document.getElementById("dropzone");
  const fileInput = document.getElementById("fileInput");
  const selectedFileEl = document.getElementById("selectedFile");
  const convertBtn = document.getElementById("convertBtn");
  const resetBtn = document.getElementById("resetBtn");
  const deckNameInput = document.getElementById("deckName");
  const statusBox = document.getElementById("statusBox");
  const previewEmpty = document.getElementById("previewEmpty");
  const previewContent = document.getElementById("previewContent");
  const previewBadge = document.getElementById("previewBadge");
  const metaTitle = document.getElementById("metaTitle");
  const metaFormat = document.getElementById("metaFormat");
  const metaEncoding = document.getElementById("metaEncoding");
  const metaTotal = document.getElementById("metaTotal");
  const sectionChips = document.getElementById("sectionChips");
  const questionList = document.getElementById("questionList");
  const healthStatus = document.getElementById("healthStatus");

  let currentFile = null;

  function escapeHtml(text) {
    const div = document.createElement("div");
    div.textContent = text == null ? "" : String(text);
    return div.innerHTML;
  }

  function showStatus(message, type = "info") {
    statusBox.textContent = message;
    statusBox.className = `status-box status-${type}`;
    statusBox.classList.remove("hidden");
  }

  function clearStatus() {
    statusBox.classList.add("hidden");
    statusBox.textContent = "";
  }

  function getSelectedFormats() {
    return Array.from(document.querySelectorAll('input[name="fmt"]:checked')).map((el) => el.value);
  }

  function resetAll() {
    currentFile = null;
    fileInput.value = "";
    selectedFileEl.classList.add("hidden");
    selectedFileEl.textContent = "";
    convertBtn.disabled = true;
    resetBtn.disabled = true;
    previewEmpty.classList.remove("hidden");
    previewContent.classList.add("hidden");
    previewBadge.classList.add("hidden");
    questionList.innerHTML = "";
    sectionChips.innerHTML = "";
    clearStatus();
  }

  function renderPreview(data) {
    previewEmpty.classList.add("hidden");
    previewContent.classList.remove("hidden");
    previewBadge.textContent = `预览前 ${data.preview_count} / ${data.total_questions} 题`;
    previewBadge.classList.remove("hidden");

    metaTitle.textContent = data.title || "未命名题库";
    metaFormat.textContent = data.source_format || "unknown";
    metaEncoding.textContent = data.source_encoding || "utf-8";
    metaTotal.textContent = String(data.total_questions || 0);

    sectionChips.innerHTML = (data.sections || [])
      .map((s) => `<span class="chip">${escapeHtml(s.title)}（${s.count}）</span>`)
      .join("");

    questionList.innerHTML = (data.preview_questions || [])
      .map((q) => {
        const opts = (q.options || [])
          .map((o) => `<li><strong>${escapeHtml(o.label)}.</strong> ${escapeHtml(o.text)}</li>`)
          .join("");
        const ans = q.answer
          ? `<div class="q-answer"><strong>答案：</strong>${escapeHtml(q.answer)}${
              q.explanation ? `<br><strong>解析：</strong>${escapeHtml(q.explanation)}` : ""
            }</div>`
          : "";
        return `
          <article class="q-card">
            <p class="q-stem"><span class="q-tag">${escapeHtml(q.question_type)}</span>${escapeHtml(q.number)}. ${escapeHtml(q.stem)}</p>
            ${opts ? `<ul class="q-options">${opts}</ul>` : ""}
            ${ans}
          </article>
        `;
      })
      .join("");
  }

  async function handleFile(file) {
    if (!file) return;
    currentFile = file;
    selectedFileEl.textContent = `已选择：${file.name}（${(file.size / 1024).toFixed(1)} KB）`;
    selectedFileEl.classList.remove("hidden");
    resetBtn.disabled = false;
    convertBtn.disabled = true;

    showStatus("正在探测文件格式并解析预览…", "info");
    const formData = new FormData();
    formData.append("file", file);

    try {
      const resp = await fetch("/api/preview", { method: "POST", body: formData });
      const payload = await resp.json();
      if (!resp.ok) {
        throw new Error(payload.detail || `解析失败 (HTTP ${resp.status})`);
      }
      renderPreview(payload);
      convertBtn.disabled = false;
      showStatus(`解析成功：共识别 ${payload.total_questions} 道题，可勾选格式后一键下载。`, "success");
    } catch (err) {
      previewEmpty.classList.remove("hidden");
      previewContent.classList.add("hidden");
      previewBadge.classList.add("hidden");
      showStatus(err.message || "解析失败，请检查文件格式。", "error");
    }
  }

  function extractDownloadName(resp, fallback) {
    const cd = resp.headers.get("content-disposition") || "";
    const utfMatch = cd.match(/filename\*=UTF-8''([^;]+)/i);
    if (utfMatch) {
      try { return decodeURIComponent(utfMatch[1]); } catch (_) {}
    }
    const plainMatch = cd.match(/filename="([^"]+)"/i);
    if (plainMatch) return plainMatch[1];
    return fallback;
  }

  async function handleConvert() {
    if (!currentFile) return;
    const formats = getSelectedFormats();
    if (formats.length === 0) {
      showStatus("请至少勾选一种导出格式。", "error");
      return;
    }

    convertBtn.disabled = true;
    showStatus(`正在生成 ${formats.join(", ").toUpperCase()}，请稍候…`, "info");

    const formData = new FormData();
    formData.append("file", currentFile);
    formData.append("formats", formats.join(","));
    if (deckNameInput.value.trim()) {
      formData.append("deck_name", deckNameInput.value.trim());
    }

    try {
      const resp = await fetch("/api/convert", { method: "POST", body: formData });
      if (!resp.ok) {
        let msg = `转换失败 (HTTP ${resp.status})`;
        try {
          const errJson = await resp.json();
          if (errJson.detail) msg = errJson.detail;
        } catch (_) {}
        throw new Error(msg);
      }
      const blob = await resp.blob();
      const filename = extractDownloadName(resp, "quizforge_export.zip");
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = filename;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
      showStatus(`转换完成！已开始下载 ${filename}（${(blob.size / 1024).toFixed(1)} KB）。`, "success");
    } catch (err) {
      showStatus(err.message || "转换失败，请稍后重试。", "error");
    } finally {
      convertBtn.disabled = false;
    }
  }

  // Events
  dropzone.addEventListener("click", () => fileInput.click());
  dropzone.addEventListener("keydown", (e) => {
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      fileInput.click();
    }
  });
  fileInput.addEventListener("change", (e) => handleFile(e.target.files[0]));

  ["dragenter", "dragover"].forEach((evt) => {
    dropzone.addEventListener(evt, (e) => {
      e.preventDefault();
      dropzone.classList.add("dragover");
    });
  });
  ["dragleave", "drop"].forEach((evt) => {
    dropzone.addEventListener(evt, (e) => {
      e.preventDefault();
      dropzone.classList.remove("dragover");
    });
  });
  dropzone.addEventListener("drop", (e) => {
    const file = e.dataTransfer.files && e.dataTransfer.files[0];
    if (file) handleFile(file);
  });

  convertBtn.addEventListener("click", handleConvert);
  resetBtn.addEventListener("click", resetAll);

  // Health check
  fetch("/health")
    .then((r) => r.json())
    .then((data) => {
      healthStatus.textContent = `服务正常 · v${data.version} · 上限 ${data.max_upload_mb} MB`;
    })
    .catch(() => {
      healthStatus.textContent = "服务状态未知";
    });
})();
