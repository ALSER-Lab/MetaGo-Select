// frontend/lib/chat-api.ts

export async function sendChatMessage(
  message: string,
  accessToken: string
) {
  const res = await fetch("http://localhost:8000/api/chat", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${accessToken}`,
    },
    body: JSON.stringify({ message }),
  })

  if (!res.ok) {
    throw new Error("Backend error")
  }

  const data = await res.json()
  return data.response as string
}