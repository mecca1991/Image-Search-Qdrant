const uploadZone = document.getElementById("upload-zone");
const fileInput = document.getElementById("file-input");
const querySection = document.getElementById("query-section");
const queryPreview = document.getElementById("query-preview");
const loadingSection = document.getElementById("loading-section");
const messageSection = document.getElementById("message-section");
const messageCard = document.getElementById("message-card");
const resultsSection = document.getElementById("results-section");
const tiles = document.getElementById("tiles");
const ALLOWED_MIME_TYPES = new Set(["image/png", "image/jpeg"]);
const ALLOWED_EXTENSIONS = [".png", ".jpg", ".jpeg"];

uploadZone.addEventListener("click", () => fileInput.click());
uploadZone.addEventListener("keydown", (e) => {
  if (e.key === "Enter" || e.key === " ") {
    e.preventDefault();
    fileInput.click();
  }
});

uploadZone.addEventListener("dragover", (e) => {
  e.preventDefault();
  uploadZone.classList.add("dragover");
});
uploadZone.addEventListener("dragleave", () => {
  uploadZone.classList.remove("dragover");
});
uploadZone.addEventListener("drop", (e) => {
  e.preventDefault();
  uploadZone.classList.remove("dragover");
  if (e.dataTransfer.files.length > 0) {
    handleFile(e.dataTransfer.files[0]);
  }
});

fileInput.addEventListener("change", () => {
  if (fileInput.files.length > 0) handleFile(fileInput.files[0]);
});

function handleFile(file) {
  if (!isSupportedImage(file)) {
    setLoading(false);
    resultsSection.hidden = true;
    querySection.hidden = true;
    tiles.innerHTML = "";
    setStatus("Please upload a PNG or JPG image.", "error");
    fileInput.value = "";
    return;
  }

  showPreview(file);
  resultsSection.hidden = true;
  tiles.innerHTML = "";
  setLoading(true);
  setStatus("");
  search(file);
}

function showPreview(file) {
  const reader = new FileReader();
  reader.onload = () => {
    queryPreview.src = reader.result;
    querySection.hidden = false;
  };
  reader.readAsDataURL(file);
}

async function search(file) {
  const formData = new FormData();
  formData.append("photo_file", file);

  let response;
  try {
    response = await fetch("/photos/search", {
      method: "POST",
      body: formData,
    });
  } catch {
    setLoading(false);
    setStatus("Connection failed \u2014 is the server running?", "error");
    return;
  }

  const body = await response.json().catch(() => ({}));
  if (!response.ok) {
    setLoading(false);
    const message = response.status === 422
      ? "No face was detected in that image. Try a clearer front-facing photo."
      : body.error || "Something went wrong.";
    setStatus(message, "error");
    return;
  }

  setLoading(false);
  setStatus("");
  render(body.matches || []);
  fileInput.value = "";
}

function setLoading(isLoading) {
  loadingSection.hidden = !isLoading;
  uploadZone.classList.toggle("is-loading", isLoading);
  fileInput.disabled = isLoading;
}

function setStatus(message, type = "") {
  messageSection.hidden = !message;
  messageCard.textContent = message;
  messageCard.className = "message-card";
  if (type) {
    messageCard.classList.add(`is-${type}`);
  }
}

function isSupportedImage(file) {
  const filename = file.name.toLowerCase();
  const hasAllowedExtension = ALLOWED_EXTENSIONS.some((ext) => filename.endsWith(ext));
  return hasAllowedExtension && (!file.type || ALLOWED_MIME_TYPES.has(file.type));
}

function render(matches) {
  tiles.innerHTML = "";
  if (matches.length === 0) {
    resultsSection.hidden = true;
    setStatus("No similar face was found in the indexed collection.", "info");
    return;
  }

  for (const match of matches) {
    const tile = document.createElement("div");
    tile.className = "tile";
    tile.innerHTML = `
      <img src="/images/${encodeURIComponent(match.filename)}" alt="${escapeHtml(match.name)}">
      <div class="name">${escapeHtml(match.name)}</div>
      <div class="score">${Math.round(match.score * 100)}%</div>
    `;
    tiles.appendChild(tile);
  }
  resultsSection.hidden = false;
}

function escapeHtml(s) {
  return String(s).replace(/[&<>"']/g, (c) => ({
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
    "'": "&#39;",
  }[c]));
}
