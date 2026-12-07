"use client";

import React, { useEffect, useState } from "react";
import {
  Check,
  CheckCircle2,
  Clock,
  Copy,
  Download,
  Film,
  Loader2,
  Sparkles,
  Type,
  Upload,
  Youtube,
  AlertCircle,
} from "lucide-react";

type AspectRatio = "9:16" | "16:9";
type CaptionStyle = "word_highlight" | "bold_pop" | "classic" | "none";
type CaptionPosition = "bottom" | "center" | "top";

interface GeneratedClip {
  id: string;
  title: string;
  description?: string;
  reason: string;
  start_time: number;
  end_time: number;
  duration: number;
  aspect_ratio: AspectRatio;
  caption_style: CaptionStyle;
  file_url: string;
  filename: string;
}

interface JobRecord {
  id: string;
  status: string;
  progress: number;
  message: string;
  source_title?: string;
  youtube_url?: string;
  clips: GeneratedClip[];
  error?: string;
  created_at: string;
}

interface HealthInfo {
  status: string;
  llm_provider: string;
  default_ollama_model: string;
  ollama_online: boolean;
  ollama_models: string[];
}

const CAPTION_COLORS = [
  { label: "Yellow", value: "#FACC15" },
  { label: "White", value: "#FFFFFF" },
  { label: "Cyan", value: "#22D3EE" },
  { label: "Green", value: "#4ADE80" },
];

const LENGTH_PRESETS = [
  { label: "Short (15-30s)", min: 15, max: 30 },
  { label: "Standard (30-60s)", min: 30, max: 60 },
  { label: "Long (60-90s)", min: 60, max: 90 },
];

