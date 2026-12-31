"use strict";

const $ = (id) => document.getElementById(id);
const names = { slide_text: "原生文字", pdf_text: "PDF 原生文字", ocr: "图片 OCR", asr: "语音转写", visual: "视觉描述" };
const sections = { title: "标题", body: "正文", table: "表格", notes: "备注" };
const issueLabels = {
  asr_unavailable: "无可用语音转写，可能没有音轨或模型不可用",
  ocr_failed: "OCR 执行失败",
  ocr_no_text: "图片中未识别到文字",
  slide_no_text: "此页没有提取到内容",
  slide_images_skipped: "此页图片未解析",
  slide_image_unreadable: "无法读取此页的嵌入图片",
  pdf_text_failed: "无法读取这一页的文字层",
  pdf_render_failed: "无法渲染这一页",
  pdf_no_native_text: "没有文字层，请启用 OCR",
  pdf_no_text: "这一页没有可引用的文字或描述",
  slide_render_failed: "整页渲染失败，已尝试读取嵌入图片。请检查 LibreOffice",
  slide_page_render_failed: "此页渲染失败，已尝试读取嵌入图片",
  video_frames_unavailable: "无法继续提取视频帧",
  video_no_frames: "没有提取到可用视频帧",
  visual_auth_failed: "智谱 API 鉴权失败，请检查本地 API Key。",
  visual_rate_limited: "智谱 API 请求受限，请稍后重试或减少抽帧数。",
  visual_failed: "视觉描述服务失败",
  visual_no_description: "视觉服务没有返回描述",
};
const accepted = /\.(?:pptx?|pdf|mp4|png|jpe?g|webp|bmp|tiff?)$/i;
const batchSize = 75;
let selectedFile;
let busy = false;
let result;
let assetBase;
let previewUrl;
let activeMethod = "all";
let expanded = batchSize;
let selectedSegment;
let pendingSeek;

function element(tag, text, className) {
  const node = document.createElement(tag);
  if (text) node.textContent = text;
  if (className) node.className = className;
  return node;
}

function timestamp(seconds) {
  const minutes = Math.floor(seconds / 60);
  const rest = (seconds - minutes * 60).toFixed(2).padStart(5, "0");
  return `${String(minutes).padStart(2, "0")}:${rest}`;
}

function position(item) {
  if (item.page) return `第 ${item.page} 页`;
  if (item.at_s !== undefined) return timestamp(item.at_s);
  if (item.start_s !== undefined) {
    const start = timestamp(item.start_s);
    return item.end_s === item.start_s ? start : `${start}–${timestamp(item.end_s)}`;
  }
  return "";
}

function setStatus(text, isError = false) {
  $("status").textContent = text;
  $("status").classList.toggle("error", isError);
}

function setBusy(enabled) {
  busy = enabled;
  for (const id of ["file", "drop", "sample", "frames", "render", "semantic"]) $(id).disabled = busy;
  $("parse").disabled = busy || !selectedFile;
  $("parse").firstChild.textContent = busy ? "正在解析 " : "开始解析 ";
}

function showIssues(issues) {
  $("issues").hidden = !issues.length;
  $("issues").open = false;
  $("issue-count").textContent = `${issues.length} 项解析提示`;
  $("issue-list").replaceChildren(...issues.map((issue) => {
    const location = position(issue);
    const description = issueLabels[issue.code] || issue.code;
    return element("li", location ? `${location} · ${description}` : description);
  }));
}

function showImage(asset) {
  const image = $("preview-image");
  image.hidden = !asset;
  $("preview-caption").hidden = !asset;
  if (asset) {
    const scope = { page: result?.kind === "pdf" ? "PDF 整页预览" : "课件整页预览", embedded: "课件嵌入图片" }[asset.scope]
      || (asset.at_s === undefined ? "上传图片" : "视频抽样帧");
    const label = [position(asset), scope].filter(Boolean).join(" · ");
    if (asset.scope === "page") $("preview-page").value = String(asset.page);
    image.src = assetBase + asset.image_path;
    image.alt = label;
    $("preview-caption").textContent = label;
  } else {
    image.removeAttribute("src");
  }
  $("preview-empty").hidden = Boolean(asset) || !$("video").hidden;
}

