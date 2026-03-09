import { getSession } from "next-auth/react"

const BASE = process.env.NEXT_PUBLIC_BACKEND_URL

export async function listMessages(
  conversationId: number,
  limit = 30,
  offset = 0
) {
  const session = await getSession()

  const res = await fetch(
    `${BASE}/api/v1/messages/${conversationId}?limit=${limit}&offset=${offset}`,
    {
      headers: {
        Authorization: `Bearer ${session?.access}`
      }
    }
  )

  if (!res.ok) {
    throw new Error("Failed to fetch messages")
  }

  const json = await res.json()

  return json.data
}