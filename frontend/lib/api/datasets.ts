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
}

async function authHeaders() {
  const session = await getSession()
  return { Authorization: `Bearer ${session?.access}` }
}

export async function listDatasets() {
  const response = await fetch(`${API_BASE_URL}/api/v1/datasets/`, { headers: await authHeaders() })
  return parseApiResponse<DatasetProfile[]>(response)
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
