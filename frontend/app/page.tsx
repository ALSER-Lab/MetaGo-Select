"use client"

import { useState } from "react"
import Sidebar from "@/components/layout/Sidebar"
import ChatContainer from "@/components/chat/ChatContainer"

export default function Home() {
  const [sidebarOpen, setSidebarOpen] = useState(true)

  return (
    <div className="flex h-screen transition-colors duration-300">
      <Sidebar
        isOpen={sidebarOpen}
        toggle={() => setSidebarOpen(prev => !prev)}
      />
      <ChatContainer />
    </div>
  )
}
