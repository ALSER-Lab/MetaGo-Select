"use client"

import { useState, useEffect } from "react"
import { useSession } from "next-auth/react"
import { v4 as uuid } from "uuid"

type Role = "user" | "assistant"

interface Message {
  id: string
  role: Role
  content: string
}

export function useChat(conversationId?: number) {

  const { data: session } = useSession()

  const [messages, setMessages] = useState<Message[]>([])
  const [isLoading, setIsLoading] = useState(false)

  // LOAD PREVIOUS MESSAGES
  useEffect(() => {

    if (!conversationId) return
    if (!session?.access) return

    const loadMessages = async () => {

      try {

        const res = await fetch(
          `${process.env.NEXT_PUBLIC_BACKEND_URL}/api/v1/messages/${conversationId}`,
          {
            headers: {
              Authorization: `Bearer ${session.access}`
            }
          }
        )

        const data = await res.json()

        if (!data.success) {
          console.error("Failed loading messages")
          return
        }

        const formatted = data.data.messages.map((m: any) => ({
          id: String(m.id),
          role: m.role,
          content: m.content
        }))

        setMessages(formatted)

      } catch (err) {
        console.error("Load messages error →", err)
      }
    }

    loadMessages()

  }, [conversationId, session])



  const sendMessage = async (content: string) => {

    if (!content.trim()) {
      console.warn("Message empty")
      return
    }

    if (!session?.access) {
      console.error("No access token")
      return
    }

    if (!conversationId) {
      console.error("Conversation ID missing", conversationId)
      return
    }

    const userMessage: Message = {
      id: uuid(),
      role: "user",
      content
    }

    setMessages(prev => [...prev, userMessage])
    setIsLoading(true)

    const payload = {
      conversation_id: conversationId,
      message: content
    }

    console.log("Sending payload →", payload)

    try {

      const res = await fetch(
        `${process.env.NEXT_PUBLIC_BACKEND_URL}/api/v1/chat/send`,
        {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            Authorization: `Bearer ${session.access}`
          },
          body: JSON.stringify(payload)
        }
      )

      const data = await res.json()

      if (!res.ok) {
        throw new Error(data?.error?.message || "Chat failed")
      }

      const assistantContent =
        data?.data?.assistant_message?.content ?? "Error"

      const aiMessage: Message = {
        id: uuid(),
        role: "assistant",
        content: assistantContent
      }

      setMessages(prev => [...prev, aiMessage])

    } catch (error) {
      console.error("Chat error →", error)
    } finally {
      setIsLoading(false)
    }
  }

  return {
    messages,
    sendMessage,
    isLoading
  }
}