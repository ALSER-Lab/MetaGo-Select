"use client"

import { useSession } from "next-auth/react"
import { useRouter } from "next/navigation"
import { useEffect, useState } from "react"
import Sidebar from "@/components/layout/Sidebar"
import ChatContainer from "@/components/chat/ChatContainer"

export default function Home() {
  const { data: session, status } = useSession()
  const router = useRouter()
  const [sidebarOpen, setSidebarOpen] = useState(true)

  useEffect(() => {
    if (status === "unauthenticated") {
      router.push("/login")
    }
  }, [status])

  if (status === "loading") {
    return <div>Loading...</div>
  }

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