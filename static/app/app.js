const canvas = document.querySelector("#avatar-canvas");
const context = canvas.getContext("2d");
const imageInput = document.querySelector("#image-input");
const dropZone = document.querySelector("#drop-zone");
const canvasWrap = document.querySelector("#canvas-wrap");
const controls = document.querySelector("#editor-controls");
const fitMode = document.querySelector("#fit-mode");
const zoom = document.querySelector("#zoom");
const zoomValue = document.querySelector("#zoom-value");
const positionX = document.querySelector("#position-x");
const positionY = document.querySelector("#position-y");
const background = document.querySelector("#background");
const avatarName = document.querySelector("#avatar-name");
const statusMessage = document.querySelector("#status-message");
const avatarGrid = document.querySelector("#avatar-grid");
const emptyState = document.querySelector("#empty-state");
const saveButton = document.querySelector("#save-button");
const changeButton = document.querySelector("#change-button");
const resetButton = document.querySelector("#reset-button");

const editor = { image: null, rotation: 0 };

function setStatus(message, kind = "") {
  statusMessage.textContent = message;
  statusMessage.className = `status${kind ? ` is-${kind}` : ""}`;
}

function safeName(value) {
  return value
    .replace(/\.[^.]+$/, "")
    .replace(/[^A-Za-z0-9_-]+/g, "-")
    .replace(/^-+|-+$/g, "")
    .slice(0, 118) || "my-avatar";
}

function resetControls() {
  fitMode.value = "cover";
  zoom.value = "100";
  positionX.value = "0";
  positionY.value = "0";
  background.value = "#dbeafe";
  editor.rotation = 0;
  zoomValue.value = "100%";
  drawImage();
}

function drawImage() {
  if (!editor.image) return;
  const size = canvas.width;
  const quarterTurn = editor.rotation % 180 !== 0;
  const rotatedWidth = quarterTurn ? editor.image.naturalHeight : editor.image.naturalWidth;
  const rotatedHeight = quarterTurn ? editor.image.naturalWidth : editor.image.naturalHeight;
  const baseScale = fitMode.value === "cover"
    ? Math.max(size / rotatedWidth, size / rotatedHeight)
    : Math.min(size / rotatedWidth, size / rotatedHeight);
  const scale = baseScale * (Number(zoom.value) / 100);
  const offsetX = (Number(positionX.value) / 100) * size * 0.42;
  const offsetY = (Number(positionY.value) / 100) * size * 0.42;

  context.clearRect(0, 0, size, size);
  context.fillStyle = background.value;
  context.fillRect(0, 0, size, size);
  context.save();
  context.translate(size / 2 + offsetX, size / 2 + offsetY);
  context.rotate((editor.rotation * Math.PI) / 180);
  context.scale(scale, scale);
  context.drawImage(editor.image, -editor.image.naturalWidth / 2, -editor.image.naturalHeight / 2);
  context.restore();
}

function loadFile(file) {
  if (!file || !["image/jpeg", "image/png"].includes(file.type)) {
    setStatus("Choose a valid JPEG or PNG image.", "error");
    return;
  }

  const objectUrl = URL.createObjectURL(file);
  const image = new Image();
  image.onload = () => {
    if (editor.image?.objectUrl) URL.revokeObjectURL(editor.image.objectUrl);
    image.objectUrl = objectUrl;
    editor.image = image;
    avatarName.value = safeName(file.name);
    controls.disabled = false;
    dropZone.classList.add("is-hidden");
    canvasWrap.classList.remove("is-hidden");
    changeButton.classList.remove("is-hidden");
    resetButton.classList.remove("is-hidden");
    resetControls();
    setStatus("Portrait loaded. Adjust the frame, then save it.");
  };
  image.onerror = () => {
    URL.revokeObjectURL(objectUrl);
    setStatus("That image could not be opened.", "error");
  };
  image.src = objectUrl;
}

async function responseError(response) {
  try {
    const payload = await response.json();
    return payload.detail || "The request could not be completed.";
  } catch {
    return "The request could not be completed.";
  }
}

