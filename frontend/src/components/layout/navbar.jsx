import { useState } from 'react'
import { Activity, LogIn, LogOut, Menu, UserRound, X } from 'lucide-react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { WaterDropLogo } from '@/components/brand/water-drop-logo'
import { Badge, Button } from '@/components/ui'
import { useAuth } from '@/lib/use-auth'

const NAV_LINKS = [
  { to: '/', label: '專案首頁' },
  { to: '/dashboard', label: '飲水儀表板' },
  { to: '/ai', label: 'AI 飲水顧問' },
  { to: '/status', label: '系統狀態', isStatus: true },
]

export function Navbar() {
  const location = useLocation()
  const navigate = useNavigate()
  const { user, isAuthenticated, logout } = useAuth()
  const [mobileOpen, setMobileOpen] = useState(false)

  function isPathActive(targetPath) {
    if (targetPath === '/') {
      return location.pathname === '/'
    }
    return location.pathname.startsWith(targetPath)
  }

  async function handleLogout() {
    setMobileOpen(false)
    navigate('/')
    await logout()
  }

  return (
    <header className="sticky top-0 z-40 border-b border-carbon bg-paper-white/95 backdrop-blur-xs">
      <div className="mx-auto flex max-w-7xl items-center justify-between gap-4 px-4 py-3 sm:px-6">
        <Link
          to="/"
          onClick={() => setMobileOpen(false)}
          className="inline-flex items-center gap-2.5 rounded-full pr-2 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-carbon"
        >
          <WaterDropLogo size="md" />
          <div className="flex items-center gap-2">
            <span className="text-lg font-extrabold tracking-tight text-carbon">
              小水滴
            </span>
            <Badge tone="blue" size="sm">
              AIoT
            </Badge>
          </div>
        </Link>

        <nav aria-label="主導覽列" className="hidden items-center gap-1.5 md:flex">
          {NAV_LINKS.map((item) => {
            const active = isPathActive(item.to)
            return (
              <Button
                key={item.to}
                as={Link}
                to={item.to}
                variant={active ? 'primary' : 'nav'}
                size="sm"
              >
                {item.isStatus ? (
                  <Activity className="size-3.5" aria-hidden="true" />
                ) : null}
                {item.label}
              </Button>
            )
          })}
        </nav>

        <div className="hidden items-center gap-2 md:flex">
          {isAuthenticated && user ? (
            <>
              <Badge tone="mint" size="md">
                <UserRound className="size-3.5" aria-hidden="true" />
                {user.display_name}
              </Badge>
              <Button variant="secondary" size="sm" onClick={handleLogout}>
                <LogOut className="size-3.5" aria-hidden="true" />
                登出
              </Button>
            </>
          ) : (
            <Button as={Link} to="/login" variant="primary" size="md">
              <LogIn className="size-4" aria-hidden="true" />
              登入
            </Button>
          )}
        </div>

        <div className="flex items-center gap-2 md:hidden">
          <Button
            variant="secondary"
            size="icon"
            aria-label={mobileOpen ? '收合導覽選單' : '展開導覽選單'}
            aria-expanded={mobileOpen}
            onClick={() => setMobileOpen((prev) => !prev)}
          >
            {mobileOpen ? (
              <X className="size-4" aria-hidden="true" />
            ) : (
              <Menu className="size-4" aria-hidden="true" />
            )}
          </Button>
        </div>
      </div>

      {mobileOpen ? (
        <nav
          aria-label="行動版導覽選單"
          className="border-t border-carbon bg-sky-wash px-4 py-4 md:hidden"
        >
          <div className="flex flex-col gap-2">
            {NAV_LINKS.map((item) => {
              const active = isPathActive(item.to)
              return (
                <Button
                  key={item.to}
                  as={Link}
                  to={item.to}
                  variant={active ? 'primary' : 'secondary'}
                  size="md"
                  className="w-full justify-start"
                  onClick={() => setMobileOpen(false)}
                >
                  {item.isStatus ? (
                    <Activity className="size-4" aria-hidden="true" />
                  ) : null}
                  {item.label}
                </Button>
              )
            })}
            {isAuthenticated && user ? (
              <div className="flex items-center justify-between gap-2 pt-2">
                <Badge tone="mint" size="md">
                  <UserRound className="size-3.5" aria-hidden="true" />
                  {user.display_name}
                </Badge>
                <Button variant="secondary" size="sm" onClick={handleLogout}>
                  <LogOut className="size-3.5" aria-hidden="true" />
                  登出
                </Button>
              </div>
            ) : (
              <Button
                as={Link}
                to="/login"
                variant="primary"
                size="md"
                className="mt-1 w-full"
                onClick={() => setMobileOpen(false)}
              >
                <LogIn className="size-4" aria-hidden="true" />
                登入
              </Button>
            )}
          </div>
        </nav>
      ) : null}
    </header>
  )
}
