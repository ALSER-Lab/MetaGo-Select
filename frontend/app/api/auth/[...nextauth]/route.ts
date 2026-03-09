import NextAuth from "next-auth"
import CredentialsProvider from "next-auth/providers/credentials"
import GoogleProvider from "next-auth/providers/google"

const handler = NextAuth({
  providers: [

    CredentialsProvider({
      name: "Credentials",

      credentials: {
        email: {},
        password: {}
      },

      async authorize(credentials) {

        const res = await fetch(
          `${process.env.BACKEND_URL}/api/auth/login/`,
          {
            method: "POST",
            headers: {
              "Content-Type": "application/json"
            },
            body: JSON.stringify({
              email: credentials?.email,
              password: credentials?.password
            })
          }
        )

        if (!res.ok) return null

        const data = await res.json()

        if (data.access) {
          return {
            id: data.user.pk,
            email: data.user.email,
            access: data.access,
            refresh: data.refresh
          }
        }

        return null
      }
    }),

    GoogleProvider({
      clientId: process.env.GOOGLE_CLIENT_ID ?? "",
      clientSecret: process.env.GOOGLE_CLIENT_SECRET ?? ""
    })

  ],

  session: {
    strategy: "jwt"
  },

  callbacks: {

    async jwt({ token, user }) {
      if (user) {
        token.access = user.access
        token.refresh = user.refresh
      }
      return token
    },

    async session({ session, token }) {
      session.access = token.access
      session.refresh = token.refresh
      return session
    }

  },

  secret: process.env.NEXTAUTH_SECRET
})

export { handler as GET, handler as POST }