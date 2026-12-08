import { Navigate, useLocation } from 'react-router-dom'
import { Card } from '@/components/ui'
import { useAuth } from '@/lib/use-auth'

export function ProtectedRoute({ children }) {
  const { status } = useAuth()
  const location = useLocation()

  if (status === 'loading') {
    return (
      <main className="bg-sky-wash py-16">
        <div className="mx-auto max-w-md px-6">
          <Card surface="white" radius="lg" padding="md">
            <p role="status" className="text-center text-sm font-bold">
              正在確認登入狀態...
            </p>
          </Card>
        </div>
      </main>
    )
  }

  if (status !== 'authenticated') {
    return <Navigate to="/login" replace state={{ from: location }} />
  }

  return children
}