async function saveAvatar() {
  if (!editor.image) return;
  const name = `${safeName(avatarName.value)}.png`;
  avatarName.value = safeName(avatarName.value);
  setStatus("Saving avatar…");
  saveButton.disabled = true;

  canvas.toBlob(async (blob) => {
    try {
      const form = new FormData();
      form.append("picture", blob, name);
      const response = await fetch("/pictures/", { method: "POST", body: form });
      if (!response.ok) throw new Error(await responseError(response));
      setStatus(`${name} was saved.`, "success");
      await loadAvatars();
    } catch (error) {
      setStatus(error.message, "error");
    } finally {
      saveButton.disabled = false;
    }
  }, "image/png");
}

function formatBytes(bytes) {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 ** 2) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / 1024 ** 2).toFixed(1)} MB`;
}

function avatarCard(item) {
  const card = document.createElement("article");
  card.className = "avatar-card";
  const image = document.createElement("img");
  image.src = `/pictures/${encodeURIComponent(item.filename)}?v=${encodeURIComponent(item.updated_at)}`;
  image.alt = item.filename;
  image.loading = "lazy";

  const body = document.createElement("div");
  body.className = "card-body";
  const title = document.createElement("strong");
  title.textContent = item.filename;
  const detail = document.createElement("small");
  detail.textContent = `${formatBytes(item.size_bytes)} · ${new Date(item.updated_at).toLocaleDateString()}`;

  const actions = document.createElement("div");
  actions.className = "card-actions";
  const download = document.createElement("a");
  download.href = `/pictures/${encodeURIComponent(item.filename)}`;
  download.download = item.filename;
  download.textContent = "Download";
  const remove = document.createElement("button");
  remove.type = "button";
  remove.className = "delete-button";
  remove.textContent = "Delete";
  remove.addEventListener("click", () => deleteAvatar(item.filename));

  actions.append(download, remove);
  body.append(title, detail, actions);
  card.append(image, body);
  return card;
}

async function loadAvatars() {
  try {
    const response = await fetch("/pictures/");
    if (!response.ok) throw new Error(await responseError(response));
    const { items } = await response.json();
    avatarGrid.replaceChildren(...items.map(avatarCard));
    emptyState.classList.toggle("is-hidden", items.length > 0);
  } catch (error) {
    avatarGrid.replaceChildren();
    emptyState.classList.remove("is-hidden");
    emptyState.querySelector("p").textContent = `Could not load avatars: ${error.message}`;
  }
}

async function deleteAvatar(filename) {
  if (!window.confirm(`Delete ${filename}? This cannot be undone.`)) return;
  const response = await fetch(`/pictures/${encodeURIComponent(filename)}`, { method: "DELETE" });
  if (!response.ok) {
    setStatus(await responseError(response), "error");
    return;
  }
  setStatus(`${filename} was deleted.`, "success");
  await loadAvatars();
}

imageInput.addEventListener("change", () => loadFile(imageInput.files[0]));
dropZone.addEventListener("dragover", (event) => {
  event.preventDefault();
  dropZone.classList.add("is-dragging");
});
dropZone.addEventListener("dragleave", () => dropZone.classList.remove("is-dragging"));
dropZone.addEventListener("drop", (event) => {
  event.preventDefault();
  dropZone.classList.remove("is-dragging");
  loadFile(event.dataTransfer.files[0]);
});

[fitMode, zoom, positionX, positionY, background].forEach((control) => {
  control.addEventListener("input", () => {
    zoomValue.value = `${zoom.value}%`;
    drawImage();
  });
});

document.querySelector("#rotate-button").addEventListener("click", () => {
  editor.rotation = (editor.rotation + 90) % 360;
  drawImage();
});
resetButton.addEventListener("click", resetControls);
changeButton.addEventListener("click", () => {
  imageInput.value = "";
  imageInput.click();
});
saveButton.addEventListener("click", saveAvatar);
document.querySelector("#refresh-button").addEventListener("click", loadAvatars);
loadAvatars();
