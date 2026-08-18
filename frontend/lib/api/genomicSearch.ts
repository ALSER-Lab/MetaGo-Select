import { API_BASE_URL, parseApiResponse } from "./client"

export type SearchMethod = "token_overlap" | "weighted_fields" | "fuzzy_text"

export interface SearchResult {
  assembly: string
  scientific_name: string
  organism_group: string
  disease: string
  symptom: string
  confidence_tier: string
  evidence_source: string
  score: number
  matched_terms: string[]
}

export interface SearchRun {
  method: SearchMethod
  elapsed_ms: number
  rows_scanned: number
  results: SearchResult[]
}

export interface SearchResponse {
  query: string
  ranking_query: string
  interpretation: null | {
    host: string | null
    specimen_type: string | null
    symptoms: string[]
    collection_context: string[]
    suspected_categories: string[]
    key_terms: string[]
    uncertainties: string[]
  }
  interpretation_error: string | null
  interpreter: string | null
  dataset: string
  runs: SearchRun[]
  sample: null | {
    name: string
    bytes: number
    format: string
    reads_inspected: number
    mean_read_length: number | null
    retained: boolean
    sequence_used_for_ranking: boolean
  }
  research_use_only: boolean
  limitations: string[]
}

export async function runGenomicSearch(
  token: string,
  input: {
    query: string
    symptoms: string
    specimenContext: string
    methods: SearchMethod[]
    dataset: string
    rowLimit: number
    sample?: File
    useLlm: boolean
  }
): Promise<SearchResponse> {
  const form = new FormData()
  form.set("query", input.query)
  form.set("symptoms", input.symptoms)
  form.set("specimen_context", input.specimenContext)
  form.set("methods", input.methods.join(","))
  form.set("dataset", input.dataset)
  form.set("row_limit", String(input.rowLimit))
  form.set("result_limit", "10")
  form.set("use_llm", String(input.useLlm))
  if (input.sample) form.set("sample", input.sample)

  const response = await fetch(`${API_BASE_URL}/api/v1/genomic-search/run`, {
    method: "POST",
    headers: { Authorization: `Bearer ${token}` },
    body: form,
  })
  return parseApiResponse<SearchResponse>(response)
}
