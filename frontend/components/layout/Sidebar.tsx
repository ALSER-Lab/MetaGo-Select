"use client"

import {
  MessageSquare,
  Search,
  PanelLeft,
  FolderOpen,
  Settings,
  Sun,
  Moon
} from "lucide-react"
import { useState, useEffect, useRef } from "react"
import { signOut } from "next-auth/react"

interface SidebarProps {
  isOpen: boolean
  toggle: () => void
}

export default function Sidebar({ isOpen, toggle }: SidebarProps) {
  const [activeChat, setActiveChat] = useState<string | null>("1")
  const [darkMode, setDarkMode] = useState(true)

  const historyRef = useRef<HTMLDivElement>(null)
  const [showSettings, setShowSettings] = useState(false)

  const chatHistory = [
    { id: "1", title: "React Hooks" },
    { id: "2", title: "TypeScript Basics" },
    { id: "3", title: "Next.js Setup" },
    { id: "4", title: "Database Design" },
    { id: "5", title: "API Development" }
  ]

  // Apply dark class to <html>
  useEffect(() => {
    if (darkMode) {
      document.documentElement.classList.add("dark")
    } else {
      document.documentElement.classList.remove("dark")
    }
  }, [darkMode])

  // Smooth auto-scroll when history changes
  useEffect(() => {
    if (historyRef.current) {
      historyRef.current.scrollTo({
        top: historyRef.current.scrollHeight,
        behavior: "smooth"
      })
    }
  }, [chatHistory.length])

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
            MetaGo
          </h1>
        )}

        <button
          onClick={toggle}
          className="p-2 rounded-md hover:bg-neutral-100 dark:hover:bg-neutral-800 transition"
        >
          <PanelLeft size={18} className="text-neutral-500" />
        </button>
      </div>

      {/* PRIMARY ACTIONS */}
      <div className="px-3 space-y-1">
        <SidebarButton
          icon={<MessageSquare size={18} />}
          label="New Chat"
          isOpen={isOpen}
        />

        <SidebarButton
          icon={<Search size={18} />}
          label="Search"
          isOpen={isOpen}
        />

        <SidebarButton
          icon={<FolderOpen size={18} />}
          label="Projects"
          isOpen={isOpen}
        />
      </div>

      <div className="my-4 border-t border-neutral-200 dark:border-neutral-800" />

      {/* HISTORY SECTION */}
      <div className="flex-1 overflow-hidden flex flex-col">
        {isOpen && (
          <div className="px-4 pb-2">
            <p className="text-xs uppercase tracking-wider text-neutral-500">
              History
            </p>
          </div>
        )}

        {/* SCROLL CONTAINER */}
        <div
          ref={historyRef}
          className="flex-1 overflow-y-auto px-2"
        >
          {chatHistory.map(chat => (
            <button
              key={chat.id}
              onClick={() => setActiveChat(chat.id)}
              className={`relative w-full flex items-center px-3 py-2 rounded-lg mb-1
              transition-all duration-200 text-sm
              ${
                activeChat === chat.id
                  ? "bg-neutral-200 dark:bg-neutral-800 text-black dark:text-white"
                  : "text-neutral-500 hover:bg-neutral-100 dark:hover:bg-neutral-800 hover:text-black dark:hover:text-white"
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
          ))}
        </div>
      </div>

      {/* USER + THEME SECTION */}
      <div className="border-t border-neutral-200 dark:border-neutral-800 p-3">
        <div
          className={`flex items-center ${
            isOpen ? "justify-between" : "justify-center"
          }`}
        >
          <div className="flex items-center gap-3">
            <div className="w-8 h-8 rounded-full bg-gradient-to-br from-blue-500 to-purple-500 flex items-center justify-center text-sm font-semibold text-white">
              A
            </div>

            {isOpen && (
              <div>
                <p className="text-sm font-medium text-black dark:text-white truncate">
                  Aditya
                </p>
                <p className="text-xs text-neutral-500 truncate">
                  user@email.com
                </p>
              </div>
            )}
          </div>

          {isOpen && (
            <div className="flex items-center gap-2">
              {/* Theme Toggle */}
              <button
                onClick={() => setDarkMode(prev => !prev)}
                className="p-2 rounded-md hover:bg-neutral-100 dark:hover:bg-neutral-800 transition"
              >
                {darkMode ? (
                  <Sun size={16} className="text-neutral-500" />
                ) : (
                  <Moon size={16} className="text-neutral-500" />
                )}
              </button>

              <div className="relative">
                <button
                  onClick={() => setShowSettings(prev => !prev)}
                  className="p-2 rounded-md hover:bg-neutral-100 dark:hover:bg-neutral-800 transition"
                >
                  <Settings size={16} className="text-neutral-500" />
                </button>

                {showSettings && (
                  <div className="absolute right-0 bottom-10 w-32 bg-white dark:bg-neutral-900 border border-neutral-200 dark:border-neutral-800 rounded-md shadow-md z-50">
                    <button
                      onClick={() => signOut({ callbackUrl: "/login" })}
                      className="w-full text-left px-3 py-2 text-sm hover:bg-neutral-100 dark:hover:bg-neutral-800"
                    >
                      Logout
                    </button>
                  </div>
                )}
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  )
}

function SidebarButton({
  icon,
  label,
  isOpen
}: {
  icon: React.ReactNode
  label: string
  isOpen: boolean
}) {
  return (
    <button
      className="w-full flex items-center gap-3 px-3 py-2 rounded-lg
      text-neutral-500 hover:text-black dark:hover:text-white
      hover:bg-neutral-100 dark:hover:bg-neutral-800
      transition-all duration-200"
    >
      {icon}
      {isOpen && (
        <span className="text-sm tracking-wide">{label}</span>
      )}
    </button>
  )
}
