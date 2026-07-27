"use client"

import { useState, useEffect } from "react"
import { useRouter } from "next/navigation"
import Sidebar from "@/components/layout/Sidebar"
import { createConversation } from "@/lib/api/conversations"

export default function ChatPage() {
  const [sidebarOpen, setSidebarOpen] = useState(true)
  const router = useRouter()

  useEffect(() => {
    createConversation("New Conversation")
      .then(data => router.replace(`/chat/${data.id}`))
      .catch(err => console.error("Failed to create conversation", err))
  }, [router])

  return (
    <div className="flex h-screen overflow-hidden">
      <Sidebar
        isOpen={sidebarOpen}
        toggle={() => setSidebarOpen(prev => !prev)}
      />
      <div className="flex-1 flex items-center justify-center text-neutral-400 text-sm">
        Starting conversation...
      </div>
    </div>
  )
}
