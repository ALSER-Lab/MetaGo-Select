"use client"

import { useEffect, useState } from "react"
import { FlaskConical, LoaderCircle, ShieldCheck, RotateCcw, Settings2 } from "lucide-react"
import {
  cancelEnrichment, getEnrichmentCatalog, getEnrichmentJob, previewEnrichment, removeEnrichment, retryEnrichment, startEnrichment,
  type DatasetProfile, type EnrichmentCatalog, type EnrichmentJob, type EnrichmentPreview
} from "@/lib/api/datasets"
import type { IdentifierMapping } from "@/lib/api/datasets"

export default function EnrichmentPanel({ dataset, onComplete }: { dataset: DatasetProfile; onComplete: () => void }) {
  const [catalog, setCatalog] = useState<EnrichmentCatalog | null>(null)
  const [mappings, setMappings] = useState<IdentifierMapping[]>([])
  const [selected, setSelected] = useState<string[]>([])
  const [job, setJob] = useState<EnrichmentJob | null>(dataset.latest_enrichment ?? null)
  const [error, setError] = useState("")
  const [preview, setPreview] = useState<EnrichmentPreview | null>(null)
  const [advanced, setAdvanced] = useState(false)
  const [previewing, setPreviewing] = useState(false)
  const [relationshipPolicy, setRelationshipPolicy] = useState<"preferred" | "unique_only">("preferred")

  useEffect(() => {
    getEnrichmentCatalog(dataset.id).then(data => {
      setCatalog(data)
      setMappings(data.recommended_mappings)
      setSelected(data.packs.filter(pack => pack.compatible && pack.available).map(pack => pack.key))
    }).catch(err => setError(err.message))
  }, [dataset.id])

  async function run() {
    if (!mappings.length || !selected.length || !preview) return
    setError("")
    try {
      let current = await startEnrichment(dataset.id, mappings, selected, relationshipPolicy)
      setJob(current)
      while (current.status === "queued" || current.status === "running") {
        await new Promise(resolve => setTimeout(resolve, 750))
        current = await getEnrichmentJob(dataset.id, current.id)
        setJob(current)
      }
      if (current.status === "complete") onComplete()
      if (current.status === "failed") setError(current.error_message)
    } catch (err) { setError(err instanceof Error ? err.message : "Enrichment failed") }
  }

  function updateMapping(index: number, changes: Partial<IdentifierMapping>) {
    setMappings(current => current.map((mapping, itemIndex) => itemIndex === index ? { ...mapping, ...changes } : mapping))
    setPreview(null)
  }

  function addMapping() {
    const used = new Set(mappings.map(mapping => mapping.column_id))
    const column = catalog?.identifier_columns.find(item => !used.has(item.id) && item.suggested_identifiers.length)
      ?? catalog?.identifier_columns.find(item => !used.has(item.id))
    if (!column) return
    setMappings(current => [...current, {
      column_id: column.id,
      column_name: column.name,
      identifier_type: column.suggested_identifiers[0] ?? "assembly_accession",
    }])
    setPreview(null)
  }

  function moveMapping(index: number, direction: -1 | 1) {
    setMappings(current => {
      const next = [...current]
      const destination = index + direction
      if (destination < 0 || destination >= next.length) return current
      ;[next[index], next[destination]] = [next[destination], next[index]]
      return next
    })
    setPreview(null)
  }

  async function checkCoverage() {
    if (!mappings.length || !selected.length) return
    setPreviewing(true); setError("")
    try { setPreview(await previewEnrichment(dataset.id, mappings, selected, relationshipPolicy)) }
    catch (err) { setError(err instanceof Error ? err.message : "Could not preview enrichment") }
    finally { setPreviewing(false) }
  }

  async function undo() {
    if (!window.confirm("Remove all enrichment columns from this dataset? Original uploaded columns will remain.")) return
    try { await removeEnrichment(dataset.id); setJob(null); setPreview(null); onComplete() }
    catch (err) { setError(err instanceof Error ? err.message : "Could not remove enrichment") }
  }

  async function cancel() {
    if (!job) return
    try { setJob(await cancelEnrichment(dataset.id, job.id)) }
    catch (err) { setError(err instanceof Error ? err.message : "Could not cancel enrichment") }
  }

  async function retry() {
    if (!job) return
    try { setJob(await retryEnrichment(dataset.id, job.id)) }
    catch (err) { setError(err instanceof Error ? err.message : "Could not retry enrichment") }
  }

  if (!catalog) return <div className="mt-4 text-xs text-neutral-500">Loading compatible enrichment packs…</div>
  const running = job?.status === "queued" || job?.status === "running"
  const mappedTypes = new Set(mappings.map(mapping => mapping.identifier_type))
  const hasOneToManyIdentifier = mappings.some(mapping => ["biosample_accession", "bioproject_accession", "sra_run_accession"].includes(mapping.identifier_type))

  return <div className="mt-4 rounded-xl border border-violet-200 bg-violet-50/60 p-4 dark:border-violet-900 dark:bg-violet-950/20">
    <div className="flex items-center gap-2 font-semibold"><FlaskConical size={16} /> Enrichment packs</div>
    <p className="mt-1 text-xs text-neutral-500">1. Choose information · 2. Preview coverage · 3. Apply. Original fields are never changed.</p>
    <div className="mt-3 rounded-lg border bg-white p-3 text-xs dark:border-neutral-800 dark:bg-neutral-900"><div className="flex justify-between gap-2"><span>Rows appear to describe <strong>{catalog.inferred_row_entity}</strong>. Confirmed identifiers are tried in this order:</span><button type="button" onClick={() => setAdvanced(value => !value)} className="flex shrink-0 items-center gap-1 text-violet-700"><Settings2 size={13} />Change mappings</button></div><div className="mt-2 space-y-1">{mappings.map((mapping, index) => <div key={`${mapping.column_id}-${mapping.identifier_type}`} className="flex items-center gap-2 rounded bg-neutral-50 px-2 py-1 dark:bg-neutral-950"><span className="w-14 text-[10px] font-semibold uppercase text-neutral-400">{index === 0 ? "Primary" : `Fallback ${index}`}</span><span>Match <strong>{mapping.column_name}</strong> as <strong>{mapping.identifier_type.replaceAll("_", " ")}</strong></span><span className="ml-auto flex gap-1"><button disabled={index === 0} type="button" title="Move earlier" onClick={() => moveMapping(index, -1)} className="px-1 disabled:opacity-25">↑</button><button disabled={index === mappings.length - 1} type="button" title="Move later" onClick={() => moveMapping(index, 1)} className="px-1 disabled:opacity-25">↓</button><button type="button" onClick={() => { setMappings(current => current.filter((_, itemIndex) => itemIndex !== index)); setPreview(null) }} className="text-red-500">Remove</button></span></div>)}{!mappings.length && <span className="text-amber-700">No identifiers confirmed. Open Change mappings.</span>}</div></div>
    {(advanced || !mappings.length) && <div className="mt-3 space-y-2">
      {mappings.map((mapping, index) => <div key={`editor-${index}`} className="grid gap-2 sm:grid-cols-2">
        <label className="text-xs">{index === 0 ? "Primary" : `Fallback ${index}`} identifier column<select value={mapping.column_id} onChange={event => { const column = catalog.identifier_columns.find(item => item.id === Number(event.target.value)); if (column) updateMapping(index, { column_id: column.id, column_name: column.name, identifier_type: column.suggested_identifiers[0] ?? mapping.identifier_type }) }} className="mt-1 w-full rounded-lg border bg-white p-2 dark:border-neutral-700 dark:bg-neutral-900">
          {catalog.identifier_columns.map(column => <option key={column.id} value={column.id}>{column.name}{column.suggested_identifiers.length ? " (detected)" : ""}</option>)}
        </select></label>
        <label className="text-xs">Identifier meaning<select value={mapping.identifier_type} onChange={event => updateMapping(index, { identifier_type: event.target.value })} className="mt-1 w-full rounded-lg border bg-white p-2 dark:border-neutral-700 dark:bg-neutral-900">
          <option value="assembly_accession">NCBI assembly accession (GCA/GCF)</option><option value="tax_id">NCBI species TaxID</option><option value="biosample_accession">NCBI BioSample accession (SAMN/SAMEA/SAMD)</option><option value="bioproject_accession">NCBI BioProject accession (PRJNA/PRJEB/PRJDB)</option><option value="sra_run_accession">SRA run accession (SRR/ERR/DRR)</option>
        </select></label>
      </div>)}
      <button type="button" onClick={addMapping} disabled={mappings.length >= catalog.identifier_columns.length} className="w-full rounded-lg border border-violet-300 px-3 py-2 text-xs text-violet-700 disabled:opacity-40">Add another identifier column</button>
    </div>}
    {!catalog.detected_identifier_types.length && <p className="mt-2 rounded-lg bg-amber-50 p-2 text-xs text-amber-800 dark:bg-amber-950/30 dark:text-amber-200">No identifier was confidently detected. Choose a column and tell MetaGo whether it contains assembly accessions or TaxIDs.</p>}
    {hasOneToManyIdentifier && <p className="mt-2 rounded-lg bg-blue-50 p-2 text-xs text-blue-900 dark:bg-blue-950/30 dark:text-blue-100"><strong>One-to-many relationship:</strong> a BioSample, BioProject, or SRA run can link to several assemblies. MetaGo keeps the original row, stores every resolved accession, and fills scalar metadata from a deterministic preferred assembly (reference/RefSeq, current status, then assembly completeness).</p>}
    {hasOneToManyIdentifier && <label className="mt-2 block text-xs">When an identifier links to several assemblies<select value={relationshipPolicy} onChange={event => { setRelationshipPolicy(event.target.value as "preferred" | "unique_only"); setPreview(null) }} className="mt-1 w-full rounded-lg border bg-white p-2 dark:border-neutral-700 dark:bg-neutral-900"><option value="preferred">Keep all accession IDs and use the preferred assembly for scalar fields</option><option value="unique_only">Enrich only identifiers that resolve to exactly one assembly</option></select></label>}
    <div className="mt-3 flex items-center justify-between text-xs"><strong>Information to add</strong><span className="flex gap-2"><button type="button" onClick={() => { setSelected(catalog.packs.filter(pack => pack.available && pack.identifiers.some(identifier => mappedTypes.has(identifier))).map(pack => pack.key)); setPreview(null) }} className="text-violet-700">Select all compatible</button><button type="button" onClick={() => { setSelected([]); setPreview(null) }} className="text-neutral-500">Clear</button></span></div>
    <div className="mt-2 grid gap-2 md:grid-cols-2">
      {catalog.packs.map(pack => { const compatible = pack.available && pack.identifiers.some(identifier => mappedTypes.has(identifier)); return <label key={pack.key} className={`flex gap-2 rounded-lg border bg-white p-3 text-xs dark:border-neutral-800 dark:bg-neutral-900 ${compatible ? "" : "opacity-45"}`}>
        <input type="checkbox" disabled={!compatible} checked={selected.includes(pack.key)} onChange={() => { setSelected(value => value.includes(pack.key) ? value.filter(key => key !== pack.key) : [...value, pack.key]); setPreview(null) }} />
        <span><strong>{pack.name}</strong>{pack.provider === "ncbi_datasets_v2" && <span className="ml-1 rounded bg-green-100 px-1.5 py-0.5 text-[9px] uppercase text-green-800">Live</span>}{pack.provider.endsWith("_snapshot") && <span className="ml-1 rounded bg-blue-100 px-1.5 py-0.5 text-[9px] uppercase text-blue-800">Versioned snapshot</span>}<span className="mt-0.5 block text-neutral-500">{pack.description}</span><span className="mt-1 block text-[10px] text-violet-600">{pack.source} · {pack.cost} · {pack.fields.length} fields</span>{!pack.available && <span className="mt-1 block text-[10px] font-medium text-amber-700">Unavailable: {pack.unavailable_reason}</span>}</span>
      </label>})}
    </div>
    {preview && <div className="mt-3 rounded-lg border border-blue-200 bg-blue-50 p-3 text-xs text-blue-950 dark:border-blue-900 dark:bg-blue-950/40 dark:text-blue-100"><strong>Coverage preview</strong><p className="mt-1">{preview.matched_rows.toLocaleString()} of {preview.total_rows.toLocaleString()} rows match ({preview.total_rows ? Math.round(preview.matched_rows / preview.total_rows * 100) : 0}%). {preview.fields.length} fields will be added.</p>{preview.provider_coverage && <p className="mt-1 opacity-70">By identifier: {Object.entries(preview.provider_coverage).map(([name, count]) => `${name}: ${count.toLocaleString()}`).join(" · ")}</p>}{preview.conflicting_rows > 0 && <p className="mt-1 font-semibold text-red-700">Warning: {preview.conflicting_rows.toLocaleString()} rows contain identifiers that disagree.</p>}{preview.unmatched_examples.length > 0 && <p className="mt-1 opacity-70">Example unmatched IDs: {preview.unmatched_examples.join(", ")}</p>}</div>}
    {job && <div className="mt-3">
      <div className="mb-1 flex justify-between text-xs"><span>{job.current_stage}</span><span>{job.progress}%</span></div>
      <div className="h-2 overflow-hidden rounded-full bg-violet-100 dark:bg-violet-950"><div className="h-full bg-violet-600 transition-all" style={{ width: `${job.progress}%` }} /></div>
      {job.status === "complete" && <p className="mt-2 flex items-center gap-1 text-xs text-green-700"><ShieldCheck size={13} />Matched {job.matched_rows.toLocaleString()} rows and added {job.added_columns.length} documented columns.</p>}
      {job.status === "failed" && <p className="mt-2 text-xs text-red-700">{job.error_message || "Enrichment failed."}</p>}
      {job.status === "canceled" && <p className="mt-2 text-xs text-amber-700">Canceled. Completed packs remain recorded and the job can be resumed.</p>}
    </div>}
    {error && <p className="mt-2 text-xs text-red-600">{error}</p>}
    <div className="mt-3 flex flex-wrap gap-2"><button disabled={!mappings.length || !selected.length || running || previewing} onClick={checkCoverage} className="flex items-center gap-2 rounded-lg border border-violet-300 px-3 py-2 text-xs font-medium text-violet-700 disabled:opacity-50">{previewing && <LoaderCircle size={14} className="animate-spin" />}{job?.status === "complete" ? "Preview refresh" : "Preview matches"}</button>
    <button disabled={!preview || running} onClick={run} className="flex items-center gap-2 rounded-lg bg-violet-700 px-3 py-2 text-xs font-medium text-white disabled:opacity-50">{running && <LoaderCircle size={14} className="animate-spin" />}{running ? "Enriching…" : job?.status === "complete" ? "Refresh enrichment" : "Apply enrichment"}</button>
    {running && <button onClick={cancel} className="rounded-lg border border-amber-300 px-3 py-2 text-xs text-amber-800">Cancel</button>}
    {(job?.status === "failed" || job?.status === "canceled") && <button onClick={retry} className="rounded-lg border border-violet-300 px-3 py-2 text-xs text-violet-700">Retry job</button>}
    {job?.status === "complete" && <button onClick={undo} className="flex items-center gap-1 rounded-lg border border-red-200 px-3 py-2 text-xs text-red-700"><RotateCcw size={13} />Remove enrichment</button>}</div>
  </div>
}