export default function HomePage() {
  const [sourceMode, setSourceMode] = useState<"youtube" | "upload">("youtube");
  const [youtubeUrl, setYoutubeUrl] = useState("");
  const [uploadedPath, setUploadedPath] = useState<string | null>(null);
  const [uploadedName, setUploadedName] = useState<string | null>(null);
  const [isUploading, setIsUploading] = useState(false);

  const [aspectRatio, setAspectRatio] = useState<AspectRatio>("9:16");
  const [captionStyle, setCaptionStyle] = useState<CaptionStyle>("word_highlight");
  const [captionColor, setCaptionColor] = useState("#FACC15");
  const [captionPosition, setCaptionPosition] = useState<CaptionPosition>("bottom");
  const [minDuration, setMinDuration] = useState(30);
  const [maxDuration, setMaxDuration] = useState(60);
  const [numClips, setNumClips] = useState(3);
  const [llmModel, setLlmModel] = useState("");

  const [health, setHealth] = useState<HealthInfo | null>(null);
  const [jobs, setJobs] = useState<JobRecord[]>([]);
  const [activeJob, setActiveJob] = useState<JobRecord | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [copiedClipId, setCopiedClipId] = useState<string | null>(null);

  useEffect(() => {
    fetch("/api/health")
      .then((r) => r.json())
      .then((data: HealthInfo) => {
        setHealth(data);
        setLlmModel(data.ollama_models?.[0] || data.default_ollama_model || "llama3.2:3b");
      })
      .catch(() => {});

    fetch("/api/jobs")
      .then((r) => r.json())
      .then((data: JobRecord[]) => {
        setJobs(data);
        if (data.length > 0) setActiveJob(data[0]);
      })
      .catch(() => {});
  }, []);

  useEffect(() => {
    if (!activeJob) return;
    if (activeJob.status === "completed" || activeJob.status === "failed") return;

    const timer = setInterval(async () => {
      try {
        const res = await fetch(`/api/jobs/${activeJob.id}`);
        if (!res.ok) return;
        const updated: JobRecord = await res.json();
        setActiveJob(updated);
        setJobs((prev) => prev.map((j) => (j.id === updated.id ? updated : j)));
      } catch {
        // ignore transient polling errors
      }
    }, 2000);

    return () => clearInterval(timer);
  }, [activeJob]);

  async function handleFileUpload(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file) return;
    setIsUploading(true);
    setErrorMsg(null);
    try {
      const form = new FormData();
      form.append("file", file);
      const res = await fetch("/api/upload", { method: "POST", body: form });
      if (!res.ok) throw new Error("Upload failed");
      const data = await res.json();
      setUploadedPath(data.uploaded_file_path);
      setUploadedName(data.filename);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to upload video");
    } finally {
      setIsUploading(false);
    }
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setErrorMsg(null);

    if (sourceMode === "youtube" && !youtubeUrl.trim()) {
      setErrorMsg("Please enter a YouTube video URL.");
      return;
    }
    if (sourceMode === "upload" && !uploadedPath) {
      setErrorMsg("Please upload a video file first.");
      return;
    }

    setIsSubmitting(true);
    try {
      const res = await fetch("/api/jobs", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          youtube_url: sourceMode === "youtube" ? youtubeUrl.trim() : null,
          uploaded_file_path: sourceMode === "upload" ? uploadedPath : null,
          options: {
            aspect_ratio: aspectRatio,
            caption_style: captionStyle,
            caption_color: captionColor,
            caption_position: captionPosition,
            min_duration: minDuration,
            max_duration: maxDuration,
            num_clips: numClips,
            llm_model: llmModel || null,
          },
        }),
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || "Failed to start job");
      }
      const created: JobRecord = await res.json();
      setActiveJob(created);
      setJobs((prev) => [created, ...prev]);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Error creating job");
    } finally {
      setIsSubmitting(false);
    }
  }

  return (
    <div className="mx-auto max-w-6xl px-4 py-8 sm:px-6 lg:px-8">
      {/* Header */}
      <header className="mb-8 flex flex-wrap items-center justify-between gap-4 border-b border-zinc-800 pb-6">
        <div className="flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-violet-600 text-white shadow-lg shadow-violet-600/25">
            <Sparkles className="h-5 w-5" />
          </div>
          <div>
            <h1 className="text-2xl font-bold tracking-tight text-white">ClipForge AI</h1>
            <p className="text-sm text-zinc-400">
              Turn full YouTube videos into edited 9:16 &amp; 16:9 clips with free local AI
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2 rounded-full border border-zinc-800 bg-zinc-900 px-3.5 py-1.5 text-xs">
          <span
            className={`h-2 w-2 rounded-full ${
              health?.ollama_online || (health && health.llm_provider !== "ollama")
                ? "bg-emerald-400"
                : "bg-amber-400"
            }`}
          />
          <span className="text-zinc-300">
            {health?.ollama_online
              ? `Ollama Online (${health.ollama_models.length} model${health.ollama_models.length === 1 ? "" : "s"})`
              : health && health.llm_provider !== "ollama"
                ? `AI Online (${health.llm_provider})`
                : "Checking AI engine..."}
          </span>
        </div>
      </header>

      <div className="grid gap-8 lg:grid-cols-12">
        {/* Left: Configuration Form */}
        <form
          onSubmit={handleSubmit}
          className="space-y-6 rounded-2xl border border-zinc-800 bg-zinc-900/60 p-6 lg:col-span-5"
        >
          {/* Source Toggle */}
          <div>
            <label className="mb-2 block text-xs font-semibold uppercase tracking-wider text-zinc-400">
              Video Source
            </label>
            <div className="grid grid-cols-2 gap-2 rounded-xl bg-zinc-950 p-1">
              <button
                type="button"
                onClick={() => setSourceMode("youtube")}
                className={`flex items-center justify-center gap-2 rounded-lg py-2 text-sm font-medium transition ${
                  sourceMode === "youtube"
                    ? "bg-zinc-800 text-white"
                    : "text-zinc-400 hover:text-zinc-200"
                }`}
              >
                <Youtube className="h-4 w-4 text-red-400" />
                YouTube URL
              </button>
              <button
                type="button"
                onClick={() => setSourceMode("upload")}
                className={`flex items-center justify-center gap-2 rounded-lg py-2 text-sm font-medium transition ${
                  sourceMode === "upload"
                    ? "bg-zinc-800 text-white"
                    : "text-zinc-400 hover:text-zinc-200"
                }`}
              >
                <Upload className="h-4 w-4 text-violet-400" />
                Upload File
              </button>
            </div>

            {sourceMode === "youtube" ? (
              <input
                type="url"
                placeholder="https://www.youtube.com/watch?v=..."
                value={youtubeUrl}
                onChange={(e) => setYoutubeUrl(e.target.value)}
                className="mt-3 w-full rounded-xl border border-zinc-700 bg-zinc-950 px-3.5 py-2.5 text-sm text-white placeholder-zinc-500 focus:border-violet-500 focus:outline-none"
              />
            ) : (
              <label className="mt-3 flex cursor-pointer flex-col items-center justify-center rounded-xl border border-dashed border-zinc-700 bg-zinc-950 px-4 py-5 text-center hover:border-violet-500">
                <Upload className="mb-2 h-5 w-5 text-zinc-400" />
                <span className="text-sm text-zinc-300">
                  {isUploading
                    ? "Uploading..."
                    : uploadedName
                    ? `Ready: ${uploadedName}`
                    : "Click to select an MP4/MOV video"}
                </span>
                <input type="file" accept="video/*" onChange={handleFileUpload} className="hidden" />
              </label>
            )}
          </div>

          {/* Aspect Ratio */}
          <div>
            <label className="mb-2 block text-xs font-semibold uppercase tracking-wider text-zinc-400">
              Aspect Ratio
            </label>
            <div className="grid grid-cols-2 gap-3">
              {(["9:16", "16:9"] as AspectRatio[]).map((ratio) => (
                <button
                  key={ratio}
                  type="button"
                  onClick={() => setAspectRatio(ratio)}
                  className={`rounded-xl border px-4 py-3 text-left transition ${
                    aspectRatio === ratio
                      ? "border-violet-500 bg-violet-500/10 text-white"
                      : "border-zinc-800 bg-zinc-950 text-zinc-400 hover:border-zinc-700"
                  }`}
                >
                  <div className="text-sm font-semibold">{ratio}</div>
                  <div className="text-xs text-zinc-400">
                    {ratio === "9:16" ? "Shorts / Reels / TikTok" : "YouTube / Widescreen"}
                  </div>
                </button>
              ))}
            </div>
          </div>

          {/* Clip Length */}
          <div>
            <label className="mb-2 flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-zinc-400">
              <Clock className="h-3.5 w-3.5" />
              Clip Length
            </label>
            <div className="mb-3 grid grid-cols-3 gap-2">
              {LENGTH_PRESETS.map((preset) => {
                const active = minDuration === preset.min && maxDuration === preset.max;
                return (
                  <button
                    key={preset.label}
                    type="button"
                    onClick={() => {
                      setMinDuration(preset.min);
                      setMaxDuration(preset.max);
                    }}
                    className={`rounded-lg border px-2 py-2 text-xs font-medium transition ${
                      active
                        ? "border-violet-500 bg-violet-500/15 text-white"
                        : "border-zinc-800 bg-zinc-950 text-zinc-400 hover:border-zinc-700"
                    }`}
                  >
                    {preset.label}
                  </button>
                );
              })}
            </div>
            <div className="grid grid-cols-3 gap-2">
              <div>
                <span className="text-[11px] text-zinc-500">Min (sec)</span>
                <input
                  type="number"
                  min={5}
                  max={180}
                  value={minDuration}
                  onChange={(e) => setMinDuration(Number(e.target.value))}
                  className="mt-1 w-full rounded-lg border border-zinc-800 bg-zinc-950 px-2.5 py-1.5 text-sm text-white"
                />
              </div>
              <div>
                <span className="text-[11px] text-zinc-500">Max (sec)</span>
                <input
                  type="number"
                  min={10}
                  max={300}
                  value={maxDuration}
                  onChange={(e) => setMaxDuration(Number(e.target.value))}
                  className="mt-1 w-full rounded-lg border border-zinc-800 bg-zinc-950 px-2.5 py-1.5 text-sm text-white"
                />
              </div>
              <div>
                <span className="text-[11px] text-zinc-500"># of Clips</span>
                <input
                  type="number"
                  min={1}
                  max={10}
                  value={numClips}
                  onChange={(e) => setNumClips(Number(e.target.value))}
                  className="mt-1 w-full rounded-lg border border-zinc-800 bg-zinc-950 px-2.5 py-1.5 text-sm text-white"
                />
              </div>
            </div>
          </div>

          {/* Caption / Text Style */}
          <div>
            <label className="mb-2 flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-zinc-400">
              <Type className="h-3.5 w-3.5" />
              Text &amp; Caption Style
            </label>
            <div className="grid grid-cols-2 gap-2">
              {[
                { id: "word_highlight", label: "Word Highlight", desc: "Hormozi-style pop" },
                { id: "bold_pop", label: "Bold Pop", desc: "Big uppercase chunks" },
                { id: "classic", label: "Classic Box", desc: "Clean readable bar" },
                { id: "none", label: "No Captions", desc: "Clean video only" },
              ].map((style) => (
                <button
                  key={style.id}
                  type="button"
                  onClick={() => setCaptionStyle(style.id as CaptionStyle)}
                  className={`rounded-xl border px-3 py-2.5 text-left transition ${
                    captionStyle === style.id
                      ? "border-violet-500 bg-violet-500/10 text-white"
                      : "border-zinc-800 bg-zinc-950 text-zinc-400 hover:border-zinc-700"
                  }`}
                >
                  <div className="text-xs font-semibold">{style.label}</div>
                  <div className="text-[11px] text-zinc-500">{style.desc}</div>
                </button>
              ))}
            </div>

            {captionStyle !== "none" && (
              <div className="mt-3 grid grid-cols-2 gap-3">
                <div>
                  <span className="mb-1.5 block text-[11px] text-zinc-500">Highlight Color</span>
                  <div className="flex items-center gap-2">
                    {CAPTION_COLORS.map((c) => (
                      <button
                        key={c.value}
                        type="button"
                        title={c.label}
                        onClick={() => setCaptionColor(c.value)}
                        style={{ backgroundColor: c.value }}
                        className={`h-6 w-6 rounded-full border-2 transition ${
                          captionColor === c.value ? "scale-110 border-white" : "border-zinc-700"
                        }`}
                      />
                    ))}
                  </div>
                </div>
                <div>
                  <span className="mb-1.5 block text-[11px] text-zinc-500">Position</span>
                  <select
                    value={captionPosition}
                    onChange={(e) => setCaptionPosition(e.target.value as CaptionPosition)}
                    className="w-full rounded-lg border border-zinc-800 bg-zinc-950 px-2.5 py-1.5 text-xs text-white"
                  >
                    <option value="bottom">Bottom</option>
                    <option value="center">Center</option>
                    <option value="top">Top</option>
                  </select>
                </div>
              </div>
            )}
          </div>

          {/* Free LLM Model */}
          {health?.ollama_models && health.ollama_models.length > 0 && (
            <div>
              <label className="mb-1.5 block text-xs font-semibold uppercase tracking-wider text-zinc-400">
                Free Local AI Model (Ollama)
              </label>
              <select
                value={llmModel}
                onChange={(e) => setLlmModel(e.target.value)}
                className="w-full rounded-xl border border-zinc-800 bg-zinc-950 px-3 py-2 text-sm text-white"
              >
                {health.ollama_models.map((m) => (
                  <option key={m} value={m}>
                    {m}
                  </option>
                ))}
              </select>
            </div>
          )}

          {errorMsg && (
            <div className="flex items-center gap-2 rounded-xl border border-red-500/40 bg-red-500/10 px-3.5 py-2.5 text-xs text-red-300">
              <AlertCircle className="h-4 w-4 shrink-0" />
              <span>{errorMsg}</span>
            </div>
          )}

          <button
            type="submit"
            disabled={isSubmitting || isUploading}
            className="flex w-full items-center justify-center gap-2 rounded-xl bg-violet-600 px-4 py-3 text-sm font-semibold text-white shadow-lg shadow-violet-600/25 transition hover:bg-violet-500 disabled:opacity-50"
          >
            {isSubmitting ? (
              <>
                <Loader2 className="h-4 w-4 animate-spin" />
                Starting Pipeline...
              </>
            ) : (
              <>
                <Sparkles className="h-4 w-4" />
                Generate Edited Clips
              </>
            )}
          </button>
        </form>

        {/* Right: Active Job & Generated Clips */}
        <div className="space-y-6 lg:col-span-7">
          {activeJob ? (
            <div className="rounded-2xl border border-zinc-800 bg-zinc-900/60 p-6">
              <div className="mb-4 flex items-center justify-between gap-4">
                <div>
                  <h2 className="text-lg font-semibold text-white">
                    {activeJob.source_title || "Processing Video"}
                  </h2>
                  <p className="text-xs text-zinc-400">{activeJob.message}</p>
                </div>
                <span className="inline-flex items-center gap-1.5 rounded-full border border-zinc-700 bg-zinc-950 px-3 py-1 text-xs font-medium capitalize text-zinc-200">
                  {activeJob.status === "completed" ? (
                    <CheckCircle2 className="h-3.5 w-3.5 text-emerald-400" />
                  ) : activeJob.status === "failed" ? (
                    <AlertCircle className="h-3.5 w-3.5 text-red-400" />
                  ) : (
                    <Loader2 className="h-3.5 w-3.5 animate-spin text-violet-400" />
                  )}
                  {activeJob.status}
                </span>
              </div>

              {/* Progress Bar */}
              <div className="mb-6 h-2 w-full overflow-hidden rounded-full bg-zinc-800">
                <div
                  className={`h-full transition-all duration-500 ${
                    activeJob.status === "failed" ? "bg-red-500" : "bg-violet-500"
                  }`}
                  style={{ width: `${activeJob.progress}%` }}
                />
              </div>

              {activeJob.error && (
                <div className="mb-4 rounded-xl border border-red-500/30 bg-red-500/10 p-3 text-xs text-red-300">
                  {activeJob.error}
                </div>
              )}

              {/* Generated Clips Grid */}
              {activeJob.clips.length > 0 ? (
                <div className="grid gap-5 sm:grid-cols-2">
                  {activeJob.clips.map((clip) => (
                    <div
                      key={clip.id}
                      className="flex flex-col overflow-hidden rounded-xl border border-zinc-800 bg-zinc-950"
                    >
                      <video
                        src={clip.file_url}
                        controls
                        className={`w-full bg-black ${
                          clip.aspect_ratio === "9:16" ? "aspect-[9/16] max-h-[380px]" : "aspect-video"
                        }`}
                      />
                      <div className="flex flex-1 flex-col justify-between p-4">
                        <div>
                          <div className="flex items-start justify-between gap-2">
                            <h3 className="text-sm font-semibold text-white">{clip.title}</h3>
                            <button
                              type="button"
                              onClick={() => {
                                const text = clip.description
                                  ? `${clip.title}\n\n${clip.description}`
                                  : clip.title;
                                navigator.clipboard?.writeText(text);
                                setCopiedClipId(clip.id);
                                setTimeout(() => setCopiedClipId(null), 1500);
                              }}
                              className="shrink-0 rounded-md border border-zinc-800 bg-zinc-900 p-1.5 text-zinc-400 hover:text-white"
                              title="Copy title & description"
                            >
                              {copiedClipId === clip.id ? (
                                <Check className="h-3.5 w-3.5 text-emerald-400" />
                              ) : (
                                <Copy className="h-3.5 w-3.5" />
                              )}
                            </button>
                          </div>
                          {clip.description && (
                            <p className="mt-2 rounded-lg border border-zinc-800/80 bg-zinc-900/70 p-2.5 text-xs leading-relaxed text-zinc-300">
                              {clip.description}
                            </p>
                          )}
                          <p className="mt-2 text-xs text-zinc-500">{clip.reason}</p>
                        </div>
                        <div className="mt-4 flex items-center justify-between border-t border-zinc-800 pt-3 text-xs text-zinc-400">
                          <span>
                            {clip.duration}s • {clip.aspect_ratio}
                          </span>
                          <a
                            href={clip.file_url}
                            download={clip.filename}
                            className="inline-flex items-center gap-1.5 rounded-lg bg-zinc-800 px-3 py-1.5 font-medium text-white hover:bg-zinc-700"
                          >
                            <Download className="h-3.5 w-3.5" />
                            Download
                          </a>
                        </div>
                      </div>
                    </div>
                  ))}
                </div>
              ) : (
                <div className="flex flex-col items-center justify-center rounded-xl border border-dashed border-zinc-800 py-14 text-center text-zinc-500">
                  <Film className="mb-2 h-8 w-8 text-zinc-600" />
                  <p className="text-sm">Your edited clips will appear here once rendering finishes.</p>
                </div>
              )}
            </div>
          ) : (
            <div className="flex flex-col items-center justify-center rounded-2xl border border-dashed border-zinc-800 bg-zinc-900/30 py-24 text-center">
              <Film className="mb-3 h-10 w-10 text-zinc-600" />
              <h2 className="text-base font-medium text-zinc-300">No clips generated yet</h2>
              <p className="mt-1 max-w-sm text-xs text-zinc-500">
                Paste a YouTube link or upload a video on the left, choose 9:16 or 16:9, pick your caption style, and click Generate.
              </p>
            </div>
          )}

          {/* Recent Jobs */}
          {jobs.length > 1 && (
            <div className="rounded-2xl border border-zinc-800 bg-zinc-900/40 p-5">
              <h3 className="mb-3 text-xs font-semibold uppercase tracking-wider text-zinc-400">
                Recent Jobs
              </h3>
              <div className="space-y-2">
                {jobs.slice(0, 5).map((job) => (
                  <button
                    key={job.id}
                    type="button"
                    onClick={() => setActiveJob(job)}
                    className={`flex w-full items-center justify-between rounded-xl border px-3.5 py-2.5 text-left text-xs transition ${
                      activeJob?.id === job.id
                        ? "border-violet-500 bg-violet-500/10 text-white"
                        : "border-zinc-800 bg-zinc-950 text-zinc-300 hover:border-zinc-700"
                    }`}
                  >
                    <span className="truncate font-medium">
                      {job.source_title || job.youtube_url || job.id}
                    </span>
                    <span className="ml-3 shrink-0 capitalize text-zinc-400">
                      {job.status} ({job.clips.length} clips)
                    </span>
                  </button>
                ))}
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
