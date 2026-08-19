"use client"

import { FormEvent, useEffect, useState } from "react"
import { useRouter } from "next/navigation"
import { Database, Upload, CircleHelp, CheckCircle2, LockKeyhole, Sparkles } from "lucide-react"
import Sidebar from "@/components/layout/Sidebar"
import { createConversation } from "@/lib/api/conversations"
import { bindDataset, defineColumn, deleteDataset, getBuiltInCatalog, listDatasets, listEnrichmentJobs, retryEnrichment, uploadDataset, type BuiltInCatalog, type DatasetProfile, type EnrichmentJob } from "@/lib/api/datasets"
import EnrichmentPanel from "@/components/datasets/EnrichmentPanel"

export default function DatasetsPage() {
  const router = useRouter()
  const [sidebarOpen, setSidebarOpen] = useState(true)
  const [datasets, setDatasets] = useState<DatasetProfile[]>([])
  const [builtIn, setBuiltIn] = useState<BuiltInCatalog | null>(null)
  const [name, setName] = useState("")
  const [file, setFile] = useState<File | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [enriching, setEnriching] = useState<string | null>(null)
  const [jobs, setJobs] = useState<EnrichmentJob[]>([])

  async function refresh() {
    try { setDatasets(await listDatasets()) } catch (err) { setError(err instanceof Error ? err.message : "Could not refresh datasets") }
  }

  useEffect(() => {
    Promise.all([getBuiltInCatalog(), listDatasets(), listEnrichmentJobs()]).then(([catalog, uploaded, recentJobs]) => {
      setBuiltIn(catalog); setDatasets(uploaded); setJobs(recentJobs)
    }).catch(err => setError(err.message))
    const timer = window.setInterval(() => listEnrichmentJobs().then(setJobs).catch(() => undefined), 3000)
    return () => window.clearInterval(timer)
  }, [])

  async function retryJob(job: EnrichmentJob) {
    try {
      const updated = await retryEnrichment(job.dataset_id, job.id)
      setJobs(current => current.map(item => item.id === updated.id ? updated : item))
    } catch (err) { setError(err instanceof Error ? err.message : "Could not retry job") }
  }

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

  async function startBuiltIn() {
    try {
      const conversation = await createConversation("Built-in genome catalog analysis")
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
          <div><h1 className="text-2xl font-semibold">Datasets</h1><p className="mt-1 text-sm text-neutral-500">Choose MetaGo’s built-in genome catalog or upload your own CSV/Parquet metadata.</p></div>
          <section className="rounded-2xl border-2 border-blue-200 bg-gradient-to-br from-blue-50 to-white p-5 shadow-sm dark:border-blue-900 dark:from-blue-950/40 dark:to-neutral-900">
            <div className="flex flex-wrap items-start justify-between gap-4">
              <div className="max-w-2xl">
                <div className="flex items-center gap-2"><Sparkles size={18} className="text-blue-600" /><span className="rounded-full bg-blue-100 px-2 py-1 text-[10px] font-semibold uppercase tracking-wide text-blue-700 dark:bg-blue-900 dark:text-blue-200">Default dataset</span><span className="flex items-center gap-1 text-[10px] text-neutral-500"><LockKeyhole size={11} /> Read only</span></div>
                <h2 className="mt-2 text-lg font-semibold">{builtIn?.name ?? "Built-in Genome Catalog"}</h2>
                <p className="mt-1 text-sm text-neutral-600 dark:text-neutral-300">{builtIn?.description ?? "Loading the catalog…"}</p>
                <p className="mt-2 text-xs font-medium text-blue-800 dark:text-blue-200">{builtIn?.available ? `${builtIn.row_count.toLocaleString()} assembly records · ${builtIn.columns.length} fields` : "Catalog unavailable"}</p>
                <p className="mt-2 text-xs text-neutral-500">Regular new chats use this catalog automatically. It is also the local source used by genomic enrichment packs.</p>
              </div>
              <button disabled={!builtIn?.available} onClick={startBuiltIn} className="rounded-xl bg-blue-600 px-4 py-2 text-sm font-medium text-white disabled:opacity-40">Chat with catalog</button>
            </div>
          </section>
          <div className="border-t pt-5 dark:border-neutral-800"><h2 className="font-semibold">Your uploaded datasets</h2><p className="mt-1 text-xs text-neutral-500">Each uploaded dataset has separate column definitions, enrichment results, chats, and exports.</p></div>
          <form onSubmit={submit} className="grid gap-3 rounded-2xl border bg-white p-5 shadow-sm dark:border-neutral-800 dark:bg-neutral-900 sm:grid-cols-[1fr_1fr_auto]">
            <input value={name} onChange={event => setName(event.target.value)} placeholder="Dataset name" className="rounded-xl border px-3 py-2 dark:border-neutral-700 dark:bg-neutral-950" />
            <input type="file" accept=".csv,.parquet,.pq" onChange={event => setFile(event.target.files?.[0] ?? null)} className="rounded-xl border px-3 py-2 text-sm dark:border-neutral-700" />
            <button disabled={!file || loading} className="flex items-center justify-center gap-2 rounded-xl bg-blue-600 px-4 py-2 text-white disabled:opacity-50"><Upload size={16} />{loading ? "Profiling…" : "Upload"}</button>
          </form>
          {!!jobs.length && <section className="rounded-2xl border bg-white p-4 shadow-sm dark:border-neutral-800 dark:bg-neutral-900"><div className="flex items-center justify-between"><div><h2 className="font-semibold">Recent enrichment jobs</h2><p className="text-xs text-neutral-500">Server-side queue status updates automatically.</p></div><span className="text-xs text-neutral-400">{jobs.filter(job => job.status === "queued" || job.status === "running").length} active</span></div><div className="mt-3 divide-y text-xs dark:divide-neutral-800">{jobs.slice(0, 8).map(job => <div key={job.id} className="flex flex-wrap items-center gap-2 py-2"><span className={`h-2 w-2 rounded-full ${job.status === "complete" ? "bg-green-500" : job.status === "failed" ? "bg-red-500" : job.status === "running" ? "bg-blue-500" : "bg-amber-500"}`} /><strong>{job.dataset_name}</strong><span className="capitalize text-neutral-500">{job.status} · {job.progress}% · {job.current_stage}</span>{job.error_message && <span className="w-full pl-4 text-red-600">{job.error_message}</span>}{(job.status === "failed" || job.status === "canceled") && <button onClick={() => retryJob(job)} className="ml-auto rounded border px-2 py-1 text-violet-700">Retry</button>}</div>)}</div></section>}
          {error && <div className="rounded-xl border border-red-300 bg-red-50 p-3 text-sm text-red-800">{error}</div>}
          <div className="space-y-4">
            {!datasets.length && <div className="rounded-2xl border border-dashed p-8 text-center text-sm text-neutral-500">No uploaded datasets yet. Use the form above to add one, or chat with the built-in catalog.</div>}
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
