"use client"

import { useParams } from "next/navigation"
import Sidebar from "@/components/layout/Sidebar"
import ChatContainer from "@/components/chat/ChatContainer"
import { useState } from "react"

export default function ChatPage() {
  const { conversationId } = useParams()
  const [sidebarOpen, setSidebarOpen] = useState(true)

  return (
    <div className="flex h-screen">

      <Sidebar
        isOpen={sidebarOpen}
        toggle={() => setSidebarOpen(!sidebarOpen)}
      />

      <ChatContainer conversationId={Number(conversationId)} />

    </div>
  )
}