"use client"

import { Download, Gauge, SlidersHorizontal, X } from "lucide-react"
import { useSession } from "next-auth/react"
import { useEffect, useState } from "react"
import { API_BASE_URL } from "@/lib/api/client"

type FilterState = {
  filters: {
    confidence_mode?: string; official_only?: boolean; min_reference_score?: number
    conditions?: { column: string; operator: string; value: string | null }[]
    sort?: { column: string; direction: string }[]
  }
  dataset?: { id: string; name: string; row_count: number } | null
  result_count: number
  query_ms: number
}

const MODES = ["strict", "balanced", "broad"] as const
type EvidenceMode = typeof MODES[number]
const MODE_HELP: Record<EvidenceMode, string> = {
  strict: "Smallest set · direct evidence",
  balanced: "Recommended · includes same species",
  broad: "Largest set · includes same genus"
}

export default function FilterStatus({ conversationId, revision, onModeChange, disabled }: {
  conversationId: number
  revision: number
  onModeChange: (mode: EvidenceMode) => void
  disabled?: boolean
}) {
  const { data: session } = useSession()
  const [state, setState] = useState<FilterState | null>(null)
  const [draftIndex, setDraftIndex] = useState<number | null>(null)

  useEffect(() => {
    if (!session?.access) return
    fetch(`${API_BASE_URL}/api/v1/metadata/state/${conversationId}`, {
      headers: { Authorization: `Bearer ${session.access}` }
    }).then(res => res.json()).then(body => {
      setState(body.data)
      setDraftIndex(null)
    }).catch(() => undefined)
  }, [conversationId, revision, session?.access])

  async function download(allMatches = false) {
    if (!session?.access) return
    const endpoint = state?.dataset
      ? `${API_BASE_URL}/api/v1/datasets/${state.dataset.id}/export?conversation_id=${conversationId}&all_matches=${allMatches}`
      : `${API_BASE_URL}/api/v1/metadata/export/${conversationId}?all_matches=${allMatches}`
    const response = await fetch(endpoint, {
      headers: { Authorization: `Bearer ${session.access}` }
    })
    if (!response.ok) return
    const url = URL.createObjectURL(await response.blob())
    const link = document.createElement("a")
    link.href = url
    link.download = `${state?.dataset?.name ?? "metago-selection"}-${allMatches ? "all" : "preview"}.csv`
    link.click()
    URL.revokeObjectURL(url)
  }

  async function downloadManifest() {
    if (!session?.access || !state?.dataset) return
    const response = await fetch(`${API_BASE_URL}/api/v1/datasets/${state.dataset.id}/manifest?conversation_id=${conversationId}`, {
      headers: { Authorization: `Bearer ${session.access}` }
    })
    if (!response.ok) return
    const url = URL.createObjectURL(await response.blob())
    const link = document.createElement("a")
    link.href = url
    link.download = `${state.dataset.name}-provenance.json`
    link.click()
    URL.revokeObjectURL(url)
  }

  async function removeFilter(kind: "conditions" | "sort", index: number) {
    if (!session?.access) return
    const response = await fetch(`${API_BASE_URL}/api/v1/metadata/filters/${conversationId}/remove`, {
      method: "POST",
      headers: { Authorization: `Bearer ${session.access}`, "Content-Type": "application/json" },
      body: JSON.stringify({ kind, index })
    })
    if (!response.ok) return
    const body = await response.json()
    setState(current => current ? { ...current, ...body.data } : current)
  }

  const activeMode = (state?.filters?.confidence_mode ?? "balanced") as EvidenceMode
  const activeIndex = Math.max(0, MODES.indexOf(activeMode))
  const renderedIndex = draftIndex ?? activeIndex
  const draftMode = MODES[renderedIndex]

  function commitMode() {
    if (!disabled && draftMode !== activeMode) onModeChange(draftMode)
  }

  const downloadButton = (label: string, help: string, action: () => void, primary = false) => (
    <div className="group relative">
      <button
        type="button"
        onClick={action}
        aria-label={`${label}. ${help}`}
        className={`flex items-center gap-1.5 rounded-lg px-3 py-2 font-medium ${primary ? "bg-neutral-900 text-white hover:bg-neutral-700 dark:bg-white dark:text-neutral-900" : "border border-neutral-300 hover:bg-neutral-100 dark:border-neutral-700 dark:hover:bg-neutral-900"}`}
      >
        <Download size={14} /> {label}
      </button>
      <div role="tooltip" className="pointer-events-none absolute bottom-full right-0 z-20 mb-2 hidden w-64 rounded-lg bg-neutral-950 px-3 py-2 text-left text-xs font-normal leading-relaxed text-white shadow-lg group-hover:block group-focus-within:block dark:bg-white dark:text-neutral-950">
        {help}
      </div>
    </div>
  )

  return (
    <div className="border-b border-neutral-200 bg-white/90 px-6 py-3 dark:border-neutral-800 dark:bg-neutral-950/90">
      <div className="mx-auto flex max-w-5xl flex-wrap items-center gap-3 text-xs text-neutral-600 dark:text-neutral-300">
        <span className="flex items-center gap-1.5 font-semibold text-neutral-900 dark:text-white">
          <SlidersHorizontal size={15} /> Metadata filter
        </span>
        {!state?.dataset && <div className="min-w-80 rounded-xl border border-blue-100 bg-blue-50 px-3 py-2 text-blue-950 dark:border-blue-900 dark:bg-blue-950 dark:text-blue-50">
          <div className="mb-1.5 flex items-center justify-between px-1">
            <span className="font-semibold">Candidate coverage</span>
            <span className="text-[11px] opacity-70">{disabled ? "Updating…" : MODE_HELP[draftMode]}</span>
          </div>
          <div className="relative px-1">
            <input
              aria-label="Candidate coverage level"
              type="range"
              min={0}
              max={2}
              step={1}
              value={renderedIndex}
              disabled={disabled}
              onChange={(event) => setDraftIndex(Number(event.target.value))}
              onPointerUp={commitMode}
              onKeyUp={commitMode}
              className="h-2 w-full cursor-pointer appearance-none rounded-full bg-gradient-to-r from-blue-300 via-blue-500 to-blue-700 accent-blue-600 disabled:cursor-wait disabled:opacity-50"
            />
            <div className="mt-1 grid grid-cols-3 text-[10px] font-medium capitalize">
              {MODES.map((mode, index) => (
                <button
                  key={mode}
                  type="button"
                  disabled={disabled}
                  onClick={() => {
                    setDraftIndex(index)
                    if (mode !== activeMode) onModeChange(mode)
                  }}
                  className={`${index === 0 ? "text-left" : index === 2 ? "text-right" : "text-center"} ${mode === draftMode ? "text-blue-700 dark:text-blue-200" : "opacity-50"}`}
                >
                  {mode}
                </button>
              ))}
            </div>
          </div>
          <div className="mt-1.5 flex justify-between px-1 text-[10px] opacity-60">
            <span>Smaller, precise</span>
            <span>Larger, fewer misses</span>
          </div>
        </div>}
        {state?.dataset ? <span className="font-medium">{state.dataset.name} · {state.dataset.row_count.toLocaleString()} total rows</span> : <span>{state?.filters?.official_only ? "Official references only" : "References + candidates"}</span>}
        <span className="flex items-center gap-1"><Gauge size={14} /> {state?.result_count?.toLocaleString() ?? 0} matches · {(state?.query_ms ?? 0).toFixed(1)} ms</span>
        <div className="ml-auto">{downloadButton("Preview CSV", "Download only the limited preview requested in chat, usually the top 100 matching rows.", () => download(false))}</div>
        {downloadButton("All matches", "Download every row matching the current filters, not just the preview. Large exports may take longer.", () => download(true), true)}
        {state?.dataset && downloadButton("Provenance", "Download the audit trail: source checksum, saved column meanings, enrichment history, filters, and match count.", downloadManifest)}
      </div>
      {state?.dataset && <div className="mx-auto mt-2 flex max-w-5xl flex-wrap items-center gap-1.5 text-[11px]">
        <span className="mr-1 font-medium text-neutral-500">Active filters:</span>
        {!state.filters.conditions?.length && !state.filters.sort?.length && <span className="text-neutral-400">None — all rows are included</span>}
        {state.filters.conditions?.map((condition, index) => <span key={`condition-${index}`} className="flex items-center gap-1 rounded-full bg-blue-100 px-2.5 py-1 text-blue-900 dark:bg-blue-950 dark:text-blue-100"><span className="font-mono">{condition.column}</span> {condition.operator.replaceAll("_", " ")} {condition.value}<button type="button" aria-label={`Remove filter on ${condition.column}`} onClick={() => removeFilter("conditions", index)} className="rounded-full hover:bg-blue-200 dark:hover:bg-blue-900"><X size={12} /></button></span>)}
        {state.filters.sort?.map((sort, index) => <span key={`sort-${index}`} className="flex items-center gap-1 rounded-full bg-violet-100 px-2.5 py-1 text-violet-900 dark:bg-violet-950 dark:text-violet-100">Sort <span className="font-mono">{sort.column}</span> {sort.direction}<button type="button" aria-label={`Remove sorting on ${sort.column}`} onClick={() => removeFilter("sort", index)} className="rounded-full hover:bg-violet-200 dark:hover:bg-violet-900"><X size={12} /></button></span>)}
      </div>}
    </div>
  )
}
