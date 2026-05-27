const video = document.getElementById("video");
const overlay = document.getElementById("overlay");
const ctx = overlay.getContext("2d");
const statusEl = document.getElementById("status");
const timelineView = document.getElementById("timelineView");

const videoSelect = document.getElementById("videoSelect");
const loadProjectBtn = document.getElementById("loadProjectBtn");
const targetIdInput = document.getElementById("targetIdInput");
const assignTargetBtn = document.getElementById("assignTargetBtn");
const saveTimelineBtn = document.getElementById("saveTimelineBtn");
const downloadTimelineBtn = document.getElementById("downloadTimelineBtn");
const outputNameInput = document.getElementById("outputNameInput");
const renderBtn = document.getElementById("renderBtn");
const scrubber = document.getElementById("scrubber");

const timeline = {};
let fps = 30;
let loadedVideoName = "";
let unsavedChanges = false;
let latestFrameDetections = [];
let lastFetchedFrame = -1;
let sourceWidth = 0;
let sourceHeight = 0;
let frameRenderHandle = null;
let trackingByFrame = {};

function getCurrentFrame() {
  return Math.max(0, Math.floor(video.currentTime * fps));
}

function getActiveTimelineValue(frame) {
  let value = null;
  const frames = Object.keys(timeline).map(Number).sort((a, b) => a - b);
  for (const keyframe of frames) {
    if (keyframe <= frame) {
      value = timeline[String(keyframe)];
    } else {
      break;
    }
  }
  return value;
}

function renderTimeline() {
  const sorted = Object.fromEntries(
    Object.entries(timeline).sort((a, b) => Number(a[0]) - Number(b[0]))
  );
  timelineView.textContent = JSON.stringify(sorted, null, 2);
}

function setDirty(isDirty) {
  unsavedChanges = isDirty;
}

function updateStatus(message) {
  const dirty = unsavedChanges ? " | Unsaved edits" : "";
  statusEl.textContent = `${message}${dirty}`;
}

function syncCanvasSize() {
  // Draw in source pixel-space for alignment, then scale via CSS.
  if (sourceWidth > 0 && sourceHeight > 0) {
    overlay.width = sourceWidth;
    overlay.height = sourceHeight;
  } else if (video.videoWidth > 0 && video.videoHeight > 0) {
    overlay.width = video.videoWidth;
    overlay.height = video.videoHeight;
  } else {
    overlay.width = video.clientWidth;
    overlay.height = video.clientHeight;
  }
}

function drawDetections(value) {
  const targetId = Number.isInteger(value) ? value : null;

  for (const person of latestFrameDetections) {
    const [x1, y1, x2, y2] = person.box || [];
    if ([x1, y1, x2, y2].some((v) => typeof v !== "number")) {
      continue;
    }
    const px = x1;
    const py = y1;
    const pw = x2 - x1;
    const ph = y2 - y1;

    const isTarget = targetId !== null && person.id === targetId;
    ctx.strokeStyle = isTarget ? "#ff4d4d" : "#61d96f";
    ctx.lineWidth = isTarget ? 3 : 1.5;
    ctx.strokeRect(px, py, pw, ph);
    ctx.fillStyle = isTarget ? "#ff4d4d" : "#61d96f";
    ctx.font = "12px sans-serif";
    ctx.fillText(`${isTarget ? "TARGET" : "ID"} ${person.id}`, px + 4, py - 6);
  }

  if (Array.isArray(value)) {
    const [videoX, videoY] = value;
    const x = videoX;
    const y = videoY;
    ctx.fillStyle = "rgba(0, 150, 255, 0.9)";
    ctx.beginPath();
    ctx.arc(x, y, 9, 0, Math.PI * 2);
    ctx.fill();
    ctx.fillStyle = "#fff";
    ctx.fillText("MANUAL", x + 10, y - 10);
  }
}

function loadFrameDetections(frame) {
  if (!loadedVideoName) {
    latestFrameDetections = [];
    return;
  }
  if (frame === lastFetchedFrame) {
    return;
  }
  lastFetchedFrame = frame;
  latestFrameDetections = trackingByFrame[`frame_${frame}`] || [];
}

function drawOverlay() {
  if (!video.videoWidth || !video.videoHeight) {
    return;
  }

  syncCanvasSize();
  ctx.clearRect(0, 0, overlay.width, overlay.height);

  const frame = getCurrentFrame();
  const value = getActiveTimelineValue(frame);
  const mode = Array.isArray(value) ? "manual anchor" : "target id";

  updateStatus(`Frame ${frame} | Active ${mode}: ${JSON.stringify(value)}`);

  drawDetections(value);
}

function loadTimelineObject(obj) {
  Object.keys(timeline).forEach((key) => delete timeline[key]);
  for (const [k, v] of Object.entries(obj)) {
    timeline[String(k)] = v;
  }
  renderTimeline();
  setDirty(false);
  drawOverlay();
}

async function loadVideoList() {
  const response = await fetch("/api/videos");
  if (!response.ok) {
    updateStatus("Failed to load video list.");
    return;
  }
  const payload = await response.json();
  videoSelect.innerHTML = "";
  for (const name of payload.videos || []) {
    const option = document.createElement("option");
    option.value = name;
    option.textContent = name;
    videoSelect.appendChild(option);
  }
  if (!videoSelect.value) {
    updateStatus("No videos found in media/input.");
  }
}

