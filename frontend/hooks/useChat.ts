"use client"

import { useState, useEffect } from "react"
import { useSession } from "next-auth/react"
import { v4 as uuid } from "uuid"
import { API_BASE_URL, ApiError, parseApiResponse } from "@/lib/api/client"
import { Message } from "@/types/chat"

export function useChat(conversationId?: number) {

  const { data: session } = useSession()

  const [messages, setMessages] = useState<Message[]>([])
  const [isLoading, setIsLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [isHistoryLoading, setIsHistoryLoading] = useState(false)

  // LOAD PREVIOUS MESSAGES
  useEffect(() => {

    if (!conversationId) return
    if (!session?.access) return

    const loadMessages = async () => {

      try {
        setIsHistoryLoading(true)
        setError(null)

        const res = await fetch(
          `${API_BASE_URL}/api/v1/messages/${conversationId}`,
          {
            headers: {
              Authorization: `Bearer ${session.access}`
            }
          }
        )

        const data = await parseApiResponse<{
          messages: Array<{ id: number; role: Message["role"]; content: string }>
        }>(res)
        const formatted = data.messages.map((m) => ({
          id: String(m.id),
          role: m.role,
          content: m.content
        }))

        setMessages(formatted)

      } catch (err) {
        setError(err instanceof Error ? err.message : "Could not load messages")
      } finally {
        setIsHistoryLoading(false)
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
    setError(null)

    const payload = {
      conversation_id: conversationId,
      message: content
    }

    console.log("Sending payload →", payload)

    try {

      const res = await fetch(
        `${API_BASE_URL}/api/v1/chat/stream`,
        {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            Authorization: `Bearer ${session.access}`
          },
          body: JSON.stringify(payload)
        }
      )

      if (!res.ok) {
        await parseApiResponse(res)
      }

      const aiMessage: Message = {
        id: uuid(),
        role: "assistant",
        content: ""
      }
      setMessages(prev => [...prev, aiMessage])
      if (!res.body) throw new ApiError("Streaming is unavailable", 500)

      const reader = res.body.getReader()
      const decoder = new TextDecoder()
      let buffer = ""

      while (true) {
        const { value, done } = await reader.read()
        buffer += decoder.decode(value, { stream: !done })
        const lines = buffer.split("\n")
        buffer = lines.pop() ?? ""

        for (const line of lines) {
          if (!line.trim()) continue
          const event = JSON.parse(line) as {
            type: "delta" | "done" | "error"
            content?: string
            message?: string
          }
          if (event.type === "error") {
            throw new Error(event.message || "Chat failed")
          }
          if (event.type === "delta" && event.content) {
            setMessages(prev =>
              prev.map(message =>
                message.id === aiMessage.id
                  ? { ...message, content: message.content + event.content }
                  : message
              )
            )
          }
        }
        if (done) break
      }

    } catch (error) {
      setMessages(prev => prev.filter(message => message.content !== ""))
      setError(error instanceof Error ? error.message : "Chat failed")
    } finally {
      setIsLoading(false)
    }
  }

  return {
    messages,
    sendMessage,
    isLoading,
    isHistoryLoading,
    error,
    clearError: () => setError(null)
  }
}
