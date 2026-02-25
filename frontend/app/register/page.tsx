"use client"

import { useState } from "react"
import { useRouter } from "next/navigation"

export default function RegisterPage() {
  const router = useRouter()

  const [email, setEmail] = useState("")
  const [username, setUsername] = useState("")
  const [password1, setPassword1] = useState("")
  const [password2, setPassword2] = useState("")
  const [error, setError] = useState("")

  const handleRegister = async (e: React.FormEvent) => {
    e.preventDefault()
    setError("")

    const res = await fetch("http://localhost:8000/api/auth/registration/", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        email,
        username,
        password1,
        password2
      })
    })

    const data = await res.json()

    if (res.ok) {
      router.push("/")
    } else {
      setError(data.detail || "Registration failed")
    }
  }

  return (
    <div className="flex h-screen items-center justify-center bg-neutral-950 text-white">
      <div className="w-96 space-y-6">
        <h1 className="text-3xl font-semibold text-center">Create Account</h1>

        <form onSubmit={handleRegister} className="space-y-4">
          <input
            placeholder="Username"
            className="w-full p-3 rounded-md bg-neutral-900 border border-neutral-800"
            value={username}
            onChange={(e) => setUsername(e.target.value)}
          />

          <input
            type="email"
            placeholder="Email"
            className="w-full p-3 rounded-md bg-neutral-900 border border-neutral-800"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
          />

          <input
            type="password"
            placeholder="Password"
            className="w-full p-3 rounded-md bg-neutral-900 border border-neutral-800"
            value={password1}
            onChange={(e) => setPassword1(e.target.value)}
          />

          <input
            type="password"
            placeholder="Confirm Password"
            className="w-full p-3 rounded-md bg-neutral-900 border border-neutral-800"
            value={password2}
            onChange={(e) => setPassword2(e.target.value)}
          />

          {error && (
            <p className="text-red-500 text-sm">{error}</p>
          )}

          <button className="w-full bg-white text-black p-3 rounded-md font-medium">
            Register
          </button>
        </form>
      </div>
    </div>
  )
}