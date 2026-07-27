export const API_BASE_URL =
  process.env.NEXT_PUBLIC_BACKEND_URL?.replace(/\/$/, "") ||
  "http://localhost:8000"

export class ApiError extends Error {
  constructor(
    message: string,
    public status: number,
    public code?: string
  ) {
    super(message)
    this.name = "ApiError"
  }
}

export async function parseApiResponse<T>(response: Response): Promise<T> {
  let body: {
    success?: boolean
    data?: T
    error?: { code?: string; message?: string }
  } = {}

  try {
    body = await response.json()
  } catch {
    // Preserve a useful HTTP error when the server returned no JSON.
  }

  if (!response.ok || body.success === false) {
    throw new ApiError(
      body.error?.message || `Request failed (${response.status})`,
      response.status,
      body.error?.code
    )
  }

  return body.data as T
}
