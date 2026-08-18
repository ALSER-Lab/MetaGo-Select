import { getSession } from "next-auth/react"
import { API_BASE_URL, parseApiResponse } from "./client"

export interface Conversation {
  id: number
  title: string
  archived: boolean
  created_at?: string
  updated_at?: string
}

export async function listConversations() {
  const session = await getSession()

  const res = await fetch(`${API_BASE_URL}/api/v1/conversations/`, {
    headers: {
      Authorization: `Bearer ${session?.access}`
    }
  })

  return parseApiResponse<Conversation[]>(res)
}

export async function createConversation(title: string) {
  const session = await getSession()

  const res = await fetch(`${API_BASE_URL}/api/v1/conversations/`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${session?.access}`
    },
    body: JSON.stringify({ title })
  })

  return parseApiResponse<Conversation>(res)
}

export async function updateConversation(id: number, title: string) {
  const session = await getSession()

  const res = await fetch(`${API_BASE_URL}/api/v1/conversations/${id}`, {
    method: "PATCH",
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${session?.access}`
    },
    body: JSON.stringify({ title })
  })

  return parseApiResponse<Conversation>(res)
}

export async function deleteConversation(id: number) {
  const session = await getSession()

  const res = await fetch(`${API_BASE_URL}/api/v1/conversations/${id}`, {
    method: "DELETE",
    headers: {
      Authorization: `Bearer ${session?.access}`
    }
  })

  await parseApiResponse(res)
  return true
}
