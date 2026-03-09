"use client"

import { useEffect, useRef } from "react"
import { useChat } from "@/hooks/useChat"
import MessageBubble from "./MessageBubble"
import ChatInput from "./ChatInput"

export default function ChatContainer({
  conversationId
}: {
  conversationId?: number
}) {

  const { messages, sendMessage, isLoading } = useChat(conversationId)

  const scrollRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (scrollRef.current) {
      scrollRef.current.scrollTo({
        top: scrollRef.current.scrollHeight,
        behavior: "smooth"
      })
    }
  }, [messages])

  return (
    <div className="flex flex-col flex-1 relative">

      {/* Messages */}
      <div
        ref={scrollRef}
        className="flex-1 overflow-y-auto px-6 pt-10 pb-40"
      >
        <div className="max-w-3xl mx-auto space-y-8">

          {messages.length === 0 && (
            <div className="flex flex-col items-center justify-center text-neutral-500 dark:text-neutral-400 mt-32 space-y-2">
              <h2 className="text-lg font-medium">
                Start a conversation
              </h2>
              <p className="text-sm">
                Ask MetaGo anything
              </p>
            </div>
          )}

          {messages.map(msg => (
            <MessageBubble key={msg.id} message={msg} />
          ))}

        </div>
      </div>

      {/* Floating input */}
      <div className="absolute bottom-6 left-0 right-0 px-6">
        <div className="max-w-3xl mx-auto">
          <div className="px-4 py-3 rounded-xl border border-neutral-200 dark:border-neutral-800 bg-white dark:bg-neutral-900">

            <ChatInput
              onSend={sendMessage}
            />

          </div>
        </div>
      </div>

    </div>
  )
}