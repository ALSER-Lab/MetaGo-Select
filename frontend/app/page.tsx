"use client"

import { signIn } from "next-auth/react"
import { useState } from "react"
import { useRouter } from "next/navigation"

export default function LandingLogin() {
  const router = useRouter()
  const [email, setEmail] = useState("")
  const [password, setPassword] = useState("")
  const [error, setError] = useState("")
  const [loading, setLoading] = useState(false)

  const handleLogin = async (e: React.FormEvent) => {
    e.preventDefault()
    setLoading(true)
    setError("")

    const result = await signIn("credentials", {
      email,
      password,
      redirect: false
    })

    setLoading(false)

    if (!result?.error) {
      router.push("/app")
    } else {
      setError("Invalid credentials")
    }
  }

  return (
    <div className="flex h-screen items-center justify-center bg-neutral-950 text-white">
      <div className="w-96 space-y-6">
        <h1 className="text-3xl font-semibold text-center">MetaGo</h1>

        <form onSubmit={handleLogin} className="space-y-4">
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
            value={password}
            onChange={(e) => setPassword(e.target.value)}
          />

          {error && (
            <p className="text-red-500 text-sm">{error}</p>
          )}

          <button
            type="submit"
            disabled={loading}
            className="w-full bg-white text-black p-3 rounded-md font-medium"
          >
            {loading ? "Signing in..." : "Sign In"}
          </button>
        </form>

        <div className="text-center text-sm text-neutral-400">
          Don’t have an account?{" "}
          <a href="/register" className="underline">
            Sign up
          </a>
        </div>

        <div className="border-t border-neutral-800 pt-4">
          <button
            onClick={() => signIn("google")}
            className="w-full border border-neutral-700 p-3 rounded-md"
          >
            Continue with Google
          </button>
        </div>
      </div>
    </div>
  )
}