"use client"

import { useMemo, useState } from "react"
import { useSession } from "next-auth/react"
import Link from "next/link"
import { Activity, FileUp, FlaskConical, Search } from "lucide-react"
import {
  runGenomicSearch,
  type SearchMethod,
  type SearchResponse,
} from "@/lib/api/genomicSearch"

const METHODS: Array<{ id: SearchMethod; label: string; detail: string }> = [
  { id: "token_overlap", label: "Token overlap", detail: "Fast unweighted baseline" },
  { id: "weighted_fields", label: "Weighted fields", detail: "Prioritizes symptoms and diseases" },
  { id: "fuzzy_text", label: "Fuzzy text", detail: "Tolerates partial wording matches" },
]

export default function GenomicResearchChat() {
  const { data: session, status } = useSession()
  const [query, setQuery] = useState("")
  const [symptoms, setSymptoms] = useState("")
  const [context, setContext] = useState("")
  const [dataset, setDataset] = useState("direct")
  const [rowLimit, setRowLimit] = useState(0)
  const [methods, setMethods] = useState<SearchMethod[]>(["weighted_fields"])
  const [sample, setSample] = useState<File | undefined>()
  const [useLlm, setUseLlm] = useState(true)
  const [history, setHistory] = useState<Array<{ prompt: string; response: SearchResponse }>>([])
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(false)

  const canRun = useMemo(
    () => Boolean(session?.access && methods.length && (query.trim() || symptoms.trim() || context.trim())),
    [session, methods, query, symptoms, context]
  )

  function toggleMethod(method: SearchMethod) {
    setMethods(current => current.includes(method)
      ? current.filter(item => item !== method)
      : [...current, method])
  }

  async function submit() {
    if (!canRun || !session?.access) return
    setLoading(true)
    setError(null)
    const prompt = [query, symptoms && `Symptoms: ${symptoms}`, context && `Context: ${context}`]
      .filter(Boolean).join("\n")
    try {
      const response = await runGenomicSearch(session.access, {
        query, symptoms, specimenContext: context, methods, dataset, rowLimit, sample, useLlm,
      })
      setHistory(current => [...current, { prompt, response }])
      setQuery("")
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Search failed")
    } finally {
      setLoading(false)
    }
  }

  return (
    <main className="flex min-w-0 flex-1 flex-col overflow-hidden bg-neutral-50 dark:bg-neutral-950">
      <header className="border-b border-neutral-200 bg-white px-6 py-4 dark:border-neutral-800 dark:bg-neutral-950">
        <div className="mx-auto flex max-w-7xl items-start justify-between gap-6">
          <div>
            <div className="flex items-center gap-2 text-emerald-600 text-sm font-medium">
              <FlaskConical size={16} /> Experimental branch
            </div>
            <h1 className="mt-1 text-xl font-semibold">Genomic search chat</h1>
            <p className="mt-1 max-w-3xl text-sm text-neutral-500">
              Describe a sample naturally, attach FASTQ when available, and compare where each method recommends investigating first.
            </p>
          </div>
          <span className="rounded-full border border-amber-300 bg-amber-50 px-3 py-1 text-xs text-amber-800">
            Research use only
          </span>
        </div>
      </header>

      <div className="mx-auto grid min-h-0 w-full max-w-7xl flex-1 lg:grid-cols-[minmax(0,1fr)_300px]">
        <section className="flex min-h-0 flex-col border-r border-neutral-200 dark:border-neutral-800">
          <div className="flex-1 overflow-y-auto px-5 py-8">
            <div className="mx-auto max-w-4xl space-y-8">
              {history.length === 0 && (
                <div className="mx-auto mt-20 max-w-xl text-center">
                  <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-2xl bg-emerald-100 text-emerald-700">
                    <FlaskConical size={23} />
                  </div>
                  <h2 className="mt-4 text-xl font-semibold">What do you know about the sample?</h2>
                  <p className="mt-2 text-sm text-neutral-500">
                    Write naturally, like a chat message. The local model extracts stated metadata and the selected methods rank candidate records.
                  </p>
                </div>
              )}

              {history.map((entry, historyIndex) => (
                <div key={historyIndex} className="space-y-4">
                  <div className="ml-auto max-w-2xl whitespace-pre-wrap rounded-2xl rounded-br-md bg-neutral-900 px-4 py-3 text-sm text-white dark:bg-neutral-100 dark:text-black">{entry.prompt}</div>
                  <div className="space-y-4 rounded-2xl rounded-bl-md border border-neutral-200 bg-white p-5 dark:border-neutral-800 dark:bg-neutral-900">
                    {entry.response.sample && (
                      <div className="rounded-xl border border-blue-200 bg-blue-50 px-4 py-3 text-sm text-blue-900">
                        Inspected {entry.response.sample.name}: {entry.response.sample.reads_inspected.toLocaleString()} reads, mean length {entry.response.sample.mean_read_length ?? "unknown"} bp. The file was discarded and is not yet part of ranking.
                      </div>
                    )}
                    {entry.response.interpretation && (
                      <div className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-950">
                        <div className="font-medium">Interpreted locally with {entry.response.interpreter}</div>
                        <div className="mt-1 text-xs">
                          Host: {entry.response.interpretation.host || "not provided"} · Specimen: {entry.response.interpretation.specimen_type || "not provided"} · Symptoms: {entry.response.interpretation.symptoms.join(", ") || "none provided"}
                        </div>
                        <div className="mt-1 text-xs text-emerald-800">Ranking terms: {entry.response.ranking_query}</div>
                      </div>
                    )}
                    {entry.response.interpretation_error && (
                      <div className="rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900">{entry.response.interpretation_error}</div>
                    )}
                    <div className="grid gap-4 xl:grid-cols-3">
                      {entry.response.runs.map(run => (
                        <article key={run.method} className="rounded-xl border border-neutral-200 p-4 dark:border-neutral-700">
                          <div className="mb-4 flex items-center justify-between gap-2">
                            <h3 className="text-sm font-medium">{run.method.replaceAll("_", " ")}</h3>
                            <span className="flex items-center gap-1 whitespace-nowrap text-xs text-neutral-500"><Activity size={13} />{run.elapsed_ms} ms</span>
                          </div>
                          <ol className="space-y-3">
                            {run.results.map((result, index) => (
                              <li key={`${result.assembly}-${index}`} className="rounded-lg bg-neutral-50 p-3 text-sm dark:bg-neutral-950">
                                <div className="flex justify-between gap-3"><strong>{index + 1}. {result.scientific_name || result.organism_group}</strong><span>{(result.score * 100).toFixed(1)}</span></div>
                                <div className="mt-1 text-xs text-neutral-500">{result.assembly} · {result.disease || "No disease label"}</div>
                                <div className="mt-1 text-xs text-neutral-500">Evidence: {result.confidence_tier || "ungraded"} · {result.evidence_source || "source unavailable"}</div>
                                <div className="mt-2 flex flex-wrap gap-1">{result.matched_terms.map(term => <span key={term} className="rounded bg-emerald-100 px-1.5 py-0.5 text-xs text-emerald-800">{term}</span>)}</div>
                              </li>
                            ))}
                            {!run.results.length && <li className="text-sm text-neutral-500">No metadata matches. Expand the dataset or revise the description.</li>}
                          </ol>
                          <div className="mt-3 text-xs text-neutral-400">{run.rows_scanned.toLocaleString()} rows scanned</div>
                        </article>
                      ))}
                    </div>
                    <p className="text-xs text-neutral-500">Metadata associations prioritize where to investigate; they do not identify a cause or provide a diagnosis.</p>
                  </div>
                </div>
              ))}
              {loading && <div className="text-sm text-neutral-500 animate-pulse">Interpreting the sample and ranking candidates…</div>}
            </div>
          </div>

          <div className="border-t border-neutral-200 bg-white/95 px-5 py-4 backdrop-blur dark:border-neutral-800 dark:bg-neutral-950/95">
            <div className="mx-auto max-w-4xl">
              {error && <div role="alert" className="mb-3 rounded-xl bg-red-50 px-4 py-3 text-sm text-red-700">{error}</div>}
              {status !== "loading" && !session?.access && (
                <div role="alert" className="mb-3 rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900">
                  Your session is missing or expired. <Link href="/login" className="font-semibold underline">Sign in again</Link> to run experiments.
                </div>
              )}
              <div className="rounded-2xl border border-neutral-300 bg-white shadow-sm dark:border-neutral-700 dark:bg-neutral-900">
                <textarea value={query} onChange={event => setQuery(event.target.value)} rows={3}
                  onKeyDown={event => { if (event.key === "Enter" && !event.shiftKey) { event.preventDefault(); void submit() } }}
                  placeholder="Describe the sample, host, collection method, symptoms, exposure, and what you want to find…"
                  className="w-full resize-none bg-transparent px-4 pt-4 text-sm outline-none" />
                <details className="border-t border-neutral-100 px-4 py-2 text-xs text-neutral-500 dark:border-neutral-800">
                  <summary className="cursor-pointer">Optional structured overrides</summary>
                  <div className="mt-3 grid gap-2 md:grid-cols-2">
                    <input value={symptoms} onChange={event => setSymptoms(event.target.value)} placeholder="Symptoms, comma separated" className="rounded-lg border border-neutral-200 bg-transparent px-3 py-2 outline-none dark:border-neutral-700" />
                    <input value={context} onChange={event => setContext(event.target.value)} placeholder="Host, specimen, location, collection notes" className="rounded-lg border border-neutral-200 bg-transparent px-3 py-2 outline-none dark:border-neutral-700" />
                  </div>
                </details>
                <div className="flex items-center justify-between gap-3 border-t border-neutral-100 px-3 py-2 dark:border-neutral-800">
                  <label className="flex cursor-pointer items-center gap-2 rounded-lg px-2 py-1.5 text-xs text-neutral-500 hover:bg-neutral-100 dark:hover:bg-neutral-800">
                    <FileUp size={16} /><span className="max-w-56 truncate">{sample ? sample.name : "Attach FASTQ"}</span>
                    <input type="file" accept=".fastq,.fq,text/plain" className="hidden" onChange={event => setSample(event.target.files?.[0])} />
                  </label>
                  <button onClick={submit} disabled={!canRun || loading} title={!session?.access ? "Sign in to run" : methods.length === 0 ? "Select a method" : "Run experiment"}
                    className="flex h-9 w-9 items-center justify-center rounded-full bg-emerald-600 text-white disabled:cursor-not-allowed disabled:opacity-35">
                    <Search size={16} />
                  </button>
                </div>
              </div>
              <p className="mt-2 text-center text-xs text-neutral-400">Enter sends · Shift+Enter adds a line · FASTQ is inspected in memory and discarded</p>
            </div>
          </div>
        </section>

        <aside className="hidden overflow-y-auto bg-white p-5 dark:bg-neutral-900 lg:block">
          <div className="space-y-4">
            <div>
              <h2 className="text-sm font-medium">Experiment settings</h2>
              <p className="text-xs text-neutral-500">Select several to benchmark them together.</p>
            </div>
            {METHODS.map(method => (
              <label key={method.id} className="flex cursor-pointer gap-3 text-sm">
                <input type="checkbox" checked={methods.includes(method.id)} onChange={() => toggleMethod(method.id)} />
                <span><span className="block font-medium">{method.label}</span><span className="text-xs text-neutral-500">{method.detail}</span></span>
              </label>
            ))}
            <label className="flex cursor-pointer gap-3 border-t border-neutral-200 pt-4 text-sm dark:border-neutral-700">
              <input type="checkbox" checked={useLlm} onChange={() => setUseLlm(value => !value)} />
              <span><span className="block font-medium">Local language interpreter</span><span className="text-xs text-neutral-500">Llama 3.2 extracts structured metadata; no API key</span></span>
            </label>
            <label className="block text-xs font-medium text-neutral-500">Evidence dataset
              <select value={dataset} onChange={event => setDataset(event.target.value)} className="mt-1 w-full rounded-lg border border-neutral-200 bg-transparent p-2 text-sm dark:border-neutral-700">
                <option value="direct">Direct evidence only</option>
                <option value="comprehensive">Comprehensive + inferred</option>
                <option value="assemblies">Assembly summaries</option>
              </select>
            </label>
            <label className="block text-xs font-medium text-neutral-500">Dataset size
              <select value={rowLimit} onChange={event => setRowLimit(Number(event.target.value))} className="mt-1 w-full rounded-lg border border-neutral-200 bg-transparent p-2 text-sm dark:border-neutral-700">
                <option value={100}>First 100 rows</option>
                <option value={1000}>First 1,000 rows</option>
                <option value={0}>All rows</option>
              </select>
            </label>
          </div>
        </aside>
      </div>
    </main>
  )
}
