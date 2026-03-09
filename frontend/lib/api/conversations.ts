import { getSession } from "next-auth/react"

const BASE = process.env.NEXT_PUBLIC_BACKEND_URL

export async function listConversations() {
  const session = await getSession()

  const res = await fetch(`${BASE}/api/v1/conversations/`, {
    headers: {
      Authorization: `Bearer ${session?.access}`
    }
  })

  if (!res.ok) {
    throw new Error("Failed to fetch conversations")
  }

  const json = await res.json()

  return json.data
}

export async function createConversation(title: string) {
  const session = await getSession()

  const res = await fetch(`${BASE}/api/v1/conversations/`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${session?.access}`
    },
    body: JSON.stringify({ title })
  })

  if (!res.ok) {
    throw new Error("Failed to create conversation")
  }

  const json = await res.json()

  return json.data
}

export async function updateConversation(id: number, title: string) {
  const session = await getSession()

  const res = await fetch(`${BASE}/api/v1/conversations/${id}`, {
    method: "PATCH",
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${session?.access}`
    },
    body: JSON.stringify({ title })
  })

  if (!res.ok) {
    throw new Error("Failed to update conversation")
  }

  const json = await res.json()

  return json.data
}

export async function deleteConversation(id: number) {
  const session = await getSession()

  const res = await fetch(`${BASE}/api/v1/conversations/${id}`, {
    method: "DELETE",
    headers: {
      Authorization: `Bearer ${session?.access}`
    }
  })

  if (!res.ok) {
    throw new Error("Failed to delete conversation")
  }

  return true
}