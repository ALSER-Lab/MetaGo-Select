"use client"

import {
  MessageSquare,
  Search,
  PanelLeft,
  FolderOpen,
  Settings,
  Sun,
  Moon,
  MoreHorizontal,
  Trash,
  Pencil
} from "lucide-react"

import { useState, useEffect, useRef } from "react"
import { signOut } from "next-auth/react"
import { useRouter } from "next/navigation"

import {
  listConversations,
  createConversation,
  updateConversation,
  deleteConversation,
  type Conversation
} from "@/lib/api/conversations"

import { getCurrentUser } from "@/lib/api/users"
import { ApiError } from "@/lib/api/client"

interface SidebarProps {
  isOpen?: boolean
  toggle?: () => void
}

interface CurrentUser {
  name?: string
  email?: string
}

export default function Sidebar({
  isOpen = true,
  toggle = () => undefined
}: SidebarProps) {

  const router = useRouter()

  const [activeChat, setActiveChat] = useState<number | null>(null)
  const [darkMode, setDarkMode] = useState(true)

  const [settingsOpen, setSettingsOpen] = useState(false)
  const [user, setUser] = useState<CurrentUser | null>(null)

  const historyRef = useRef<HTMLDivElement>(null)

  const [chatHistory, setChatHistory] = useState<Conversation[]>([])

  async function handleLoadError(err: unknown) {
    if (err instanceof ApiError && err.status === 401) {
      await signOut({ callbackUrl: "/login" })
      return
    }
    console.error(err)
  }

  useEffect(() => {
    document.documentElement.classList.toggle("dark", darkMode)
  }, [darkMode])

  // Load conversations
  useEffect(() => {
    async function loadConversations() {
      try {
        const conversations = await listConversations()
        setChatHistory(conversations)
      } catch (err) { await handleLoadError(err) }
    }

    loadConversations()
  }, [])

  // Load user info
  useEffect(() => {
    async function loadUser() {
      try {
        const u = await getCurrentUser()
        setUser(u)
      } catch (err) { await handleLoadError(err) }
    }

    loadUser()
  }, [])

  // Scroll history
  useEffect(() => {
    historyRef.current?.scrollTo({
      top: historyRef.current.scrollHeight,
      behavior: "smooth"
    })
  }, [chatHistory.length])

  // Create new conversation
  async function handleNewChat() {

    try {

      const conversation = await createConversation("New Chat")

      setChatHistory(prev => [conversation, ...prev])

      setActiveChat(conversation.id)

      router.push(`/chat/${conversation.id}`)

    } catch (err) {
      console.error(err)
    }

  }

  return (
    <div
      className={`transition-all duration-300 ease-in-out
      border-r border-neutral-200 dark:border-neutral-800
      bg-white dark:bg-neutral-950
      ${isOpen ? "w-64" : "w-16"}
      flex flex-col h-screen`}
    >

      {/* HEADER */}
      <div className="h-14 px-4 flex items-center justify-between">

        {isOpen && (
          <h1 className="text-sm font-semibold tracking-wide text-black dark:text-white">
            MetaGo Select
          </h1>
        )}

        <button
          onClick={toggle}
          className="p-2 rounded-md hover:bg-neutral-100 dark:hover:bg-neutral-800"
        >
          <PanelLeft size={18} className="text-neutral-500" />
        </button>

      </div>


      {/* ACTION BUTTONS */}
      <div className="px-3 space-y-1">

        <SidebarButton
          icon={<MessageSquare size={18} />}
          label="New Chat"
          isOpen={isOpen}
          onClick={handleNewChat}
        />

        <SidebarButton
          icon={<Search size={18} />}
          label="Search"
          isOpen={isOpen}
        />

        <SidebarButton
          icon={<FolderOpen size={18} />}
          label="Datasets"
          isOpen={isOpen}
          onClick={() => router.push("/datasets")}
        />

      </div>

      <div className="my-4 border-t border-neutral-200 dark:border-neutral-800" />


      {/* HISTORY */}
      <div className="flex-1 overflow-hidden flex flex-col">

        {isOpen && (
          <div className="px-4 pb-2">
            <p className="text-xs uppercase tracking-wider text-neutral-500">
              History
            </p>
          </div>
        )}

        <div
          ref={historyRef}
          className="flex-1 overflow-y-auto px-2"
        >

          {chatHistory.map(chat => (

            <div
              key={chat.id}
              className="group relative flex items-center mb-1"
            >

              <button
                onClick={() => {
                  setActiveChat(chat.id)
                  router.push(`/chat/${chat.id}`)
                }}
                className={`flex-1 flex items-center px-3 py-2 rounded-lg text-sm
                ${
                  activeChat === chat.id
                    ? "bg-neutral-200 dark:bg-neutral-800 text-black dark:text-white"
                    : "text-neutral-500 hover:bg-neutral-100 dark:hover:bg-neutral-800"
                }`}
              >

                {activeChat === chat.id && (
                  <span className="absolute left-0 top-0 h-full w-1 bg-blue-500 rounded-r-md" />
                )}

                {isOpen ? (
                  <span className="truncate">{chat.title}</span>
                ) : (
                  <span className="w-2 h-2 bg-neutral-400 rounded-full" />
                )}

              </button>

              {isOpen && (
                <div className="opacity-0 group-hover:opacity-100 transition pr-1">
                  <ConversationMenu
                    chat={chat}
                    setChatHistory={setChatHistory}
                  />
                </div>
              )}

            </div>

          ))}

        </div>

      </div>


      {/* USER FOOTER */}
      <div className="relative border-t border-neutral-200 dark:border-neutral-800 p-3">

        <div className={`flex items-center ${isOpen ? "justify-between" : "justify-center"}`}>

          <div className="flex items-center gap-3">

            <div className="w-8 h-8 rounded-full bg-gradient-to-br from-blue-500 to-purple-500 flex items-center justify-center text-sm font-semibold text-white">
              {user?.name?.charAt(0) || "U"}
            </div>

            {isOpen && (
              <div>
                <p className="text-sm font-medium text-black dark:text-white">
                  {user?.name || "User"}
                </p>
                <p className="text-xs text-neutral-500">
                  {user?.email || ""}
                </p>
              </div>
            )}

          </div>

          {isOpen && (

            <div className="flex items-center gap-2">

              <button
                onClick={() => setDarkMode(prev => !prev)}
                className="p-2 rounded-md hover:bg-neutral-100 dark:hover:bg-neutral-800"
              >
                {darkMode
                  ? <Sun size={16} className="text-neutral-500" />
                  : <Moon size={16} className="text-neutral-500" />
                }
              </button>

              <button
                onClick={() => setSettingsOpen(prev => !prev)}
                className="p-2 rounded-md hover:bg-neutral-100 dark:hover:bg-neutral-800"
              >
                <Settings size={16} className="text-neutral-500" />
              </button>

            </div>

          )}

        </div>


        {/* SETTINGS DROPDOWN */}
        {settingsOpen && (
          <div
            className="
            absolute bottom-14 right-3
            w-48 rounded-xl shadow-lg
            bg-white dark:bg-neutral-900
            border border-neutral-200 dark:border-neutral-800
            p-3
            z-50
            "
          >

            <div className="mb-3">

              <p className="text-sm font-medium text-black dark:text-white">
                {user?.name || "User"}
              </p>

              <p className="text-xs text-neutral-500">
                {user?.email || ""}
              </p>

            </div>

            <div className="border-t border-neutral-200 dark:border-neutral-800 my-2" />

            <button
              onClick={() => signOut({ callbackUrl: "/login" })}
              className="w-full text-left px-2 py-2 rounded hover:bg-neutral-100 dark:hover:bg-neutral-800 text-sm"
            >
              Logout
            </button>

          </div>
        )}

      </div>

    </div>
  )
}


