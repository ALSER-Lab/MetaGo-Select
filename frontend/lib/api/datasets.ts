import { getSession } from "next-auth/react"
import { API_BASE_URL, parseApiResponse } from "./client"

export type DatasetColumn = {
  id: number
  name: string
  data_type: string
  description: string
  semantic_status: "known" | "ambiguous" | "user_defined"
  question: string
  sample_values: string[]
}

export type DatasetProfile = {
  id: string
  name: string
  original_filename: string
  source_format: string
  row_count: number
  status: "profiling" | "needs_semantics" | "ready" | "failed"
  error_message: string
  columns: DatasetColumn[]
  latest_enrichment?: EnrichmentJob | null
}

export type BuiltInCatalog = {
  available: boolean
  name: string
  row_count: number
  columns: string[]
  description: string
}

export type EnrichmentJob = {
  id: string
  dataset_id: string
  status: "queued" | "running" | "complete" | "failed" | "reverted" | "canceled"
  progress: number
  current_stage: string
  packs: string[]
  completed_packs: string[]
  added_columns: string[]
  matched_rows: number
  error_message: string
  source_name: string
  source_sha256: string
  identifier_mappings: IdentifierMapping[]
  relationship_policy: "preferred" | "unique_only"
  dataset_name: string
  updated_at: string
}

export type EnrichmentCatalog = {
  identifier_columns: { id: number; name: string; suggested_identifiers: string[] }[]
  detected_identifier_types: string[]
  inferred_row_entity: string
  recommended_mappings: IdentifierMapping[]
  packs: { key: string; name: string; description: string; compatible: boolean; available: boolean; unavailable_reason: string; fields: string[]; source: string; provider: string; identifiers: string[]; cost: string }[]
}

export type IdentifierMapping = { column_id: number; column_name: string; identifier_type: string }

export type EnrichmentPreview = {
  total_rows: number
  matched_rows: number
  unmatched_rows: number
  unmatched_examples: string[]
  fields: string[]
  packs: string[]
  provider_coverage?: Record<string, number>
  conflicting_rows: number
}

async function authHeaders() {
  const session = await getSession()
  return { Authorization: `Bearer ${session?.access}` }
}

export async function listDatasets() {
  const response = await fetch(`${API_BASE_URL}/api/v1/datasets/`, { headers: await authHeaders() })
  return parseApiResponse<DatasetProfile[]>(response)
}

export async function getBuiltInCatalog() {
  const response = await fetch(`${API_BASE_URL}/api/v1/datasets/built-in`, { headers: await authHeaders() })
  return parseApiResponse<BuiltInCatalog>(response)
}

export async function uploadDataset(name: string, file: File) {
  const form = new FormData()
  form.append("name", name)
  form.append("file", file)
  const response = await fetch(`${API_BASE_URL}/api/v1/datasets/upload`, {
    method: "POST", headers: await authHeaders(), body: form
  })
  return parseApiResponse<DatasetProfile>(response)
}

export async function defineColumn(datasetId: string, columnId: number, description: string) {
  const response = await fetch(`${API_BASE_URL}/api/v1/datasets/${datasetId}/columns/${columnId}/definition`, {
    method: "PUT",
    headers: { ...(await authHeaders()), "Content-Type": "application/json" },
    body: JSON.stringify({ description })
  })
  return parseApiResponse<DatasetProfile>(response)
}

export async function bindDataset(datasetId: string, conversationId: number) {
  const response = await fetch(`${API_BASE_URL}/api/v1/datasets/${datasetId}/bind`, {
    method: "POST",
    headers: { ...(await authHeaders()), "Content-Type": "application/json" },
    body: JSON.stringify({ conversation_id: conversationId })
  })
  return parseApiResponse(response)
}

export async function deleteDataset(datasetId: string) {
  const response = await fetch(`${API_BASE_URL}/api/v1/datasets/${datasetId}`, {
    method: "DELETE", headers: await authHeaders()
  })
  await parseApiResponse(response)
}

export async function getEnrichmentCatalog(datasetId: string) {
  const response = await fetch(`${API_BASE_URL}/api/v1/datasets/${datasetId}/enrichment/catalog`, { headers: await authHeaders() })
  return parseApiResponse<EnrichmentCatalog>(response)
}

export async function startEnrichment(datasetId: string, identifierMappings: IdentifierMapping[], packs: string[], relationshipPolicy: "preferred" | "unique_only") {
  const response = await fetch(`${API_BASE_URL}/api/v1/datasets/${datasetId}/enrichment/jobs`, {
    method: "POST",
    headers: { ...(await authHeaders()), "Content-Type": "application/json" },
    body: JSON.stringify({ identifier_mappings: identifierMappings, packs, relationship_policy: relationshipPolicy })
  })
  return parseApiResponse<EnrichmentJob>(response)
}

export async function previewEnrichment(datasetId: string, identifierMappings: IdentifierMapping[], packs: string[], relationshipPolicy: "preferred" | "unique_only") {
  const response = await fetch(`${API_BASE_URL}/api/v1/datasets/${datasetId}/enrichment/preview`, {
    method: "POST",
    headers: { ...(await authHeaders()), "Content-Type": "application/json" },
    body: JSON.stringify({ identifier_mappings: identifierMappings, packs, relationship_policy: relationshipPolicy })
  })
  return parseApiResponse<EnrichmentPreview>(response)
}

export async function removeEnrichment(datasetId: string) {
  const response = await fetch(`${API_BASE_URL}/api/v1/datasets/${datasetId}/enrichment`, { method: "DELETE", headers: await authHeaders() })
  return parseApiResponse<{ removed_columns: string[] }>(response)
}

export async function advanceEnrichment(datasetId: string, jobId: string) {
  const response = await fetch(`${API_BASE_URL}/api/v1/datasets/${datasetId}/enrichment/jobs/${jobId}/advance`, {
    method: "POST", headers: await authHeaders()
  })
  return parseApiResponse<EnrichmentJob>(response)
}

export async function getEnrichmentJob(datasetId: string, jobId: string) {
  const response = await fetch(`${API_BASE_URL}/api/v1/datasets/${datasetId}/enrichment/jobs/${jobId}`, { headers: await authHeaders() })
  return parseApiResponse<EnrichmentJob>(response)
}

export async function cancelEnrichment(datasetId: string, jobId: string) {
  const response = await fetch(`${API_BASE_URL}/api/v1/datasets/${datasetId}/enrichment/jobs/${jobId}/cancel`, { method: "POST", headers: await authHeaders() })
  return parseApiResponse<EnrichmentJob>(response)
}

export async function retryEnrichment(datasetId: string, jobId: string) {
  const response = await fetch(`${API_BASE_URL}/api/v1/datasets/${datasetId}/enrichment/jobs/${jobId}/retry`, { method: "POST", headers: await authHeaders() })
  return parseApiResponse<EnrichmentJob>(response)
}

export async function listEnrichmentJobs() {
  const response = await fetch(`${API_BASE_URL}/api/v1/datasets/jobs/enrichment`, { headers: await authHeaders() })
  return parseApiResponse<EnrichmentJob[]>(response)
}
