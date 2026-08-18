"use client"

import { Download, Gauge, SlidersHorizontal } from "lucide-react"
import { useSession } from "next-auth/react"
import { useEffect, useState } from "react"
import { API_BASE_URL } from "@/lib/api/client"

type FilterState = {
  filters: { confidence_mode?: string; official_only?: boolean; min_reference_score?: number }
  result_count: number
  query_ms: number
}

const MODES = ["strict", "balanced", "broad"] as const
type EvidenceMode = typeof MODES[number]

export default function FilterStatus({ conversationId, revision, onModeChange, disabled }: {
  conversationId: number
  revision: number
  onModeChange: (mode: EvidenceMode) => void
  disabled?: boolean
}) {
  const { data: session } = useSession()
  const [state, setState] = useState<FilterState | null>(null)

  useEffect(() => {
    if (!session?.access) return
    fetch(`${API_BASE_URL}/api/v1/metadata/state/${conversationId}`, {
      headers: { Authorization: `Bearer ${session.access}` }
    }).then(res => res.json()).then(body => setState(body.data)).catch(() => undefined)
  }, [conversationId, revision, session?.access])

  async function download() {
    if (!session?.access) return
    const response = await fetch(`${API_BASE_URL}/api/v1/metadata/export/${conversationId}`, {
      headers: { Authorization: `Bearer ${session.access}` }
    })
    if (!response.ok) return
    const url = URL.createObjectURL(await response.blob())
    const link = document.createElement("a")
    link.href = url
    link.download = `metago-selection-${conversationId}.csv`
    link.click()
    URL.revokeObjectURL(url)
  }

  const activeMode = (state?.filters?.confidence_mode ?? "balanced") as EvidenceMode
  const modeIndex = MODES.indexOf(activeMode)

  return (
    <div className="border-b border-neutral-200 bg-white/90 px-6 py-3 dark:border-neutral-800 dark:bg-neutral-950/90">
      <div className="mx-auto flex max-w-5xl flex-wrap items-center gap-3 text-xs text-neutral-600 dark:text-neutral-300">
        <span className="flex items-center gap-1.5 font-semibold text-neutral-900 dark:text-white">
          <SlidersHorizontal size={15} /> Metadata filter
        </span>
        <label className="flex min-w-52 items-center gap-2 rounded-xl bg-blue-50 px-3 py-2 text-blue-800 dark:bg-blue-950 dark:text-blue-100">
          <span className="font-medium">Evidence</span>
          <input
            aria-label="Evidence confidence level"
            type="range"
            min={0}
            max={2}
            step={1}
            value={modeIndex < 0 ? 1 : modeIndex}
            disabled={disabled}
            onChange={(event) => {
              const mode = MODES[Number(event.target.value)]
              if (mode !== activeMode) onModeChange(mode)
            }}
            className="w-24 accent-blue-600"
          />
          <span className="w-14 capitalize">{activeMode}</span>
        </label>
        <span>{state?.filters?.official_only ? "Official references only" : "References + candidates"}</span>
        <span className="flex items-center gap-1"><Gauge size={14} /> {state?.result_count?.toLocaleString() ?? 0} matches · {(state?.query_ms ?? 0).toFixed(1)} ms</span>
        <button onClick={download} className="ml-auto flex items-center gap-1.5 rounded-lg bg-neutral-900 px-3 py-2 font-medium text-white hover:bg-neutral-700 dark:bg-white dark:text-neutral-900">
          <Download size={14} /> Download CSV
        </button>
      </div>
    </div>
  )
}
