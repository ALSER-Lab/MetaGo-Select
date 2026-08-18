"use client"

import { useState } from "react"
import Sidebar from "@/components/layout/Sidebar"
import GenomicResearchChat from "@/components/genomics/GenomicResearchChat"

export default function ResearchPage() {
  const [sidebarOpen, setSidebarOpen] = useState(true)
  return (
    <div className="flex h-screen overflow-hidden">
      <Sidebar isOpen={sidebarOpen} toggle={() => setSidebarOpen(value => !value)} />
      <GenomicResearchChat />
    </div>
  )
}