function SidebarButton({
  icon,
  label,
  isOpen,
  onClick
}: {
  icon: React.ReactNode
  label: string
  isOpen: boolean
  onClick?: () => void
}) {
  return (
    <button
      onClick={onClick}
      className="w-full flex items-center gap-3 px-3 py-2 rounded-lg
      text-neutral-500 hover:text-black dark:hover:text-white
      hover:bg-neutral-100 dark:hover:bg-neutral-800"
    >
      {icon}
      {isOpen && <span className="text-sm">{label}</span>}
    </button>
  )
}



function ConversationMenu({
  chat,
  setChatHistory
}: {
  chat: Conversation
  setChatHistory: React.Dispatch<React.SetStateAction<Conversation[]>>
}) {

  const [open, setOpen] = useState(false)

  async function handleRename() {

    const title = prompt("Rename conversation", chat.title)

    if (!title) return

    try {

      const updated = await updateConversation(chat.id, title)

      setChatHistory(prev =>
        prev.map(c =>
          c.id === chat.id ? { ...c, title: updated.title } : c
        )
      )

    } catch (err) {
      console.error(err)
    }

    setOpen(false)
  }

  async function handleDelete() {

    if (!confirm("Delete this conversation?")) return

    try {

      await deleteConversation(chat.id)

      setChatHistory(prev =>
        prev.filter(c => c.id !== chat.id)
      )

    } catch (err) {
      console.error(err)
    }

    setOpen(false)
  }

  return (
    <div className="relative">

      <button
        onClick={() => setOpen(prev => !prev)}
        className="p-1 rounded hover:bg-neutral-200 dark:hover:bg-neutral-700"
      >
        <MoreHorizontal size={16} />
      </button>

      {open && (
        <div
          className="absolute right-0 mt-1 w-36 rounded-lg shadow-lg
          bg-white dark:bg-neutral-900
          border border-neutral-200 dark:border-neutral-800
          z-50"
        >

          <button
            onClick={handleRename}
            className="flex items-center gap-2 w-full px-3 py-2 text-sm hover:bg-neutral-100 dark:hover:bg-neutral-800"
          >
            <Pencil size={14} />
            Rename
          </button>

          <button
            onClick={handleDelete}
            className="flex items-center gap-2 w-full px-3 py-2 text-sm text-red-500 hover:bg-neutral-100 dark:hover:bg-neutral-800"
          >
            <Trash size={14} />
            Delete
          </button>

        </div>
      )}

    </div>
  )
}
