"use client"

import Sidebar from "@/components/layout/Sidebar"
import ChatContainer from "@/components/chat/ChatContainer"

export default function AppPage() {
  return (
    <div className="flex h-screen">
      <Sidebar />
      <ChatContainer />
    </div>
  )
}