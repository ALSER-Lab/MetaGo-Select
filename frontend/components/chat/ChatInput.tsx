"use client"

import { useState, useRef, useEffect } from "react"
import { ArrowUp } from "lucide-react"

interface ChatInputProps {
  onSend: (content: string) => Promise<void> | void
  isLoading?: boolean
}

export default function ChatInput({ onSend, isLoading }: ChatInputProps) {
  const [value, setValue] = useState("")
  const [sending, setSending] = useState(false)

  const textareaRef = useRef<HTMLTextAreaElement>(null)

  useEffect(() => {
    if (!textareaRef.current) return
    textareaRef.current.style.height = "auto"
    textareaRef.current.style.height =
      textareaRef.current.scrollHeight + "px"
  }, [value])

  const handleSend = async () => {
    const content = value.trim()
    if (!content || sending || isLoading) return

    setSending(true)

    try {
      await onSend(content)
      setValue("")
      if (textareaRef.current) {
        textareaRef.current.style.height = "auto"
      }
    } finally {
      setSending(false)
    }
  }

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault()
      handleSend()
    }
  }

  const isBusy = sending || isLoading

  return (
    <div className="flex items-end gap-3">

      <textarea
        ref={textareaRef}
        value={value}
        onChange={(e) => setValue(e.target.value)}
        onKeyDown={handleKeyDown}
        placeholder="Ask MetaGo anything..."
        rows={1}
        disabled={isBusy}
        className="flex-1 resize-none bg-transparent outline-none text-sm placeholder:text-neutral-400 dark:placeholder:text-neutral-500 leading-relaxed max-h-40"
      />

      <button
        onClick={handleSend}
        disabled={!value.trim() || isBusy}
        className={`flex items-center justify-center w-8 h-7 rounded-full transition
        ${
          value.trim() && !isBusy
            ? "bg-neutral-900 text-white dark:bg-white dark:text-black hover:opacity-80"
            : "bg-neutral-300 dark:bg-neutral-700 cursor-not-allowed"
        }`}
      >
        <ArrowUp size={14} />
      </button>

    </div>
  )
}