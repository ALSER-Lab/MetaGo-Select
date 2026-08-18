import { getSession } from "next-auth/react"
import { API_BASE_URL, parseApiResponse } from "./client"

export async function getCurrentUser() {
  const session = await getSession()

  const res = await fetch(`${API_BASE_URL}/api/v1/users/me`, {
    headers: {
      Authorization: `Bearer ${session?.access}`
    }
  })

  return parseApiResponse<{ name?: string; email?: string }>(res)
}
