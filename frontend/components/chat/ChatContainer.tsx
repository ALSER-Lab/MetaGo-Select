"use client"

import { useEffect, useRef } from "react"
import { useChat } from "@/hooks/useChat"
import MessageBubble from "./MessageBubble"
import ChatInput from "./ChatInput"
import FilterStatus from "./FilterStatus"

export default function ChatContainer({
  conversationId
}: {
  conversationId?: number
}) {

  const {
    messages,
    sendMessage,
    isLoading,
    isHistoryLoading,
    error,
    clearError
  } = useChat(conversationId)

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
      {conversationId && (
        <FilterStatus
          conversationId={conversationId}
          revision={messages.length}
          disabled={isLoading}
          onModeChange={(mode) => sendMessage(`Switch to ${mode} evidence.`)}
        />
      )}

      {/* Messages */}
      <div
        ref={scrollRef}
        className="flex-1 overflow-y-auto px-6 pt-10 pb-40"
      >
        <div className="max-w-3xl mx-auto space-y-8">

          {isHistoryLoading && (
            <div className="text-center text-sm text-neutral-500">
              Loading conversation…
            </div>
          )}

          {!isHistoryLoading && messages.length === 0 && (
            <div className="flex flex-col items-center justify-center text-neutral-500 dark:text-neutral-400 mt-32 space-y-2">
              <h2 className="text-lg font-medium text-neutral-900 dark:text-white">
                Explore genome metadata
              </h2>
              <p className="text-sm">
                Describe the organisms, symptoms, evidence level, or assembly quality you need.
              </p>
              <div className="mt-5 grid max-w-2xl gap-2 text-left text-xs sm:grid-cols-2">
                {[
                  "Strict human-associated references with fever",
                  "Broad results for diarrhea, top 50",
                  "Only complete genomes with score above 80",
                  "Organism name contains Campylobacter"
                ].map(example => <button key={example} onClick={() => sendMessage(example)} className="rounded-xl border border-neutral-200 p-3 hover:bg-neutral-100 dark:border-neutral-800 dark:hover:bg-neutral-900">{example}</button>)}
              </div>
            </div>
          )}

          {messages.map(msg => (
            <MessageBubble key={msg.id} message={msg} />
          ))}

          {isLoading && (
            <div className="text-sm text-neutral-500 animate-pulse">
              MetaGo is thinking…
            </div>
          )}

        </div>
      </div>

      {/* Floating input */}
      <div className="absolute bottom-6 left-0 right-0 px-6">
        <div className="max-w-3xl mx-auto">
          {error && (
            <div
              role="alert"
              className="mb-3 flex items-center justify-between rounded-xl border border-red-300 bg-red-50 px-4 py-3 text-sm text-red-800"
            >
              <span>{error}</span>
              <button onClick={clearError} className="ml-4 font-medium">
                Dismiss
              </button>
            </div>
          )}
          <div className="px-4 py-3 rounded-xl border border-neutral-200 dark:border-neutral-800 bg-white dark:bg-neutral-900">

            <ChatInput
              onSend={sendMessage}
              isLoading={isLoading}
            />

          </div>
        </div>
      </div>

    </div>
  )
}