function resetResults(title, description) {
  result = undefined;
  selectedSegment = undefined;
  activeMethod = "all";
  expanded = batchSize;
  $("results").hidden = true;
  $("download").hidden = true;
  $("source-meta").hidden = true;
  $("empty").hidden = false;
  $("empty-title").textContent = title;
  $("empty-text").textContent = description;
  $("segments").replaceChildren();
  showIssues([]);
  $("preview-page-control").hidden = true;
  showImage(null);
}

function pick(file) {
  if (busy || !file) return false;
  if (!accepted.test(file.name) || !file.size || file.size > 100 * 1024 * 1024) {
    setStatus("请选择受支持的非空文件，大小不能超过 100 MB。", true);
    return false;
  }
  selectedFile = file;
  const ppt = /\.pptx?$/i.test(file.name);
  const video = /\.mp4$/i.test(file.name);
  $("slides-option").hidden = !ppt;
  $("video-option").hidden = !video;
  $("file-name").textContent = file.name;
  $("file-hint").textContent = `${(file.size / 1024).toLocaleString("zh-CN", { maximumFractionDigits: 1 })} KB · 点击更换`;
  $("parse").disabled = false;
  const player = $("video");
  player.pause();
  player.removeAttribute("src");
  if (previewUrl) URL.revokeObjectURL(previewUrl);
  previewUrl = video ? URL.createObjectURL(file) : undefined;
  pendingSeek = undefined;
  player.hidden = !video;
  if (previewUrl) player.src = previewUrl;
  else player.load();
  setStatus("");
  resetResults("素材已就绪", "点击开始解析，提取这份素材的证据。");
  return true;
}

function pagePreview(page) {
  return result.images.find((image) => image.scope === "page" && image.page === page);
}

$("preview-page").addEventListener("change", (event) => {
  showImage(pagePreview(Number(event.target.value)));
});

function viewSource(segment, row) {
  selectedSegment = segment.segment_id;
  $("segments").querySelector(".selected")?.classList.remove("selected");
  row.classList.add("selected");
  const asset = result.images.find((image) => image.image_path === segment.image_path
    && (segment.page === undefined || segment.page === image.page)
    && (image.at_s === undefined || image.at_s === segment.start_s))
    || pagePreview(segment.page);
  showImage(asset);
  if (segment.start_s !== undefined && !$("video").hidden) {
    const player = $("video");
    if (player.readyState >= 1) player.currentTime = segment.start_s;
    else pendingSeek = segment.start_s;
  }
  const preview = $("preview-title");
  preview.parentElement.scrollIntoView({ block: "nearest" });
}

function renderSegments() {
  const matching = activeMethod === "all" ? result.segments
    : result.segments.filter((segment) => segment.method === activeMethod);
  const rows = matching.slice(0, expanded).map((segment) => {
    const row = element("article", "", "segment");
    row.classList.toggle("selected", selectedSegment === segment.segment_id);
    const meta = element("div", "", "segment-top");
    const method = element("span", names[segment.method] || segment.method, "method");
    method.classList.add(segment.method);
    meta.append(method);
    for (const label of [position(segment), sections[segment.section], segment.model,
      segment.review_status === "needs_review" ? "待复核" : "",
      segment.confidence === undefined ? "" : `模型分值 ${segment.confidence.toFixed(2)}`]) {
      if (label) meta.append(element("span", label));
    }
    const hasPagePreview = Boolean(pagePreview(segment.page));
    if (segment.image_path || hasPagePreview || segment.start_s !== undefined) {
      const label = hasPagePreview ? "查看整页" : segment.image_path ? "查看画面" : "跳到视频";
      const source = element("button", label, "source");
      source.type = "button";
      source.addEventListener("click", () => viewSource(segment, row));
      meta.append(source);
    }
    row.append(meta, element("p", segment.text));
    return row;
  });
  $("segments").replaceChildren(...rows);
  $("more").hidden = matching.length <= expanded;
}