async function loadProject() {
  const selected = videoSelect.value;
  if (!selected) {
    alert("Choose a video first.");
    return;
  }
  loadedVideoName = selected;
  video.src = `/media/input/${encodeURIComponent(selected)}`;
  video.load();
  video.currentTime = 0;

  const response = await fetch(`/api/project/${encodeURIComponent(selected)}`);
  if (!response.ok) {
    const err = await response.json();
    updateStatus(err.detail || "Failed to load project.");
    return;
  }
  const payload = await response.json();
  sourceWidth = Number(payload.source_width) || 0;
  sourceHeight = Number(payload.source_height) || 0;
  if (Number(payload.source_fps) > 0) {
    fps = Number(payload.source_fps);
  }
  loadTimelineObject(payload.timeline || {});
  trackingByFrame = {};
  latestFrameDetections = [];
  lastFetchedFrame = -1;

  const trackingResponse = await fetch(`/api/tracking/${encodeURIComponent(selected)}`);
  if (!trackingResponse.ok) {
    updateStatus("Loaded project, but failed to load tracking cache.");
    return;
  }
  const trackingPayload = await trackingResponse.json();
  trackingByFrame = trackingPayload.tracking || {};
  loadFrameDetections(0);
  drawOverlay();
  updateStatus(`Loaded ${selected}. Tracking frames cached: ${payload.tracking_frame_count}`);
}

assignTargetBtn.addEventListener("click", () => {
  if (!loadedVideoName) {
    alert("Load a project first.");
    return;
  }
  const frame = getCurrentFrame();
  const targetId = Number.parseInt(targetIdInput.value, 10);
  if (Number.isNaN(targetId)) {
    alert("Enter a valid target ID first.");
    return;
  }
  timeline[String(frame)] = targetId;
  setDirty(true);
  renderTimeline();
  drawOverlay();
});

overlay.addEventListener("click", (event) => {
  if (!loadedVideoName) {
    return;
  }
  if (!video.videoWidth || !video.videoHeight) {
    return;
  }
  const rect = overlay.getBoundingClientRect();
  const x = event.clientX - rect.left;
  const y = event.clientY - rect.top;

  const videoX = Math.round((x / overlay.clientWidth) * overlay.width);
  const videoY = Math.round((y / overlay.clientHeight) * overlay.height);

  timeline[String(getCurrentFrame())] = [videoX, videoY];
  setDirty(true);
  renderTimeline();
  drawOverlay();
});

saveTimelineBtn.addEventListener("click", async () => {
  if (!loadedVideoName) {
    alert("Load a project first.");
    return;
  }
  const response = await fetch("/api/timeline", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ video_name: loadedVideoName, timeline }),
  });
  if (!response.ok) {
    updateStatus("Failed to save timeline.");
    return;
  }
  const payload = await response.json();
  loadTimelineObject(payload.timeline || timeline);
  updateStatus("Timeline saved to backend.");
});

downloadTimelineBtn.addEventListener("click", () => {
  const blob = new Blob([JSON.stringify(timeline, null, 2)], { type: "application/json" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = "timeline.json";
  a.click();
  URL.revokeObjectURL(url);
});

renderBtn.addEventListener("click", async () => {
  if (!loadedVideoName) {
    alert("Load a project first.");
    return;
  }
  updateStatus("Rendering started. This may take a while...");
  const response = await fetch("/api/render", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      video_name: loadedVideoName,
      output_name: outputNameInput.value || "final_reel.mp4",
    }),
  });
  if (!response.ok) {
    updateStatus("Render failed.");
    return;
  }
  const payload = await response.json();
  updateStatus(`Render complete: ${payload.output_path}`);
});

video.addEventListener("loadedmetadata", () => {
  if (fps <= 0) {
    fps = 30;
  }
  scrubber.max = String(Math.max(0, Math.floor(video.duration * fps)));
  scrubber.value = "0";
  drawOverlay();
});

function tickFrameRender() {
  const frame = getCurrentFrame();
  scrubber.value = String(frame);
  loadFrameDetections(frame);
  drawOverlay();

  if (typeof video.requestVideoFrameCallback === "function") {
    frameRenderHandle = video.requestVideoFrameCallback(() => {
      tickFrameRender();
    });
  } else {
    frameRenderHandle = window.requestAnimationFrame(() => {
      tickFrameRender();
    });
  }
}

function ensureFrameRenderLoop() {
  if (frameRenderHandle !== null) {
    return;
  }
  tickFrameRender();
}

function stopFrameRenderLoop() {
  if (frameRenderHandle === null) {
    return;
  }
  if (typeof video.cancelVideoFrameCallback === "function" && typeof frameRenderHandle === "number") {
    video.cancelVideoFrameCallback(frameRenderHandle);
  } else {
    window.cancelAnimationFrame(frameRenderHandle);
  }
  frameRenderHandle = null;
}

video.addEventListener("play", () => {
  ensureFrameRenderLoop();
  updateStatus("Playing");
});

video.addEventListener("pause", () => {
  stopFrameRenderLoop();
  drawOverlay();
});

scrubber.addEventListener("input", () => {
  const frame = Number(scrubber.value);
  video.pause();
  video.currentTime = frame / fps;
  loadFrameDetections(frame);
  drawOverlay();
});

document.addEventListener("keydown", async (event) => {
  if (event.target.tagName === "INPUT" || event.target.tagName === "TEXTAREA") {
    return;
  }
  if (!loadedVideoName) {
    return;
  }
  if (event.code === "Space") {
    event.preventDefault();
    if (video.paused) {
      await video.play();
    } else {
      video.pause();
    }
    return;
  }
  if (event.code === "ArrowLeft" || event.code === "ArrowRight") {
    event.preventDefault();
    video.pause();
    const delta = event.code === "ArrowLeft" ? -1 : 1;
    const nextFrame = Math.max(0, getCurrentFrame() + delta);
    video.currentTime = nextFrame / fps;
    loadFrameDetections(nextFrame);
    drawOverlay();
  }
});

window.addEventListener("resize", drawOverlay);

renderTimeline();
loadProjectBtn.addEventListener("click", loadProject);
loadVideoList();
