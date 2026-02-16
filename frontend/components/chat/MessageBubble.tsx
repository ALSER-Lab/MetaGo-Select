import { Message } from "@/types/chat"

export default function MessageBubble({ message }: { message: Message }) {
  const isUser = message.role === "user"

  return (
    <div className={`flex ${isUser ? "justify-end" : "justify-start"}`}>
      <div
        className={`max-w-xl rounded-xl px-4 py-3 text-sm ${
          isUser
            ? "bg-white text-black"
            : "bg-neutral-800 text-white"
        }`}
      >
        {message.content}
      </div>
    </div>
  )
}
