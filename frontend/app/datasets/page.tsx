"use client"

import { FormEvent, useEffect, useState } from "react"
import { useRouter } from "next/navigation"
import { Database, Upload, CircleHelp, CheckCircle2 } from "lucide-react"
import Sidebar from "@/components/layout/Sidebar"
import { createConversation } from "@/lib/api/conversations"
import { bindDataset, defineColumn, deleteDataset, listDatasets, uploadDataset, type DatasetProfile } from "@/lib/api/datasets"
import EnrichmentPanel from "@/components/datasets/EnrichmentPanel"

export default function DatasetsPage() {
  const router = useRouter()
  const [sidebarOpen, setSidebarOpen] = useState(true)
  const [datasets, setDatasets] = useState<DatasetProfile[]>([])
  const [name, setName] = useState("")
  const [file, setFile] = useState<File | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [enriching, setEnriching] = useState<string | null>(null)

  async function refresh() {
    try { setDatasets(await listDatasets()) } catch (err) { setError(err instanceof Error ? err.message : "Could not refresh datasets") }
  }

  useEffect(() => { listDatasets().then(setDatasets).catch(err => setError(err.message)) }, [])

  async function submit(event: FormEvent) {
    event.preventDefault()
    if (!file) return
    setLoading(true); setError(null)
    try {
      const dataset = await uploadDataset(name || file.name.replace(/\.[^.]+$/, ""), file)
      setDatasets(current => [dataset, ...current])
      setName(""); setFile(null)
    } catch (err) {
      setError(err instanceof Error ? err.message : "Upload failed")
    } finally { setLoading(false) }
  }

  async function teach(dataset: DatasetProfile, columnId: number, columnName: string, existing: string) {
    const description = window.prompt(`Explain what “${columnName}” means in plain language:`, existing)
    if (!description) return
    try {
      const updated = await defineColumn(dataset.id, columnId, description)
      setDatasets(current => current.map(item => item.id === updated.id ? updated : item))
    } catch (err) { setError(err instanceof Error ? err.message : "Could not save definition") }
  }

  async function start(dataset: DatasetProfile) {
    try {
      const conversation = await createConversation(`${dataset.name} analysis`)
      await bindDataset(dataset.id, conversation.id)
      router.push(`/chat/${conversation.id}`)
    } catch (err) { setError(err instanceof Error ? err.message : "Could not start conversation") }
  }

  async function remove(dataset: DatasetProfile) {
    if (!window.confirm(`Delete ${dataset.name} and its imported data?`)) return
    try {
      await deleteDataset(dataset.id)
      setDatasets(current => current.filter(item => item.id !== dataset.id))
    } catch (err) { setError(err instanceof Error ? err.message : "Could not delete dataset") }
  }

  return (
    <div className="flex h-screen bg-neutral-50 dark:bg-neutral-950">
      <Sidebar isOpen={sidebarOpen} toggle={() => setSidebarOpen(value => !value)} />
      <main className="flex-1 overflow-y-auto p-8 text-neutral-900 dark:text-white">
        <div className="mx-auto max-w-5xl space-y-6">
          <div><h1 className="text-2xl font-semibold">Datasets</h1><p className="mt-1 text-sm text-neutral-500">Upload CSV or Parquet metadata. MetaGo profiles the schema and asks you about anything it cannot safely interpret.</p></div>
          <form onSubmit={submit} className="grid gap-3 rounded-2xl border bg-white p-5 shadow-sm dark:border-neutral-800 dark:bg-neutral-900 sm:grid-cols-[1fr_1fr_auto]">
            <input value={name} onChange={event => setName(event.target.value)} placeholder="Dataset name" className="rounded-xl border px-3 py-2 dark:border-neutral-700 dark:bg-neutral-950" />
            <input type="file" accept=".csv,.parquet,.pq" onChange={event => setFile(event.target.files?.[0] ?? null)} className="rounded-xl border px-3 py-2 text-sm dark:border-neutral-700" />
            <button disabled={!file || loading} className="flex items-center justify-center gap-2 rounded-xl bg-blue-600 px-4 py-2 text-white disabled:opacity-50"><Upload size={16} />{loading ? "Profiling…" : "Upload"}</button>
          </form>
          {error && <div className="rounded-xl border border-red-300 bg-red-50 p-3 text-sm text-red-800">{error}</div>}
          <div className="space-y-4">
            {datasets.map(dataset => (
              <section key={dataset.id} className="rounded-2xl border bg-white p-5 shadow-sm dark:border-neutral-800 dark:bg-neutral-900">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div><h2 className="flex items-center gap-2 font-semibold"><Database size={17} />{dataset.name}</h2><p className="text-xs text-neutral-500">{dataset.row_count.toLocaleString()} rows · {dataset.columns.length} columns · {dataset.source_format.toUpperCase()}</p></div>
                  <div className="flex gap-2"><button onClick={() => remove(dataset)} className="rounded-xl border px-3 py-2 text-sm text-red-600 dark:border-neutral-700">Delete</button><button disabled={dataset.status === "failed" || dataset.status === "profiling"} onClick={() => start(dataset)} className="rounded-xl bg-neutral-900 px-4 py-2 text-sm text-white disabled:opacity-40 dark:bg-white dark:text-black">{dataset.status === "needs_semantics" ? "Teach in chat" : "Chat with dataset"}</button></div>
                </div>
                <button onClick={() => setEnriching(value => value === dataset.id ? null : dataset.id)} className="mt-3 rounded-lg border border-violet-300 px-3 py-2 text-xs font-medium text-violet-700 dark:border-violet-800 dark:text-violet-300">{enriching === dataset.id ? "Hide enrichment" : "Enrich dataset"}</button>
                {enriching === dataset.id && <EnrichmentPanel dataset={dataset} onComplete={refresh} />}
                {dataset.status === "needs_semantics" && <p className="mt-4 flex items-center gap-2 text-sm text-amber-700"><CircleHelp size={16} />Explain the ambiguous columns below before filtering.</p>}
                <div className="mt-4 grid gap-2 md:grid-cols-2">
                  {dataset.columns.map(column => (
                    <button key={column.id} onClick={() => teach(dataset, column.id, column.name, column.description)} className={`rounded-xl border p-3 text-left ${column.semantic_status === "ambiguous" ? "border-amber-300 bg-amber-50 dark:bg-amber-950/30" : "dark:border-neutral-700"}`}>
                      <div className="flex items-center justify-between"><span className="font-mono text-xs font-semibold">{column.name}</span>{column.semantic_status !== "ambiguous" && <CheckCircle2 size={14} className="text-green-600" />}</div>
                      <p className="mt-1 text-xs text-neutral-600 dark:text-neutral-300">{column.question || column.description}</p>
                      <p className="mt-1 truncate text-[10px] text-neutral-400">Examples: {column.sample_values.join(", ") || "none"}</p>
                    </button>
                  ))}
                </div>
              </section>
            ))}
          </div>
        </div>
      </main>
    </div>
  )
}
