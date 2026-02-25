"use client"

import { useState } from "react"
import { useSession } from "next-auth/react"
import { v4 as uuid } from "uuid"

type Role = "user" | "assistant"

interface Message {
  id: string
  role: Role
  content: string
}

export function useChat() {
  const { data: session } = useSession()
  const [messages, setMessages] = useState<Message[]>([])
  const [isLoading, setIsLoading] = useState(false)

  const sendMessage = async (content: string) => {
    if (!content.trim()) return
    if (!session?.access) return

    const userMessage: Message = {
      id: uuid(),
      role: "user",
      content,
    }

    setMessages(prev => [...prev, userMessage])
    setIsLoading(true)

    try {
      const res = await fetch(
        `${process.env.NEXT_PUBLIC_BACKEND_URL}/api/chat`,
        {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            Authorization: `Bearer ${session.access}`,
          },
          body: JSON.stringify({ message: content }),
        }
      )

      if (!res.ok) throw new Error("Chat failed")

      const data = await res.json()

      const aiMessage: Message = {
        id: uuid(),
        role: "assistant",
        content: data.response,
      }

      setMessages(prev => [...prev, aiMessage])
    } catch (error) {
      console.error(error)
    } finally {
      setIsLoading(false)
    }
  }

  return {
    messages,
    sendMessage,
    isLoading,
  }
}