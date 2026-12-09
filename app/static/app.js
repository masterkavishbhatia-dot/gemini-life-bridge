(() => {
  const els = {
    modePill: document.getElementById("mode-pill"),
    themeToggle: document.getElementById("theme-toggle"),
    presetSelect: document.getElementById("preset-select"),
    loadPresetBtn: document.getElementById("load-preset-btn"),
    presetDesc: document.getElementById("preset-desc"),
    form: document.getElementById("triage-form"),
    rawText: document.getElementById("raw-text"),
    charCount: document.getElementById("char-count"),
    imageDropzone: document.getElementById("image-dropzone"),
    imageInput: document.getElementById("image-input"),
    imagePreviewWrap: document.getElementById("image-preview-wrap"),
    imagePreview: document.getElementById("image-preview"),
    clearImageBtn: document.getElementById("clear-image-btn"),
    recordBtn: document.getElementById("record-btn"),
    recordTimer: document.getElementById("record-timer"),
    audioInput: document.getElementById("audio-input"),
    audioPreviewWrap: document.getElementById("audio-preview-wrap"),
    audioPreview: document.getElementById("audio-preview"),
    clearAudioBtn: document.getElementById("clear-audio-btn"),
    latInput: document.getElementById("lat-input"),
    lonInput: document.getElementById("lon-input"),
    geoBtn: document.getElementById("geo-btn"),
    formError: document.getElementById("form-error"),
    analyzeBtn: document.getElementById("analyze-btn"),
    resetBtn: document.getElementById("reset-btn"),
    speakBtn: document.getElementById("speak-btn"),
    emptyState: document.getElementById("empty-state"),
    loadingState: document.getElementById("loading-state"),
    resultsContainer: document.getElementById("results-container"),
    verificationCard: document.getElementById("verification-card"),
    gateBadge: document.getElementById("gate-badge"),
    readinessScore: document.getElementById("readiness-score"),
    auditorSummary: document.getElementById("auditor-summary"),
    privacyStrip: document.getElementById("privacy-strip"),
    checksPassedList: document.getElementById("checks-passed-list"),
    issuesList: document.getElementById("issues-list"),
    questionsBox: document.getElementById("questions-box"),
    questionsList: document.getElementById("questions-list"),
    humanSignoffBox: document.getElementById("human-signoff-box"),
    reviewerName: document.getElementById("reviewer-name"),
    confirmSignoffBtn: document.getElementById("confirm-signoff-btn"),
    signoffReceipt: document.getElementById("signoff-receipt"),
    langBadge: document.getElementById("lang-badge"),
    plainSummary: document.getElementById("plain-summary"),
    translationWrap: document.getElementById("translation-wrap"),
    translatedSummary: document.getElementById("translated-summary"),
    weatherContext: document.getElementById("weather-context"),
    severityBadge: document.getElementById("severity-badge"),
    severityRationale: document.getElementById("severity-rationale"),
    triageFieldsGrid: document.getElementById("triage-fields-grid"),
    hazardsTags: document.getElementById("hazards-tags"),
    vulnerableTags: document.getElementById("vulnerable-tags"),
    agenciesTags: document.getElementById("agencies-tags"),
    citizenChecklist: document.getElementById("citizen-checklist"),
    responderChecklist: document.getElementById("responder-checklist"),
    gateLockLabel: document.getElementById("gate-lock-label"),
    alertHeadline: document.getElementById("alert-headline"),
    smsLen: document.getElementById("sms-len"),
    alertSms: document.getElementById("alert-sms"),
    alertFull: document.getElementById("alert-full"),
    alertTarget: document.getElementById("alert-target"),
    alertChannel: document.getElementById("alert-channel"),
    copySmsBtn: document.getElementById("copy-sms-btn"),
    copyBriefBtn: document.getElementById("copy-brief-btn"),
    downloadJsonBtn: document.getElementById("download-json-btn"),
    actionFeedback: document.getElementById("action-feedback"),
  };

  let presets = [];
  let recordedBlob = null;
  let mediaRecorder = null;
  let recordInterval = null;
  let recordSeconds = 0;
  let latestResult = null;
  let humanApproved = false;

  // Theme toggle
  els.themeToggle.addEventListener("click", () => {
    const current = document.documentElement.getAttribute("data-theme") || "dark";
    const next = current === "dark" ? "light" : "dark";
    document.documentElement.setAttribute("data-theme", next);
    els.themeToggle.textContent = next === "dark" ? "High-Contrast Light" : "Dark Command Mode";
    els.themeToggle.setAttribute("aria-pressed", String(next === "light"));
  });

  // Load health + presets
  async function init() {
    try {
      const hResp = await fetch("/healthz");
      const hData = await hResp.json();
      if (hData.gemini_configured) {
        els.modePill.textContent = `Gemini Live (${hData.model})`;
        els.modePill.className = "status-pill pill-live";
      } else if (hData.mode === "unconfigured") {
        els.modePill.textContent = "Gemini API key required";
        els.modePill.className = "status-pill pill-demo";
      } else {
        els.modePill.textContent = "Demo Fallback Mode (Set GEMINI_API_KEY for Live AI)";
        els.modePill.className = "status-pill pill-demo";
      }
    } catch {
      els.modePill.textContent = "Server Offline";
    }

    try {
      const pResp = await fetch("/api/presets");
      const pData = await pResp.json();
      presets = pData.presets || [];
      for (const preset of presets) {
        const opt = document.createElement("option");
        opt.value = preset.id;
        opt.textContent = preset.title;
        els.presetSelect.appendChild(opt);
      }
    } catch {
      // ignore
    }
  }

  els.presetSelect.addEventListener("change", () => {
    const found = presets.find((p) => p.id === els.presetSelect.value);
    els.presetDesc.textContent = found ? found.description : "";
  });

  els.loadPresetBtn.addEventListener("click", () => {
    const found = presets.find((p) => p.id === els.presetSelect.value);
    if (!found) return;
    els.rawText.value = found.text;
    els.latInput.value = found.latitude ?? "";
    els.lonInput.value = found.longitude ?? "";
    updateCharCount();
  });

  function updateCharCount() {
    els.charCount.textContent = `${els.rawText.value.length} / 12000`;
  }
  els.rawText.addEventListener("input", updateCharCount);

  // Image preview & drag/drop
  function showImagePreview(file) {
    if (!file) return;
    const url = URL.createObjectURL(file);
    els.imagePreview.src = url;
    els.imagePreviewWrap.classList.remove("hidden");
  }

  els.imageInput.addEventListener("change", () => {
    if (els.imageInput.files && els.imageInput.files[0]) {
      showImagePreview(els.imageInput.files[0]);
    }
  });

  els.clearImageBtn.addEventListener("click", () => {
    els.imageInput.value = "";
    els.imagePreview.src = "";
    els.imagePreviewWrap.classList.add("hidden");
  });

  // Voice recording
  function formatTime(sec) {
    const m = String(Math.floor(sec / 60)).padStart(2, "0");
    const s = String(sec % 60).padStart(2, "0");
    return `${m}:${s}`;
  }

  els.recordBtn.addEventListener("click", async () => {
    if (mediaRecorder && mediaRecorder.state === "recording") {
      mediaRecorder.stop();
      return;
    }
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      showError("Microphone recording is unavailable in this browser; upload an audio file instead.");
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const chunks = [];
      recordedBlob = null;
      mediaRecorder = new MediaRecorder(stream);
      mediaRecorder.ondataavailable = (e) => {
        if (e.data.size > 0) chunks.push(e.data);
      };
      mediaRecorder.onstop = () => {
        clearInterval(recordInterval);
        stream.getTracks().forEach((t) => t.stop());
        recordedBlob = new Blob(chunks, { type: mediaRecorder.mimeType || "audio/webm" });
        els.audioPreview.src = URL.createObjectURL(recordedBlob);
        els.audioPreviewWrap.classList.remove("hidden");
        els.recordBtn.textContent = "Start Mic Recording";
      };
      recordSeconds = 0;
      els.recordTimer.textContent = "00:00";
      recordInterval = setInterval(() => {
        recordSeconds += 1;
        els.recordTimer.textContent = formatTime(recordSeconds);
      }, 1000);
      mediaRecorder.start();
      els.recordBtn.textContent = "Stop Recording";
    } catch {
      showError("Microphone permission denied. You can still upload an audio memo file.");
    }
  });

  els.audioInput.addEventListener("change", () => {
    if (els.audioInput.files && els.audioInput.files[0]) {
      recordedBlob = null;
      els.audioPreview.src = URL.createObjectURL(els.audioInput.files[0]);
      els.audioPreviewWrap.classList.remove("hidden");
    }
  });

  els.clearAudioBtn.addEventListener("click", () => {
    recordedBlob = null;
    els.audioInput.value = "";
    els.audioPreview.src = "";
    els.audioPreviewWrap.classList.add("hidden");
    els.recordTimer.textContent = "00:00";
  });

  // GPS lookup
  els.geoBtn.addEventListener("click", () => {
    if (!navigator.geolocation) {
      showError("Geolocation is not supported by this browser.");
      return;
    }
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        els.latInput.value = pos.coords.latitude.toFixed(5);
        els.lonInput.value = pos.coords.longitude.toFixed(5);
      },
      () => showError("Could not obtain GPS coordinates.")
    );
  });

  function showError(msg) {
    els.formError.textContent = msg;
    els.formError.classList.remove("hidden");
  }

  function clearError() {
    els.formError.textContent = "";
    els.formError.classList.add("hidden");
  }

  els.resetBtn.addEventListener("click", () => {
    els.form.reset();
    els.clearImageBtn.click();
    els.clearAudioBtn.click();
    updateCharCount();
    clearError();
    latestResult = null;
    humanApproved = false;
    els.resultsContainer.classList.add("hidden");
    els.emptyState.classList.remove("hidden");
    els.speakBtn.disabled = true;
  });

  // Submit form
  els.form.addEventListener("submit", async (e) => {
    e.preventDefault();
    clearError();

    const text = els.rawText.value.trim();
    const imgFile = els.imageInput.files && els.imageInput.files[0];
    const audioFile = els.audioInput.files && els.audioInput.files[0];

    if (!text && !imgFile && !audioFile && !recordedBlob) {
      showError("Please enter messy text, upload a hazard photo, or record/upload a voice memo.");
      return;
    }

    const fd = new FormData();
    fd.append("raw_text", text);
    if (els.latInput.value) fd.append("latitude", els.latInput.value);
    if (els.lonInput.value) fd.append("longitude", els.lonInput.value);
    if (imgFile) fd.append("image", imgFile);
    if (audioFile) {
      fd.append("audio", audioFile);
    } else if (recordedBlob) {
      fd.append("audio", recordedBlob, "voice-memo.webm");
    }

    els.emptyState.classList.add("hidden");
    els.resultsContainer.classList.add("hidden");
    els.loadingState.classList.remove("hidden");
    els.analyzeBtn.disabled = true;

    try {
      const resp = await fetch("/api/triage", { method: "POST", body: fd });
      const data = await resp.json();
      if (!resp.ok) {
        throw new Error(data.error || "Triage request failed.");
      }
      latestResult = data;
      humanApproved = false;
      renderResult(data);
    } catch (err) {
      els.emptyState.classList.remove("hidden");
      showError(err.message || "Unexpected error analyzing input.");
    } finally {
      els.loadingState.classList.add("hidden");
      els.analyzeBtn.disabled = false;
    }
  });

  function clearChildren(node) {
    while (node.firstChild) node.removeChild(node.firstChild);
  }

  function renderTags(container, items) {
    clearChildren(container);
    const list = items && items.length ? items : ["None specified"];
    for (const item of list) {
      const span = document.createElement("span");
      span.className = "badge";
      span.textContent = item;
      container.appendChild(span);
    }
  }

  function renderVerifiedField(label, field) {
    const box = document.createElement("div");
    box.className = "triage-field";

    const title = document.createElement("div");
    title.className = "triage-field-title";
    title.textContent = `${label} • ${field.status.toUpperCase()} (${Math.round(field.confidence * 100)}%)`;

    const val = document.createElement("div");
    val.className = "triage-field-val";
    val.textContent = field.value;

    const ev = document.createElement("div");
    ev.className = "triage-field-ev";
    ev.textContent = `Evidence: ${field.evidence}`;

    box.appendChild(title);
    box.appendChild(val);
    box.appendChild(ev);
    return box;
  }

  function renderChecklist(container, items) {
    clearChildren(container);
    for (const item of items) {
      const li = document.createElement("li");
      const label = document.createElement("label");
      const cb = document.createElement("input");
      cb.type = "checkbox";

      const txt = document.createElement("span");
      const strong = document.createElement("strong");
      strong.textContent = `[${item.priority.toUpperCase()}] `;
      txt.appendChild(strong);
      txt.appendChild(document.createTextNode(item.action));

      label.appendChild(cb);
      label.appendChild(txt);
      li.appendChild(label);
      container.appendChild(li);
    }
  }

  function updateActionGateButtons(unlocked) {
    els.copySmsBtn.disabled = !unlocked;
    els.copyBriefBtn.disabled = !unlocked;
    els.downloadJsonBtn.disabled = !unlocked;
    els.gateLockLabel.textContent = unlocked
      ? "Unlocked & Verified"
      : "Locked until verified or signed off";
  }

  function renderResult(data) {
    const v = data.verification;
    const ext = data.extraction;
    const form = ext.triage_form;

    els.verificationCard.className = `gate-box gate-${v.overall_status}`;
    els.gateBadge.className = `gate-badge ${v.overall_status}`;
    els.gateBadge.textContent = v.overall_status.replace("_", " ").toUpperCase();
    els.readinessScore.textContent = `${v.readiness_score}%`;
    els.auditorSummary.textContent = v.auditor_summary;

    // Privacy pills
    clearChildren(els.privacyStrip);
    const modeTag = document.createElement("span");
    modeTag.className = "badge";
    modeTag.textContent = `Audit ID: ${data.audit_id} (${data.mode})`;
    els.privacyStrip.appendChild(modeTag);

    const exifTag = document.createElement("span");
    exifTag.className = "badge";
    exifTag.textContent = data.privacy.exif_stripped ? "Photo EXIF Stripped" : "No Photo EXIF";
    els.privacyStrip.appendChild(exifTag);

    const piiTag = document.createElement("span");
    piiTag.className = "badge";
    piiTag.textContent =
      data.privacy.pii_types_detected.length > 0
        ? `PII Masked: ${data.privacy.pii_types_detected.join(", ")}`
        : "No Raw PII Found";
    els.privacyStrip.appendChild(piiTag);

    clearChildren(els.checksPassedList);
    for (const chk of v.checks_passed) {
      const li = document.createElement("li");
      li.textContent = chk;
      els.checksPassedList.appendChild(li);
    }

    clearChildren(els.issuesList);
    if (v.issues.length === 0) {
      const li = document.createElement("li");
      li.textContent = "Zero blocking issues detected.";
      els.issuesList.appendChild(li);
    } else {
      for (const issue of v.issues) {
        const li = document.createElement("li");
        li.className = `issue-${issue.severity}`;
        li.textContent = `[${issue.severity.toUpperCase()}] ${issue.message}`;
        els.issuesList.appendChild(li);
      }
    }

    if (v.clarifying_questions && v.clarifying_questions.length > 0) {
      clearChildren(els.questionsList);
      for (const q of v.clarifying_questions) {
        const li = document.createElement("li");
        li.textContent = q;
        els.questionsList.appendChild(li);
      }
      els.questionsBox.classList.remove("hidden");
    } else {
      els.questionsBox.classList.add("hidden");
    }

    els.signoffReceipt.classList.add("hidden");
    if (!v.action_gate_unlocked) {
      els.humanSignoffBox.classList.remove("hidden");
    } else {
      els.humanSignoffBox.classList.add("hidden");
    }
    updateActionGateButtons(v.action_gate_unlocked);

    // Summary & Weather
    els.langBadge.textContent = `Language: ${ext.detected_language}`;
    els.plainSummary.textContent = ext.plain_summary;
    if (ext.translated_english_summary) {
      els.translatedSummary.textContent = ext.translated_english_summary;
      els.translationWrap.classList.remove("hidden");
    } else {
      els.translationWrap.classList.add("hidden");
    }
    els.weatherContext.textContent = data.live_weather
      ? data.live_weather.weather_summary
      : "No GPS coordinates attached; live weather lookup skipped.";

    // Triage Form
    els.severityBadge.className = `severity-pill severity-${form.severity}`;
    els.severityBadge.textContent = form.severity;
    els.severityRationale.textContent = form.severity_rationale;

    clearChildren(els.triageFieldsGrid);
    els.triageFieldsGrid.appendChild(renderVerifiedField("Incident Type", form.incident_type));
    els.triageFieldsGrid.appendChild(renderVerifiedField("Location", form.location));
    els.triageFieldsGrid.appendChild(renderVerifiedField("People Affected", form.people_affected));

    renderTags(els.hazardsTags, form.immediate_hazards);
    renderTags(els.vulnerableTags, form.vulnerable_groups);
    renderTags(els.agenciesTags, form.recommended_agencies);

    renderChecklist(els.citizenChecklist, ext.citizen_safety_checklist);
    renderChecklist(els.responderChecklist, ext.responder_checklist);

    // Alert Draft
    els.alertHeadline.textContent = ext.alert_draft.headline;
    els.alertSms.textContent = ext.alert_draft.broadcast_sms;
    els.smsLen.textContent = `${ext.alert_draft.broadcast_sms.length} / 160`;
    els.alertFull.textContent = ext.alert_draft.full_alert_message;
    els.alertTarget.textContent = ext.alert_draft.target_area;
    els.alertChannel.textContent = ext.alert_draft.escalation_channel;
    els.actionFeedback.textContent = "";

    els.speakBtn.disabled = false;
    els.resultsContainer.classList.remove("hidden");
  }

  // Human sign-off confirmation
  els.confirmSignoffBtn.addEventListener("click", async () => {
    if (!latestResult) return;
    const name = els.reviewerName.value.trim();
    if (!name) {
      showError("Enter your dispatcher name or callsign to sign off on the verification gate.");
      els.reviewerName.focus();
      return;
    }
    clearError();
    try {
      const resp = await fetch("/api/confirm-action", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          audit_id: latestResult.audit_id,
          audit_signature: latestResult.audit_signature || "",
          reviewer_name: name,
          confirmed_checks: latestResult.verification.issues.map((i) => i.code),
        }),
      });
      const receipt = await resp.json();
      if (!resp.ok) throw new Error(receipt.error || "Sign-off failed.");
      humanApproved = true;
      updateActionGateButtons(true);
      els.humanSignoffBox.classList.add("hidden");
      els.signoffReceipt.textContent = `Human Sign-Off Recorded: Approved by ${receipt.approved_by} (Token: ${receipt.dispatch_token})`;
      els.signoffReceipt.classList.remove("hidden");
    } catch (err) {
      showError(err.message);
    }
  });

  // Accessibility: Read Aloud
  els.speakBtn.addEventListener("click", () => {
    if (!latestResult || !window.speechSynthesis) return;
    window.speechSynthesis.cancel();
    const ext = latestResult.extraction;
    const safety = ext.citizen_safety_checklist.map((c) => c.action).join(". ");
    const utterance = new SpeechSynthesisUtterance(
      `${ext.alert_draft.headline}. ${ext.plain_summary} Citizen safety steps: ${safety}`
    );
    window.speechSynthesis.speak(utterance);
  });

  // Gated Action Buttons
  els.copySmsBtn.addEventListener("click", async () => {
    if (!latestResult) return;
    await navigator.clipboard.writeText(latestResult.extraction.alert_draft.broadcast_sms);
    els.actionFeedback.textContent = "SMS alert copied to clipboard.";
  });

  els.copyBriefBtn.addEventListener("click", async () => {
    if (!latestResult) return;
    const f = latestResult.extraction.triage_form;
    const brief = [
      `[${f.severity}] ${latestResult.extraction.alert_draft.headline}`,
      `Audit ID: ${latestResult.audit_id} | Gate: ${humanApproved ? "Human Approved" : latestResult.verification.overall_status}`,
      `Location: ${f.location.value}`,
      `People Affected: ${f.people_affected.value}`,
      `Summary: ${latestResult.extraction.plain_summary}`,
      `Units: ${f.recommended_agencies.join(", ")}`,
    ].join("\n");
    await navigator.clipboard.writeText(brief);
    els.actionFeedback.textContent = "Responder brief copied to clipboard.";
  });

  els.downloadJsonBtn.addEventListener("click", () => {
    if (!latestResult) return;
    const blob = new Blob([JSON.stringify(latestResult, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${latestResult.audit_id}-triage.json`;
    a.click();
    URL.revokeObjectURL(url);
    els.actionFeedback.textContent = `Downloaded ${latestResult.audit_id}-triage.json.`;
  });

  init();
})();