function showResult(payload) {
  result = payload.result;
  assetBase = payload.asset_base;
  const sourceParts = [result.filename, `${result.segments.length} 条片段`];
  if (result.total_pages) sourceParts.push(`${result.total_pages} 页`);
  if (result.duration_s) sourceParts.push(timestamp(result.duration_s));
  $("source-meta").textContent = sourceParts.join(" · ");
  $("source-meta").hidden = false;
  $("empty").hidden = true;
  $("download").hidden = false;
  $("results").hidden = false;
  const counts = {};
  for (const segment of result.segments) counts[segment.method] = (counts[segment.method] || 0) + 1;
  const categories = [["all", "全部", result.segments.length],
    ...Object.entries(names).filter(([method]) => counts[method]).map(([method, name]) => [method, name, counts[method]])];
  $("filters").replaceChildren(...categories.map(([method, title, count]) => {
    const filter = element("button", `${title} ${count}`);
    filter.type = "button";
    filter.setAttribute("aria-pressed", String(method === activeMethod));
    filter.addEventListener("click", () => {
      activeMethod = method;
      expanded = batchSize;
      for (const button of $("filters").children) button.setAttribute("aria-pressed", String(button === filter));
      renderSegments();
    });
    return filter;
  }));
  showIssues(result.issues || []);
  const pages = result.images.filter((image) => image.scope === "page");
  $("preview-page").replaceChildren(...pages.map(({ page }) => {
    const option = element("option", `第 ${page} 页`);
    option.value = String(page);
    return option;
  }));
  $("preview-page-control").hidden = !pages.length;
  showImage(pages[0] || result.images[0]);
  renderSegments();
}

async function parseSelected() {
  if (!selectedFile || busy || (!$("video-option").hidden && !$("frames").reportValidity())) return;
  const useSemantic = !$("semantic-option").hidden && $("semantic").checked;
  resetResults("正在解析素材", useSemantic
    ? ($("semantic-option").dataset.cloud ? "正在向智谱请求画面描述。" : "首次加载视觉模型可能需要一分钟以上。")
    : "课件和长视频可能需要一些时间。");
  setBusy(true);
  setStatus("正在本机提取证据…");
  const query = new URLSearchParams({
    filename: selectedFile.name,
    frames: $("video-option").hidden ? "6" : $("frames").value,
    render: $("render").checked ? "1" : "0",
    semantic: useSemantic ? "1" : "0",
  });
  try {
    const response = await fetch(`/parse?${query}`, {
      method: "POST",
      body: selectedFile,
      headers: { "Content-Type": "application/octet-stream" },
    });
    const payload = await response.json();
    if (!response.ok) {
      resetResults("解析未完成", "可以检查素材，或换一个文件重试。");
      showIssues(payload.issues || []);
      setStatus(payload.error || "解析失败。", true);
      return;
    }
    showResult(payload);
    setStatus("");
  } catch {
    resetResults("解析未完成", "请重试，或确认本地服务仍在运行。");
    setStatus("连接解析服务失败。", true);
  } finally {
    setBusy(false);
  }
}

fetch("/capabilities").then(async (response) => {
  if (!response.ok) return;
  const { visual, cloud, slide_preview } = await response.json();
  $("render").checked = Boolean(slide_preview);
  $("semantic-option").hidden = !visual;
  if (cloud) {
    $("semantic-provider").textContent = "智谱云端 · 发送图片";
    $("semantic").checked = false;
    $("semantic-option").dataset.cloud = "true";
  }
}).catch(() => {});

$("drop").addEventListener("click", () => $("file").click());
$("file").addEventListener("change", (event) => {
  pick(event.target.files[0]);
  event.target.value = "";
});
for (const type of ["dragover", "dragleave", "drop"]) {
  $("drop").addEventListener(type, (event) => {
    event.preventDefault();
    $("drop").classList.toggle("dragging", type === "dragover" && !busy);
    if (type === "drop") pick(event.dataTransfer.files[0]);
  });
}
$("video").addEventListener("loadedmetadata", () => {
  if (pendingSeek !== undefined) {
    $("video").currentTime = pendingSeek;
    pendingSeek = undefined;
  }
});
$("parse").addEventListener("click", parseSelected);
$("sample").addEventListener("click", async () => {
  if (busy) return;
  setBusy(true);
  setStatus("正在准备示例…");
  let file;
  try {
    const response = await fetch("/sample");
    if (!response.ok) throw new Error((await response.json()).error);
    file = new File([await response.blob()], "示例课件.pptx");
  } catch (error) {
    setStatus(error.message || "无法准备示例。", true);
  } finally {
    setBusy(false);
  }
  if (file && pick(file)) {
    await parseSelected();
  }
});
$("more").addEventListener("click", () => {
  expanded += batchSize;
  renderSegments();
});
$("download").addEventListener("click", () => {
  const blob = new Blob([JSON.stringify(result, null, 2)], { type: "application/json" });
  const url = URL.createObjectURL(blob);
  const link = element("a");
  link.href = url;
  link.download = result.filename.replace(/\.[^.]+$/, "") + ".json";
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
});
