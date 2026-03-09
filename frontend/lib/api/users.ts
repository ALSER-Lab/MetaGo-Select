import { getSession } from "next-auth/react"

const BASE = process.env.NEXT_PUBLIC_BACKEND_URL

export async function getCurrentUser() {
  const session = await getSession()

  const res = await fetch(`${BASE}/api/v1/users/me`, {
    headers: {
      Authorization: `Bearer ${session?.access}`
    }
  })

  if (!res.ok) {
    throw new Error("Failed to fetch user")
  }

  const json = await res.json()

  return json.data
}