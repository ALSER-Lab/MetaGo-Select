"use client"

import { useSession } from "next-auth/react"
import { useRouter } from "next/navigation"
import { useEffect } from "react"

export default function Dashboard() {
  const { data: session, status } = useSession()
  const router = useRouter()

  useEffect(() => {
    if (status === "unauthenticated") {
      router.push("/login")
    }
  }, [status, router])

  if (status === "loading") return <p>Loading...</p>

  return (
    <div>
      <h2>Dashboard</h2>
      <p>Logged in as: {session?.user?.email}</p>
    </div>
  )
}
