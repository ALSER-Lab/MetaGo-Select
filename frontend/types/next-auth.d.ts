import "next-auth"
import "next-auth/jwt"

declare module "next-auth" {
  interface User {
    access?: string
    refresh?: string
  }

  interface Session {
    access?: string
    refresh?: string
  }
}

declare module "next-auth/jwt" {
  interface JWT {
    access?: string
    refresh?: string
  }
}
