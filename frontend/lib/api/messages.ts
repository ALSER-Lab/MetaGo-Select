import { getSession } from "next-auth/react"
import { API_BASE_URL, parseApiResponse } from "./client"

export async function listMessages(
  conversationId: number,
  limit = 30,
  offset = 0
) {
  const session = await getSession()

  const res = await fetch(
    `${API_BASE_URL}/api/v1/messages/${conversationId}?limit=${limit}&offset=${offset}`,
    {
      headers: {
        Authorization: `Bearer ${session?.access}`
      }
    }
  )

  return parseApiResponse(res)
}
