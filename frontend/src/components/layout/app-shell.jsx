import { Outlet } from 'react-router-dom'
import { Footer } from './footer'
import { Marquee } from './marquee'
import { Navbar } from './navbar'

export function AppShell({ children }) {
  return (
    <div className="flex min-h-dvh flex-col bg-paper-white text-carbon">
      <Marquee />
      <Navbar />
      <div className="flex-1">{children ?? <Outlet />}</div>
      <Footer />
    </div>
  )
}
